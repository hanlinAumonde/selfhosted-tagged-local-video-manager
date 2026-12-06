import { TestBed } from '@angular/core/testing';
import { ApolloTestingController, ApolloTestingModule, TestOperation } from 'apollo-angular/testing';
import { DocumentNode } from 'graphql';
import { MockInstance } from 'vitest';

import { MigrationTrackerService } from './migration-tracker.service';
import { VideoUpdateEventService } from '../video-update-event-service/video-update-event.service';
import { ToastService } from '../toast-service/toast.service';
import { ToastType } from '../../shared/models/toast.model';
import {
  GetMigrationTasksDocument,
  MigrationProgressDocument,
  MigrationStatusEnum,
  RetryMigrationTaskDocument,
} from '../../core/graphql/generated/graphql';
import { MigrationProgressDetail, MigrationSummaryDetail } from '../../shared/models/GQL-result.model';
import { ACTIVE_MIGRATION_STATUSES } from '../../shared/models/migration.model';
import { aMigrationSummary, aMigrationTask, aProgressFrame } from '../../../testing/migration-fixtures';
import { apolloAsInTheApp } from '../../../testing/apollo-testing';

const { Processing, Completed, Failed, Cancelled, Pending } = MigrationStatusEnum;

/** Apollo hands results to subscribers asynchronously. */
const tick = () => new Promise<void>(resolve => setTimeout(resolve));

