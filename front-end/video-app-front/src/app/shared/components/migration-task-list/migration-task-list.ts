import { Component, inject, signal, DestroyRef, OnInit, ChangeDetectionStrategy } from '@angular/core';
import { DecimalPipe } from '@angular/common';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { debounceTime, Subscription } from 'rxjs';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatChipsModule } from '@angular/material/chips';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatTooltipModule } from '@angular/material/tooltip';
import { GqlService } from '../../../services/GQL-service/GQL.service';
import { MigrationTrackerService } from '../../../services/migration-tracker-service/migration-tracker.service';
import { ToastService } from '../../../services/toast-service/toast.service';
import { ToastType } from '../../models/toast.model';
import { MigrationStatusEnum, MigrationTaskQueryInput } from '../../../core/graphql/generated/graphql';
import { MigrationTaskListDetail, MigrationTaskItem, ResultState } from '../../models/GQL-result.model';
import { ACTIVE_MIGRATION_STATUSES, MIGRATION_STATUS_MAP, MigrationTaskFilter } from '../../models/migration.model';
import { Pagination } from '../pagination/pagination';

@Component({
  selector: 'app-migration-task-list',
  imports: [
    DecimalPipe,
    MatButtonModule,
    MatIconModule,
    MatChipsModule,
    MatProgressBarModule,
    MatTooltipModule,
    Pagination,
  ],
  changeDetection: ChangeDetectionStrategy.Eager,
  templateUrl: './migration-task-list.html'
})
export class MigrationTaskList implements OnInit {
  private gqlService = inject(GqlService);
  private toastService = inject(ToastService);
  private destroyRef = inject(DestroyRef);
  private migrationTracker = inject(MigrationTrackerService);
  readonly statusMap = MIGRATION_STATUS_MAP;
  readonly statusOptions: { label: string; value: MigrationStatusEnum[] | null }[] = [
    { label: 'All tasks', value: null },
    { label: 'Processing', value: ACTIVE_MIGRATION_STATUSES },
    { label: 'Completed', value: [MigrationStatusEnum.Completed] },
    { label: 'Failed', value: [MigrationStatusEnum.Failed] },
    { label: 'Cancelled', value: [MigrationStatusEnum.Cancelled] },
  ];

  tasks = signal<ResultState<MigrationTaskListDetail>>({
    loading: true,
    error: null,
    data: null
  });

  filter = signal<MigrationTaskFilter>({
    statusFilter: null,
    page: 1,
    pageSize: 20,
    migrationId: null,
  });

  activeFilterIndex = signal<number>(0);
  /*
    Only the latest listing may land: one for a filter or page the user has already left
    would otherwise overwrite the list under the chips that say something else.
  */
  private listingSubscription?: Subscription;

  /* Running tasks whose cancel was accepted but has not reached the worker yet. */
  cancelling = signal<ReadonlySet<string>>(new Set());
  activeProgress = this.migrationTracker.liveProgress;
  migrationSummaries = this.migrationTracker.migrationSummaries;

  constructor() {
    /*
      The tracker owns the watching now, so the list finds out a task ended the
      same way any other view would, instead of by holding the subscription itself.
    */
    this.migrationTracker.onTaskSettled()
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe((taskId) => this.setCancelling(taskId, false));
    // A migration ends its tasks in bursts (a cancel settles every queued one at once),
    // so the list is reloaded once per burst rather than once per task.
    this.migrationTracker.onTaskSettled()
      .pipe(debounceTime(300), takeUntilDestroyed(this.destroyRef))
      .subscribe(() => this.loadTasks());
  }

  ngOnInit() {
    this.loadTasks();
  }

