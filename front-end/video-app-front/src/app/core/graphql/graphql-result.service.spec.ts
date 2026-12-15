import { TestBed } from '@angular/core/testing';
import { ApolloTestingController, ApolloTestingModule } from 'apollo-angular/testing';
import { MockInstance } from 'vitest';

import { BrowsingApiService } from '@core/api/browsing/browsing-api.service';
import { MigrationApiService } from '@core/api/migration/migration-api.service';
import { GetMigrationTasksDocument, BrowseDirectoryDocument } from './generated/graphql';
import { ToastType } from '@core/toast/toast.model';
import { ToastService } from '@core/toast/toast.service';
import { aMigrationTask } from '@testing/migration-fixtures';
import { aBrowseNode } from '@testing/video-fixtures';
import { apolloAsInTheApp } from '@testing/apollo-testing';
import { record, tick } from '@testing/result-recorder';

/** Seen through two API services: one-off queries of one, watched queries of the other. */
describe('GraphqlResultService', () => {
  let migrationApi: MigrationApiService;
  let browsingApi: BrowsingApiService;
  let apollo: ApolloTestingController;
  let toast: MockInstance<ToastService['emitNewToast']>;

  beforeEach(() => {
    vi.useFakeTimers();
    TestBed.configureTestingModule({ imports: [ApolloTestingModule] });
    migrationApi = TestBed.inject(MigrationApiService);
    browsingApi = TestBed.inject(BrowsingApiService);
    apollo = apolloAsInTheApp();
    toast = vi.spyOn(TestBed.inject(ToastService), 'emitNewToast').mockImplementation(() => {});
  });

  afterEach(() => vi.useRealTimers());

  const taskList = (tasks = [aMigrationTask(), aMigrationTask()]) => ({
    getMigrationTasks: { __typename: 'MigrationTaskListResult', totalCount: tasks.length, page: 1, pageSize: 10, tasks },
  });

  describe('result state', () => {
    it('reports a one-off query as loaded with the extracted data', async () => {
      /*
        Given the backend answers getMigrationTasks with two tasks
        When getMigrationTasksQuery() is subscribed
        Then it emits one result with loading false, no error and the task list as data
        And the stream completes
      */
      const answer = taskList();
      const tasks = record(migrationApi.getMigrationTasksQuery({ page: 1, pageSize: 10 }));
      await tick();

      apollo.expectOne(GetMigrationTasksDocument).flushData(answer);
      await tick();

      expect(tasks.results).toEqual([{ loading: false, error: null, data: answer.getMigrationTasks }]);
      expect(tasks.completed).toBe(true);
    });

    it('reports a watched query as loading until the backend answers', async () => {
      /*
        Given browseDirectoryQuery() is subscribed for directory "local/a"
        When the backend has not answered yet
        Then the latest result has loading true
        When the backend answers with two entries
        Then the latest result has loading false, no error and both entries as data
      */
      const listing = record(browsingApi.browseDirectoryQuery('local/a'));
      await tick();

      expect(listing.results.at(-1)?.loading).toBe(true);

      const entries = [aBrowseNode({ isDir: true, name: 'sub' }), aBrowseNode()];
      const op = apollo.expectOne(BrowseDirectoryDocument);
      expect(op.operation.variables['input'].relativePath).toBe('local/a');
      op.flushData({ browseDirectory: entries });
      await tick();

      expect(listing.results.at(-1)).toEqual({ loading: false, error: null, data: entries });
    });

    it('turns a failed request into an error result and shows an error toast', async () => {
      /*
        Given getMigrationTasksQuery() is subscribed
        When the request fails with a network error "socket closed"
        Then the stream emits one result with loading false, data null and an error mentioning "socket closed"
        And completes instead of erroring
        And an error toast mentioning "socket closed" is shown
      */
      const tasks = record(migrationApi.getMigrationTasksQuery({ page: 1, pageSize: 10 }));
      await tick();

      apollo.expectOne(GetMigrationTasksDocument).networkError(new Error('socket closed'));
      await tick();

      expect(tasks.results).toEqual([
        { loading: false, data: null, error: expect.stringContaining('socket closed') },
      ]);
      expect(tasks.completed).toBe(true);
      expect(tasks.errored).toBe(false);
      expect(toast).toHaveBeenCalledExactlyOnceWith(expect.stringContaining('socket closed'), ToastType.Error);
    });

    it('shows no toast for a successful request', async () => {
      /*
        Given getMigrationTasksQuery() is subscribed
        When the backend answers successfully
        Then no toast is shown
      */
      record(migrationApi.getMigrationTasksQuery({ page: 1, pageSize: 10 }));
      await tick();

      apollo.expectOne(GetMigrationTasksDocument).flushData(taskList());
      await tick();

      expect(toast).not.toHaveBeenCalled();
    });
  });

  describe('auth errors', () => {
    it('leaves auth failures to the auth error link rather than toasting them again', async () => {
      /*
        Given a query fails with code UNAUTHENTICATED, another with FORBIDDEN, another with AUTH_UNAVAILABLE
        Then each result reports its error
        And GraphqlResultService shows no toast of its own for any of them
      */
      const results = [];
      for (const code of ['UNAUTHENTICATED', 'FORBIDDEN', 'AUTH_UNAVAILABLE']) {
        const tasks = record(migrationApi.getMigrationTasksQuery({ page: 1, pageSize: 10 }));
        await tick();
        apollo.expectOne(GetMigrationTasksDocument).flush({ data: null, errors: [{ message: code, extensions: { code } }] });
        await tick();
        results.push(tasks.results.at(-1));
      }

      expect(results.map(r => r?.error)).toEqual(['UNAUTHENTICATED', 'FORBIDDEN', 'AUTH_UNAVAILABLE']);
      expect(toast).not.toHaveBeenCalled();
    });
  });
});
