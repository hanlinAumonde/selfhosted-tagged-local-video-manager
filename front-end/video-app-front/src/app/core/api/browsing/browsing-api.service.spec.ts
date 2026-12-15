import { TestBed } from '@angular/core/testing';
import { ApolloTestingController, ApolloTestingModule } from 'apollo-angular/testing';

import { BrowsingApiService } from './browsing-api.service';
import {
  SearchInDirectoryDocument,
  BatchUpdateSubscriptionDocument,
  BatchResultType,
  DirectoryDeletionStrategy,
  BatchDeleteSubscriptionDocument,
} from '@core/graphql/generated/graphql';
import { apolloAsInTheApp } from '@testing/apollo-testing';
import { record, tick } from '@testing/result-recorder';

describe('BrowsingApiService', () => {
  let service: BrowsingApiService;
  let apollo: ApolloTestingController;

  beforeEach(() => {
    vi.useFakeTimers();
    TestBed.configureTestingModule({ imports: [ApolloTestingModule] });
    service = TestBed.inject(BrowsingApiService);
    apollo = apolloAsInTheApp();
  });

  afterEach(() => vi.useRealTimers());

  it('leaves blank directory-search fields out of the request', async () => {
    /*
      Given a search in directory "local/a" with an empty name, no author and tag "4k"
      When searchInDirectoryQuery() is subscribed
      Then the request carries the directory and tag "4k"
      And carries no name keyword and no author keyword
    */
    record(service.searchInDirectoryQuery('local/a', '', undefined, ['4k']));
    await tick();

    const input = apollo.expectOne(SearchInDirectoryDocument).operation.variables['input'];
    expect(input.path).toEqual({ relativePath: 'local/a' });
    expect(input.tags).toEqual(['4k']);
    expect(input.name.keyWord).toBeUndefined();
    expect(input.author.keyWord).toBeUndefined();
  });

  it('flattens batch progress into status, result type and message', async () => {
    /*
      Given batchUpdateVideosSubscription() is subscribed for videos "v1" and "v2" with author "bob"
      When the backend pushes a progress frame and then a final frame with a Success result and a message
      Then the request carries both video ids and author "bob"
      And the emitted data is the status of each frame, with the result type and message of the final one
    */
    const progress = record(service.batchUpdateVideosSubscription({
      relativePath: { relativePath: 'local/a' },
      videoIds: ['v1', 'v2'],
      author: 'bob',
    }));
    await tick();

    const op = apollo.expectOne(BatchUpdateSubscriptionDocument);
    expect(op.operation.variables['input']).toMatchObject({ videoIds: ['v1', 'v2'], author: 'bob' });
    const frame = (status: string, result: { resultType: BatchResultType; message: string } | null) => ({
      batchUpdateSubscription: {
        __typename: 'BatchOperationStatus',
        status,
        result: result && { __typename: 'VideosBatchOperationResult', ...result },
      },
    });
    op.flushData(frame('1/2 updated', null));
    await tick();
    op.flushData(frame('done', { resultType: BatchResultType.Success, message: '2 videos updated' }));
    await tick();

    expect(progress.results.map(r => r.data)).toEqual([
      { status: '1/2 updated', result: { resultType: undefined, message: undefined } },
      { status: 'done', result: { resultType: BatchResultType.Success, message: '2 videos updated' } },
    ]);
  });

  it('sends a folder disposition only for a directory delete that has one', async () => {
    /*
      Given batchDeleteVideosSubscription() is subscribed once for videos "v1" and "v2"
      And once for directory "local/a" with disposition DeleteFolder
      Then the first request carries no directoryDeletion
      And the second carries DeleteFolder
    */
    record(service.batchDeleteVideosSubscription({ relativePath: { relativePath: 'local/a' }, videoIds: ['v1', 'v2'] }));
    record(service.batchDeleteVideosSubscription({
      videoIds: [],
      relativePath: { relativePath: 'local/a' },
      directoryDeletion: DirectoryDeletionStrategy.DeleteFolder,
    }));
    await tick();

    const [byIds, byDirectory] = apollo.match(BatchDeleteSubscriptionDocument).map(op => op.operation.variables['input']);
    expect(byIds.videoIds).toEqual(['v1', 'v2']);
    expect(byIds.directoryDeletion).toBeUndefined();
    expect(byDirectory.relativePath).toEqual({ relativePath: 'local/a' });
    expect(byDirectory.directoryDeletion).toBe(DirectoryDeletionStrategy.DeleteFolder);
  });
});