  loadTasks() {
    const f = this.filter();
    const input: MigrationTaskQueryInput = {
      page: f.page,
      pageSize: f.pageSize,
      statusFilter: f.statusFilter?.map(s => s.toString()) ?? undefined,
      migrationId: f.migrationId ?? undefined,
    };

    this.listingSubscription?.unsubscribe();
    this.listingSubscription = this.gqlService.getMigrationTasksQuery(input)
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (result) => {
          this.tasks.set(result);
          if (result.data) {
            this.migrationTracker.track(result.data.tasks);
            // Also for a migration with nothing left running: that is how its counts arrive.
            if (f.migrationId) this.migrationTracker.trackMigration(f.migrationId, result.data.tasks);
          }
        },
        error: (err) => {
          this.toastService.emitNewToast('Failed to load migration tasks: ' + err.message, ToastType.Error);
        }
      });
  }

  setStatusFilter(index: number) {
    this.activeFilterIndex.set(index);
    const option = this.statusOptions[index];
    this.filter.update(f => ({ ...f, statusFilter: option.value, page: 1 }));
    this.loadTasks();
  }

  showMigration(migrationId: string | null) {
    this.filter.update(f => ({ ...f, migrationId, page: 1 }));
    this.loadTasks();
  }

  cancelMigration(migrationId: string) {
    this.gqlService.cancelMigrationMutation({ migrationId })
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (result) => {
          if (!result.data) return;
          // Queued tasks were settled by the request; running ones only asked to stop.
          for (const task of this.tasks().data?.tasks ?? []) {
            if (task.migrationId === migrationId && this.getLiveStatus(task) === MigrationStatusEnum.Processing) {
              this.setCancelling(task.id, true);
            }
          }
          this.toastService.emitNewToast('Cancelling the migration…', ToastType.Success);
          this.loadTasks();
        }
      });
  }

  retryMigration(migrationId: string) {
    this.gqlService.retryMigrationMutation({ migrationId })
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (result) => {
          if (!result.data) return;
          this.toastService.emitNewToast('Retrying the failed files of the migration.', ToastType.Success);
          this.loadTasks();
        }
      });
  }

  /** What the list shows of a migration id: its tail is enough to tell them apart on one page. */
  shortMigrationId(migrationId: string): string {
    return migrationId.slice(-6);
  }

  onPageChange(page: number) {
    this.filter.update(f => ({ ...f, page }));
    this.loadTasks();
  }

  cancelTask(taskId: string) {
    this.gqlService.cancelMigrationTaskMutation({ taskId })
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (result) => {
          if (!result.data) return;
          if (!result.data.success) {
            this.toastService.emitNewToast(
              `The task could not be cancelled: ${result.data.errorMessage ?? 'no reason given'}`,
              ToastType.Error
            );
            return;
          }

          /*
            A queued task is settled by the request itself. A running one has only been
            asked to stop: keep watching it, and let its final frame say how it ended.
          */
          if (result.data.task?.status === MigrationStatusEnum.Cancelled) {
            this.migrationTracker.forget(taskId);
            this.toastService.emitNewToast('Migration task cancelled.', ToastType.Success);
            this.loadTasks();
          } else {
            this.setCancelling(taskId, true);
            this.toastService.emitNewToast('Cancelling migration task…', ToastType.Success);
          }
        }
      });
  }

  isCancelling(taskId: string): boolean {
    return this.cancelling().has(taskId);
  }

  private setCancelling(taskId: string, on: boolean) {
    this.cancelling.update(current => {
      if (current.has(taskId) === on) return current;
      const next = new Set(current);
      if (on) next.add(taskId); else next.delete(taskId);
      return next;
    });
  }

  retryTask(task: MigrationTaskItem) {
    this.migrationTracker.retry(task);
  }

  getProgress(task: MigrationTaskItem): number {
    const live = this.activeProgress().get(task.id);
    if (live) return live.progressPercentage;
    const size = Number(task.fileSize);
    if (size <= 0) return 0;
    return (Number(task.bytesTransferred) / size) * 100;
  }

  getLiveStatus(task: MigrationTaskItem): MigrationStatusEnum {
    return this.activeProgress().get(task.id)?.status ?? task.status;
  }

  formatSize(bytes: number | string): string {
    const n = typeof bytes === 'string' ? Number(bytes) : bytes;
    if (!n || n === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB', 'TB'];
    const i = Math.floor(Math.log(n) / Math.log(k));
    return parseFloat((n / Math.pow(k, i)).toFixed(1)) + ' ' + sizes[i];
  }

  formatTime(timestamp: number): string {
    if (!timestamp) return '-';
    return new Date(timestamp * 1000).toLocaleString('zh-CN');
  }

  totalPages(): number {
    const data = this.tasks().data;
    if (!data || data.pageSize <= 0) return 0;
    return Math.ceil(data.totalCount / data.pageSize);
  }

  isTerminal(status: MigrationStatusEnum): boolean {
    return MIGRATION_STATUS_MAP[status].isTerminal;
  }

  canCancel(status: MigrationStatusEnum): boolean {
    return status === MigrationStatusEnum.Pending || status === MigrationStatusEnum.Processing;
  }

  canRetry(status: MigrationStatusEnum): boolean {
    return status === MigrationStatusEnum.Failed;
  }
}