describe('MigrationTrackerService', () => {
  let tracker: MigrationTrackerService;
  let apollo: ApolloTestingController;
  let emitMigrated: MockInstance<VideoUpdateEventService['emitMigrated']>;
  let settled: string[];
  let toast: MockInstance<ToastService['emitNewToast']>;

  beforeEach(() => {
    TestBed.configureTestingModule({ imports: [ApolloTestingModule] });
    tracker = TestBed.inject(MigrationTrackerService);
    apollo = apolloAsInTheApp();
    emitMigrated = vi.spyOn(TestBed.inject(VideoUpdateEventService), 'emitMigrated');
    toast = vi.spyOn(TestBed.inject(ToastService), 'emitNewToast').mockImplementation(() => {});
    settled = [];
    tracker.onTaskSettled().subscribe(id => settled.push(id));
  });

  /** The open progress subscriptions, keyed by migration id. */
  async function opened(): Promise<Map<string, TestOperation>> {
    await tick();
    return new Map<string, TestOperation>(
      apollo.match(MigrationProgressDocument).map(op => [op.operation.variables['input'].migrationId, op]),
    );
  }

  async function push(
    op: TestOperation,
    event: { task?: MigrationProgressDetail; summary?: MigrationSummaryDetail },
  ) {
    op.flushData({
      migrationProgress: {
        __typename: 'MigrationProgress',
        task: event.task ?? null,
        summary: event.summary ?? null,
      },
    });
    await tick();
  }

  /** The backend ends a migration's stream once its directories have been refreshed. */
  async function end(op: TestOperation) {
    op.complete();
    await tick();
  }

  describe('track', () => {
    it('opens one progress subscription per migration, however many of its tasks are passed or how often', async () => {
      /*
        F1
        Given two active tasks of migration "m1" and one active task of migration "m2"
        When track() is called with all three, and then again with the same tasks
        Then exactly one MigrationProgress subscription is opened for "m1" and one for "m2"
      */
      const tasks = [
        aMigrationTask({ migrationId: 'm1', status: Pending }),
        aMigrationTask({ migrationId: 'm1', status: Processing }),
        aMigrationTask({ migrationId: 'm2', status: Pending }),
      ];

      tracker.track(tasks);
      tracker.track(tasks);

      expect([...(await opened()).keys()]).toEqual(['m1', 'm2']);
    });

    it('ignores tasks that have already reached a terminal status', async () => {
      /*
        Given a completed, a failed and a cancelled task, each of its own migration
        When track() is called with them
        Then no subscription is opened
      */
      tracker.track([
        aMigrationTask({ status: Completed }),
        aMigrationTask({ status: Failed }),
        aMigrationTask({ status: Cancelled }),
      ]);

      await tick();
      apollo.verify();
    });

    it('publishes each task frame in liveProgress and each summary in migrationSummaries', async () => {
      /*
        Given a tracked migration "m1" with two running tasks
        When the backend pushes a frame for each task, then a summary with 2 active,
          then a later frame for the first task
        Then liveProgress holds the latest frame of each task
        And migrationSummaries holds the summary under "m1"
      */
      const first = aMigrationTask({ migrationId: 'm1', status: Processing });
      const second = aMigrationTask({ migrationId: 'm1', status: Processing });
      tracker.track([first, second]);
      const op = (await opened()).get('m1')!;

      await push(op, { task: aProgressFrame(first.id, Processing, 200) });
      const secondFrame = aProgressFrame(second.id, Processing, 100);
      await push(op, { task: secondFrame });
      const summary = aMigrationSummary('m1', { total: 2, active: 2 });
      await push(op, { summary });
      const latest = aProgressFrame(first.id, Processing, 600);
      await push(op, { task: latest });

      expect(tracker.liveProgress().get(first.id)).toEqual(latest);
      expect(tracker.liveProgress().get(second.id)).toEqual(secondFrame);
      expect(tracker.migrationSummaries().get('m1')).toEqual(summary);
    });

    it('announces each task that settles, whatever its outcome', async () => {
      /*
        F2
        Given a tracked migration with three running tasks
        When the backend pushes a COMPLETED, a FAILED and a CANCELLED frame, one per task
        Then onTaskSettled() emits the three task ids in that order
      */
      const tasks = [Processing, Processing, Pending].map(status => aMigrationTask({ migrationId: 'm1', status }));
      tracker.track(tasks);
      const op = (await opened()).get('m1')!;

      await push(op, { task: aProgressFrame(tasks[0].id, Completed, 1000) });
      await push(op, { task: aProgressFrame(tasks[1].id, Failed, 300) });
      await push(op, { task: aProgressFrame(tasks[2].id, Cancelled) });

      expect(settled).toEqual(tasks.map(task => task.id));
    });

    it('refreshes the directories of a migration of one file only once its stream ends', async () => {
      /*
        F2
        Given a tracked migration "m1" of one task moving "local/a/x.mp4" to "local/b/x.mp4"
        When the backend pushes its COMPLETED frame together with a summary of 0 active
        Then no Migrated event is emitted yet
        When the stream ends
        Then a Migrated event is emitted once for "local/a" and "local/b"
      */
      const task = aMigrationTask({
        migrationId: 'm1', status: Processing, sourcePath: 'local/a/x.mp4', targetPath: 'local/b/x.mp4',
      });
      tracker.track([task]);
      const op = (await opened()).get('m1')!;

      await push(op, {
        task: aProgressFrame(task.id, Completed, 1000),
        summary: aMigrationSummary('m1', { total: 1, completed: 1 }),
      });
      expect(emitMigrated).not.toHaveBeenCalled();

      await end(op);

      expect(emitMigrated).toHaveBeenCalledExactlyOnceWith('local/a', 'local/b');
    });

    it('refreshes each directory pair of the completed tasks once when the migration ends', async () => {
      /*
        F2
        Given a tracked migration with four tasks:
          two moving from "local/a" to "local/b",
          one moving from "local/c" to "local/b",
          and one moving from "local/d" to "local/b"
        When the backend pushes COMPLETED frames for the first three, a FAILED frame for the
          fourth, a final summary with 0 active, and ends the stream
        Then a Migrated event is emitted once for ("local/a", "local/b")
        And once for ("local/c", "local/b")
        And none for ("local/d", "local/b")
      */
      const tasks = [
        aMigrationTask({ migrationId: 'm1', status: Processing, sourcePath: 'local/a/1.mp4', targetPath: 'local/b/1.mp4' }),
        aMigrationTask({ migrationId: 'm1', status: Pending, sourcePath: 'local/a/2.mp4', targetPath: 'local/b/2.mp4' }),
        aMigrationTask({ migrationId: 'm1', status: Pending, sourcePath: 'local/c/3.mp4', targetPath: 'local/b/3.mp4' }),
        aMigrationTask({ migrationId: 'm1', status: Processing, sourcePath: 'local/d/4.mp4', targetPath: 'local/b/4.mp4' }),
      ];
      tracker.track(tasks);
      const op = (await opened()).get('m1')!;

      for (const task of tasks.slice(0, 3)) {
        await push(op, { task: aProgressFrame(task.id, Completed, 1000) });
      }
      await push(op, { task: aProgressFrame(tasks[3].id, Failed, 10) });
      await push(op, { summary: aMigrationSummary('m1', { total: 4, completed: 3, failed: 1 }) });
      await end(op);

      expect(emitMigrated.mock.calls).toEqual([
        ['local/a', 'local/b'],
        ['local/c', 'local/b'],
      ]);
    });

    it('refreshes nothing when the stream ends while the migration still has active tasks', async () => {
      /*
        Given a tracked migration whose task has completed but which still counts 1 active
        When the stream ends without a summary of 0 active (e.g. the connection dropped)
        Then no Migrated event is emitted
      */
      const task = aMigrationTask({ migrationId: 'm1', status: Processing });
      tracker.track([task, aMigrationTask({ migrationId: 'm1', status: Pending })]);
      const op = (await opened()).get('m1')!;

      await push(op, {
        task: aProgressFrame(task.id, Completed, 1000),
        summary: aMigrationSummary('m1', { total: 2, active: 1, completed: 1 }),
      });
      await end(op);

      expect(emitMigrated).not.toHaveBeenCalled();
    });

    it('can track a migration again once its subscription has ended', async () => {
      /*
        Given a tracked migration whose subscription ended in an error
        When track() is called with one of its active tasks again
        Then a new MigrationProgress subscription is opened for the migration
      */
      const task = aMigrationTask({ migrationId: 'm1', status: Processing });
      tracker.track([task]);
      (await opened()).get('m1')!.networkError(new Error('socket closed'));
      await tick();

      tracker.track([task]);

      expect((await opened()).has('m1')).toBe(true);
    });
  });

  describe('trackMigration', () => {
    it('keeps one subscription per migration but remembers tasks passed in later calls', async () => {
      /*
        Given trackMigration() was called for "m1" with task t1 moving from "local/a"
        When trackMigration() is called again for "m1" with task t2 moving from "local/c"
        And the backend pushes COMPLETED frames for t1 and t2, a summary with 0 active, and ends
        Then only one MigrationProgress subscription was opened
        And Migrated events are emitted for both "local/a" and "local/c"
      */
      const t1 = aMigrationTask({ migrationId: 'm1', status: Processing, sourcePath: 'local/a/1.mp4', targetPath: 'local/b/1.mp4' });
      const t2 = aMigrationTask({ migrationId: 'm1', status: Pending, sourcePath: 'local/c/2.mp4', targetPath: 'local/b/2.mp4' });
      tracker.trackMigration('m1', [t1]);
      tracker.trackMigration('m1', [t2]);

      await tick();
      const ops = apollo.match(MigrationProgressDocument);
      expect(ops).toHaveLength(1);

      await push(ops[0], { task: aProgressFrame(t1.id, Completed, 1000) });
      await push(ops[0], { task: aProgressFrame(t2.id, Completed, 1000) });
      await push(ops[0], { summary: aMigrationSummary('m1', { total: 2, completed: 2 }) });
      await end(ops[0]);

      expect(emitMigrated.mock.calls).toEqual([
        ['local/a', 'local/b'],
        ['local/c', 'local/b'],
      ]);
    });

    it('gives the summary of a migration that had already ended, refreshing nothing', async () => {
      /*
        Given a migration whose tasks all finished before this tab started watching it
        When trackMigration() is called and the backend pushes only a summary with 0 active, then ends
        Then migrationSummaries holds that summary
        And no Migrated event is emitted
      */
      tracker.trackMigration('m1');
      const op = (await opened()).get('m1')!;

      const summary = aMigrationSummary('m1', { total: 2, completed: 1, failed: 1 });
      await push(op, { summary });
      await end(op);

      expect(tracker.migrationSummaries().get('m1')).toEqual(summary);
      expect(emitMigrated).not.toHaveBeenCalled();
    });
  });

  describe('trackTasksInDirectory', () => {
    it('tracks only active tasks whose source or target sits directly in the directory', async () => {
      /*
        Given the backend lists four active tasks:
          one with source in "local/a",
          one with target in "local/a",
          one with source in a subdirectory "local/a/sub",
          and one with neither source nor target in "local/a"
        When trackTasksInDirectory("local/a") is called
        Then the task list is queried for active statuses only
        And progress subscriptions are opened for the first two tasks only
      */
      const leaving = aMigrationTask({ status: Processing, sourcePath: 'local/a/1.mp4', targetPath: 'local/b/1.mp4' });
      const arriving = aMigrationTask({ status: Pending, sourcePath: 'local/c/2.mp4', targetPath: 'local/a/2.mp4' });
      const nested = aMigrationTask({ status: Pending, sourcePath: 'local/a/sub/3.mp4', targetPath: 'local/b/3.mp4' });
      const elsewhere = aMigrationTask({ status: Processing, sourcePath: 'local/c/4.mp4', targetPath: 'local/d/4.mp4' });

      tracker.trackTasksInDirectory('local/a');

      await tick();
      const query = apollo.expectOne(GetMigrationTasksDocument);
      expect(query.operation.variables['input'].statusFilter).toEqual(ACTIVE_MIGRATION_STATUSES);
      query.flushData({
        getMigrationTasks: {
          __typename: 'MigrationTaskListResult',
          totalCount: 4,
          page: 1,
          pageSize: 100,
          tasks: [leaving, arriving, nested, elsewhere],
        },
      });

      expect([...(await opened()).keys()]).toEqual([leaving.migrationId, arriving.migrationId]);
    });
  });

  describe('retry', () => {
    async function answerRetry(op: TestOperation, taskId: string) {
      op.flushData({
        retryMigrationTask: {
          __typename: 'MigrationTaskMutationResult',
          success: true,
          errorMessage: null,
          task: { __typename: 'MigrationTask', id: taskId, status: Pending },
        },
      });
      await tick();
    }

    it('re-queues the task, then follows its migration until it ends', async () => {
      /*
        F3
        Given a failed task of migration "m1" moving "local/a/x.mp4" to "local/b/x.mp4"
        When retry() is called for it
        Then a RetryMigrationTask mutation is sent for the task, and no subscription yet
        When the mutation succeeds
        Then a MigrationProgress subscription is opened for "m1"
        When the backend pushes a COMPLETED frame for the task, a summary with 0 active, and ends
        Then onTaskSettled() emits the task id
        And a Migrated event is emitted for "local/a" and "local/b"
      */
      const task = aMigrationTask({
        migrationId: 'm1', status: Failed, sourcePath: 'local/a/x.mp4', targetPath: 'local/b/x.mp4',
      });

      tracker.retry(task);
      await tick();
      const retryOp = apollo.expectOne(RetryMigrationTaskDocument);
      expect(retryOp.operation.variables['input']).toEqual({ taskId: task.id });
      expect(apollo.match(MigrationProgressDocument)).toHaveLength(0);

      await answerRetry(retryOp, task.id);
      const op = (await opened()).get('m1')!;
      await push(op, { task: aProgressFrame(task.id, Completed, 1000) });
      await push(op, { summary: aMigrationSummary('m1', { total: 1, completed: 1 }) });
      await end(op);

      expect(settled).toEqual([task.id]);
      expect(emitMigrated).toHaveBeenCalledExactlyOnceWith('local/a', 'local/b');
    });

    it('sends a single retry even when clicked twice', async () => {
      /*
        Given a failed task
        When retry() is called twice for it before the first retry is answered
        Then exactly one RetryMigrationTask mutation is sent
      */
      const task = aMigrationTask({ status: Failed });

      tracker.retry(task);
      tracker.retry(task);

      await tick();
      expect(apollo.match(RetryMigrationTaskDocument)).toHaveLength(1);
    });

    it('keeps the task failed, says why and follows nothing when the retry is refused', async () => {
      /*
        F3
        Given a failed task
        When retry() is called and the backend refuses with "only failed tasks can be retried"
        Then an error toast carries "only failed tasks can be retried"
        And no MigrationProgress subscription is opened
        And a later retry() sends a new RetryMigrationTask mutation
      */
      const task = aMigrationTask({ status: Failed });

      tracker.retry(task);
      await tick();
      apollo.expectOne(RetryMigrationTaskDocument).graphqlErrors([
        { message: 'only failed tasks can be retried' } as never,
      ]);
      await tick();

      expect(toast).toHaveBeenCalledExactlyOnceWith(
        expect.stringContaining('only failed tasks can be retried'), ToastType.Error,
      );
      expect(apollo.match(MigrationProgressDocument)).toHaveLength(0);

      tracker.retry(task);
      await tick();
      expect(apollo.match(RetryMigrationTaskDocument)).toHaveLength(1);
    });
  });

  describe('forget', () => {
    it("drops a task's live frame but keeps following its migration", async () => {
      /*
        F4
        Given a tracked migration "m1" with two tasks, the first with a PROCESSING frame in liveProgress
        When forget() is called for the first task
        Then liveProgress no longer holds a frame for it
        And the subscription stays open: a later frame for the second task still lands in liveProgress
        And track() with the first task opens no second subscription
      */
      const first = aMigrationTask({ migrationId: 'm1', status: Processing });
      const second = aMigrationTask({ migrationId: 'm1', status: Pending });
      tracker.track([first, second]);
      const op = (await opened()).get('m1')!;
      await push(op, { task: aProgressFrame(first.id, Processing, 300) });

      tracker.forget(first.id);

      expect(tracker.liveProgress().has(first.id)).toBe(false);
      const secondFrame = aProgressFrame(second.id, Processing, 100);
      await push(op, { task: secondFrame });
      expect(tracker.liveProgress().get(second.id)).toEqual(secondFrame);

      tracker.track([first]);
      // The open one was already taken by opened() above, so any match now would be a second.
      expect((await opened()).size).toBe(0);
    });
  });
});
