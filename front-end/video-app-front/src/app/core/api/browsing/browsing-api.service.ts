import { inject, Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import {
  BrowseDirectoryGQL,
  ListSubdirectoriesGQL,
  SearchInDirectoryGQL,
  CreateDirectoryGQL,
  VideosBatchOperationInput,
  GetDirectoryMetadataGQL,
  BatchUpdateSubscriptionGQL,
  BatchDeleteSubscriptionGQL,
} from '@core/graphql/generated/graphql';
import { ResultState, withoutUndefined } from '@core/graphql/result-state';
import { GraphqlResultService } from '@core/graphql/graphql-result.service';
import {
  BatchUpdateVideosDetail,
  BrowseDirectoryDetail,
  CreateDirectoryDetail,
  DirectoryMetadataDetail,
} from './browsing-api.model';

@Injectable({ providedIn: 'root' })
export class BrowsingApiService {
  private results = inject(GraphqlResultService);
  private browseDirectoryGQL = inject(BrowseDirectoryGQL);
  private listSubdirectoriesGQL = inject(ListSubdirectoriesGQL);
  private searchInDirectoryGQL = inject(SearchInDirectoryGQL);
  private getDirectoryMetadataGQL = inject(GetDirectoryMetadataGQL);
  private createDirectoryGQL = inject(CreateDirectoryGQL);
  private batchUpdateVideosSubscriptionGQL = inject(BatchUpdateSubscriptionGQL);
  private batchDeleteVideosSubscriptionGQL = inject(BatchDeleteSubscriptionGQL);

  browseDirectoryQuery(relativePath?: string, 
                       skipCache: boolean = false, 
                       recursiveCalculation: boolean = true): Observable<ResultState<BrowseDirectoryDetail>> {
    return this.results.toResultState(
      this.browseDirectoryGQL.watch({
        variables: { 
          input: { 
            relativePath: relativePath,
            skipCache: skipCache,
            recursiveCalculation: recursiveCalculation
          } 
        }
      }).valueChanges,
      (data) => withoutUndefined(data.browseDirectory ?? []) as BrowseDirectoryDetail
    )
  }

  /**
   * The names of the folders directly under a directory, whether or not they hold videos.
   *
   * A no-cache fetch: folders come and go outside the app, and a kept answer would first
   * show the ones that are gone.
   */
  listSubdirectoriesQuery(relativePath?: string): Observable<ResultState<string[]>> {
    return this.results.toResultState(
      this.listSubdirectoriesGQL.fetch({
        variables: { input: { relativePath: relativePath } },
        fetchPolicy: 'no-cache'
      }),
      (data) => withoutUndefined(data.listSubdirectories ?? []),
      false
    )
  }

  /**
   * Search the catalogued videos under a directory and everything below it.
   *
   * A one-shot fetch rather than a watch query: a search is something the user asks for,
   * not a view that should re-run itself.
   */
  searchInDirectoryQuery(relativePath: string,
                         name?: string,
                         author?: string,
                         tags: string[] = []): Observable<ResultState<BrowseDirectoryDetail>> {
    return this.results.toResultState(
      this.searchInDirectoryGQL.fetch({
        variables: {
          input: {
            path: { relativePath: relativePath },
            name: { keyWord: name || undefined },
            author: { keyWord: author || undefined },
            tags: tags
          }
        }
      }),
      (data) => withoutUndefined(data.searchInDirectory ?? []) as BrowseDirectoryDetail,
      false
    )
  }

  getDirectoryMetadataQuery(relativePath?: string): Observable<ResultState<DirectoryMetadataDetail>> {
    return this.results.toResultState(
      this.getDirectoryMetadataGQL.fetch({
        variables: { input: { relativePath: relativePath } }
      }),
      (data) => ({
        totalSize: data.getDirectoryMetadata?.totalSize ?? 0,
        lastModifiedTime: data.getDirectoryMetadata?.lastModifiedTime ?? ''
      } as DirectoryMetadataDetail),
      false
    )
  }

  createDirectoryMutation(parentPath: string | undefined, name: string): Observable<ResultState<CreateDirectoryDetail>> {
    return this.results.toResultState(
      this.createDirectoryGQL.mutate({
        variables: {
          input: {
            parentPath: { relativePath: parentPath },
            name: name
          }
        }
      }),
      (data) => (data.createDirectory ?? null) as CreateDirectoryDetail | null,
      false
    )
  }

  private batchOperationDataConverter(subscriptionResult: any): BatchUpdateVideosDetail {
    return {
      result: {
        resultType: subscriptionResult?.result?.resultType ?? undefined,
        message: subscriptionResult?.result?.message ?? undefined
      },
      status: subscriptionResult?.status ?? undefined
    } as BatchUpdateVideosDetail
  }

  batchUpdateVideosSubscription(input: VideosBatchOperationInput){
    return this.results.toResultState(
      this.batchUpdateVideosSubscriptionGQL.subscribe({
        variables: {
          input: {
            videoIds: input.videoIds,
            relativePath: input.relativePath,
            tagsOperation: input.tagsOperation ?? undefined,
            author: input.author ?? undefined,
            seriesOperation: input.seriesOperation ?? undefined,
          }
        }
      }),
      (data) => this.batchOperationDataConverter(data.batchUpdateSubscription)
    )
  }

  batchDeleteVideosSubscription(input: VideosBatchOperationInput){
    return this.results.toResultState(
      this.batchDeleteVideosSubscriptionGQL.subscribe({
        variables: {
          input: {
            videoIds: input.videoIds,
            relativePath: input.relativePath,
            directoryDeletion: input.directoryDeletion ?? undefined
          }
        }
      }),
      (data) => this.batchOperationDataConverter(data.batchDeleteSubscription)
    )
  }
}
