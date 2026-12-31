import { Injectable, inject, signal } from '@angular/core';
import { Observable, Subject } from 'rxjs';
import { MigrationApiService } from '@core/api/migration/migration-api.service';
import { VideoUpdateEventService } from '@core/events/video-update-event.service';
import { MigrationStatusEnum, MigrationTaskQueryInput } from '@core/graphql/generated/graphql';
import {
  MigrationProgressDetail,
  MigrationSummaryDetail,
  MigrationTaskItem,
} from '@core/api/migration/migration-api.model';
import {
  ACTIVE_MIGRATION_STATUSES,
  FollowedMigration,
  MIGRATION_STATUS_MAP,
} from './migration.model';

@Injectable({ providedIn: 'root' })
export class MigrationTrackerService {

  private migrationApi = inject(MigrationApiService);
  private videoUpdateEventService = inject(VideoUpdateEventService);

  /*
    One subscription per migration, never per task: a migration can hold hundreds of
    queued files, and a WebSocket per file would be one per file.
  */
  private followed = new Map<string, FollowedMigration>();
  private retrying = new Set<string>();

  private progress = signal<ReadonlyMap<string, MigrationProgressDetail>>(new Map());
  private summaries = signal<ReadonlyMap<string, MigrationSummaryDetail>>(new Map());
  private settled$ = new Subject<string>();

  /** taskId → the latest live frame of each task being followed. */
  readonly liveProgress = this.progress.asReadonly();
  /** migrationId → the latest counts of each migration being followed. */
  readonly migrationSummaries = this.summaries.asReadonly();

  /** Fires with a task id each time one reaches a terminal status. */
  onTaskSettled(): Observable<string> {
    return this.settled$.asObservable();
  }

  /** Follow the migrations of the given tasks that are still active. */
  track(tasks: MigrationTaskItem[]): void {
    const byMigration = new Map<string, MigrationTaskItem[]>();
    for (const task of tasks) {
      if (this.isMigrationTerminal(task.status)) continue;
      byMigration.set(task.migrationId, [...(byMigration.get(task.migrationId) ?? []), task]);
    }
    for (const [migrationId, active] of byMigration) {
      this.trackMigration(migrationId, active);
    }
  }

  /**
   * Follow a migration until its stream ends. `tasks` are the ones this tab knows about;
   * only their directories are refreshed when the migration ends, so pass every task that
   * may move a file the user is looking at.
   *
   * Also works on a migration that has already ended: the stream opens with its counts and
   * ends straight away, which is how a view gets a migration's summary.
   */
  trackMigration(migrationId: string, tasks: MigrationTaskItem[] = []): void {
    const existing = this.followed.get(migrationId);
    if (existing) {
      for (const task of tasks) existing.tasks.set(task.id, task);
      return;
    }

    const migration: FollowedMigration = {
      tasks: new Map(tasks.map(task => [task.id, task])),
      completed: new Set(),
      ended: false,
    };
    this.followed.set(migrationId, migration);

    // There's no need to manually unsubscribe: the backend will stop the subscription once the migration is done.
    const stop = () => {
      this.followed.delete(migrationId);
      if (migration.ended) this.refreshDirectories(migration);
    };

    this.migrationApi.migrationProgressSubscription({ migrationId })
      .subscribe({
        next: (result) => {
          const event = result.data;
          if (!event) return;

          const frame = event.task;
          if (frame) {
            this.progress.update(current => new Map(current).set(frame.taskId, frame));
            if (this.isMigrationTerminal(frame.status)) {
              if (frame.status === MigrationStatusEnum.Completed) migration.completed.add(frame.taskId);
              this.settled$.next(frame.taskId);
            }
          }

          if (event.summary) {
            const summary = event.summary;
            this.summaries.update(current => new Map(current).set(migrationId, summary));
            migration.ended = summary.active === 0;
          }
        },
        error: stop,
        complete: stop,
      });
  }

  /**
   * Follow the migrations of the running tasks whose source or target file sits directly
   * in `directoryPath` (DB-format, '/'-joined — the same shape the file browser holds).
   *
   * Callers gate this on having actually seen a locked entry, so the task list
   * query only runs when something on screen is mid-migration.
   */
  trackTasksInDirectory(directoryPath: string): void {
    const input: MigrationTaskQueryInput = {
      page: 1,
      pageSize: 100,
      statusFilter: ACTIVE_MIGRATION_STATUSES.map(status => status.toString()),
    };

    this.migrationApi.getMigrationTasksQuery(input).subscribe({
      next: (result) => {
        const tasks: MigrationTaskItem[] = result.data?.tasks ?? [];
        this.track(tasks.filter(task =>
          this.parentDirectoryOf(task.sourcePath) === directoryPath ||
          this.parentDirectoryOf(task.targetPath) === directoryPath
        ));
      },
    });
  }

  /**
   * Put a failed task back in the queue, then follow its migration. A refused retry
   * leaves the task failed; MigrationApiService already shows the reason.
   */
  retry(task: MigrationTaskItem): void {
    // A second click before the answer would be refused by the backend and shown as an error.
    if (this.retrying.has(task.id)) return;
    this.retrying.add(task.id);

    this.migrationApi.retryMigrationTaskMutation({ taskId: task.id }).subscribe({
      next: (result) => {
        this.retrying.delete(task.id);
        const status = result.data?.task?.status;
        if (result.data?.success && status) this.trackMigration(task.migrationId, [{ ...task, status }]);
      },
      error: () => this.retrying.delete(task.id),
    });
  }

  /**
   * Drop the last live frame of a task whose outcome is already known, e.g. one just
   * cancelled from the UI: views prefer live frames over the task list, so a stale one
   * would keep showing the task as queued. The migration stays followed — the stream
   * belongs to all its tasks.
   */
  forget(taskId: string): void {
    this.progress.update(current => {
      if (!current.has(taskId)) return current;
      const next = new Map(current);
      next.delete(taskId);
      return next;
    });
  }

  private isMigrationTerminal(status: MigrationStatusEnum): boolean {
    return MIGRATION_STATUS_MAP[status].isTerminal;
  }

  /** DB-format paths are '/'-joined, so the parent directory is a prefix cut. */
  private parentDirectoryOf(path: string): string {
    const cut = path.lastIndexOf('/');
    return cut < 0 ? '' : path.slice(0, cut);
  }

  /*
    The backend refreshes a migration's directory metadata once, after its last task,
    and only then ends the stream; refreshing views at that point reads fresh sizes.
    Once per directory pair, not once per file.
  */
  private refreshDirectories(migration: FollowedMigration): void {
    const pairs = new Map<string, [string, string]>();
    for (const taskId of migration.completed) {
      const task = migration.tasks.get(taskId);
      if (!task) continue;
      const pair: [string, string] = [
        this.parentDirectoryOf(task.sourcePath),
        this.parentDirectoryOf(task.targetPath)
      ];
      pairs.set(pair.join('\n'), pair);
    }
    for (const [sourceDir, targetDir] of pairs.values()) {
      this.videoUpdateEventService.emitMigrated(sourceDir, targetDir);
    }
  }
}
