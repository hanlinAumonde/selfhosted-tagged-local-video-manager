import { inject, Injectable } from '@angular/core';
import {
  MyLovedVideosGQL,
  MyViewHistoryGQL,
  GetSuggestionsGQL,
  GetTopTagsAsSuggestionGQL,
  GetTopTagsGQL,
  GetVideoByIdGQL,
  SearchVideosGQL,
  RandomVideosGQL,
  RecordVideoViewGQL,
  SetVideoLovedGQL,
  QueryGetSuggestionsArgs,
  SearchField,
  UpdateVideoMetadataGQL,
  VideoSearchInput,
  SearchFrom,
  VideoSortOption,
  BrowseDirectoryGQL,
  SearchInDirectoryGQL,
  CreateDirectoryGQL,
  DeleteVideoGQL,
  VideosBatchOperationInput,
  GetDirectoryMetadataGQL,
  BatchUpdateSubscriptionGQL,
  BatchDeleteSubscriptionGQL,
  SearchSeriesByPrefixGQL,
  GetSeriesVideosGQL,
  SeriesFieldInput,
  SeriesOperationInput,
  MigrationPreflightGQL,
  MigrationPreflightInput,
  CreateMigrationTaskGQL,
  CreateMigrationTaskInput,
  CancelMigrationTaskGQL,
  MigrationTaskActionInput,
  GetMigrationTasksGQL,
  MigrationTaskQueryInput,
  MigrationProgressGQL,
  RetryMigrationTaskGQL,
  MigrationBatchPreflightGQL,
  MigrationBatchPreflightInput,
  CreateMigrationBatchGQL,
  CreateMigrationBatchInput,
  CancelMigrationBatchGQL,
  RetryMigrationBatchGQL,
  MigrationBatchActionInput,
  MigrationBatchProgressGQL,
} from '../../core/graphql/generated/graphql';
import {
  catchError,
  debounceTime,
  distinctUntilChanged,
  map,
  Observable,
  of,
  switchMap,
  tap
} from 'rxjs';
import { ObservableQuery } from '@apollo/client';
import { DeepPartial } from '@apollo/client/utilities';
import {
  BatchUpdateVideosDetail,
  BrowseDirectoryDetail,
  CancelMigrationTaskDetail,
  RetryMigrationTaskDetail,
  CreateDirectoryDetail,
  CreateMigrationBatchDetail,
  CreateMigrationTaskDetail,
  DeleteVideoDetail,
  DirectoryMetadataDetail,
  GetTopTagsDetail,
  MigrationBatchPreflightDetail,
  MigrationBatchProgressDetail,
  MigrationBatchSummaryDetail,
  MigrationPreflightDetail,
  MigrationProgressDetail,
  MigrationTaskListDetail,
  ResultState,
  SearchVideosDetail,
  SearchedVideo,
  SeriesVideosDetail,
  VideoDetail,
  VideoLovedDetail,
  VideoMutationDetail,
  VideoRecordViewDetail
} from '../../shared/models/GQL-result.model';
import { LibraryListKind } from '../../shared/models/search.model';
import { Apollo } from 'apollo-angular';
import { ValidationService } from '../validation-service/validation.service';
import { ToastService } from '../toast-service/toast.service';
import { ToastType } from '../../shared/models/toast.model';
import { authErrorCode } from '../../core/graphql/auth-error-link';

@Injectable({
  providedIn: 'root',
})
export class GqlService {
  private getSuggestionsGQL = inject(GetSuggestionsGQL)
  private getTopTagsAsSuggestionGQL = inject(GetTopTagsAsSuggestionGQL)
  private getTopTagsGQL = inject(GetTopTagsGQL)
  private getVideoByIdGQL = inject(GetVideoByIdGQL)
  private searchVideosGQL = inject(SearchVideosGQL)
  private randomVideosGQL = inject(RandomVideosGQL)
  private myLovedVideosGQL = inject(MyLovedVideosGQL)
  private myViewHistoryGQL = inject(MyViewHistoryGQL)
  private recordVideoViewGQL = inject(RecordVideoViewGQL)
  private setVideoLovedGQL = inject(SetVideoLovedGQL)
  private updateVideoMetadataGQL = inject(UpdateVideoMetadataGQL)
  private browseDirectoryGQL = inject(BrowseDirectoryGQL)
  private searchInDirectoryGQL = inject(SearchInDirectoryGQL)
  private deleteVideoGQL = inject(DeleteVideoGQL)
  private createDirectoryGQL = inject(CreateDirectoryGQL)
  private getDirectoryMetadataGQL = inject(GetDirectoryMetadataGQL)
  private batchUpdateVideosSubscriptionGQL = inject(BatchUpdateSubscriptionGQL)
  private batchDeleteVideosSubscriptionGQL = inject(BatchDeleteSubscriptionGQL)
  private searchSeriesByPrefixGQL = inject(SearchSeriesByPrefixGQL)
  private getSeriesVideosGQL = inject(GetSeriesVideosGQL)
  private migrationPreflightGQL = inject(MigrationPreflightGQL)
  private createMigrationTaskGQL = inject(CreateMigrationTaskGQL)
  private cancelMigrationTaskGQL = inject(CancelMigrationTaskGQL)
  private getMigrationTasksGQL = inject(GetMigrationTasksGQL)
  private migrationProgressGQL = inject(MigrationProgressGQL)
  private retryMigrationTaskGQL = inject(RetryMigrationTaskGQL)
  private migrationBatchPreflightGQL = inject(MigrationBatchPreflightGQL)
  private createMigrationBatchGQL = inject(CreateMigrationBatchGQL)
  private cancelMigrationBatchGQL = inject(CancelMigrationBatchGQL)
  private retryMigrationBatchGQL = inject(RetryMigrationBatchGQL)
  private migrationBatchProgressGQL = inject(MigrationBatchProgressGQL)
  private validationService = inject(ValidationService);
  private toastService = inject(ToastService);

  private filterUndefinedResult<T>(result : T[]){
    return result.filter((r) => r != undefined)
  }

  initialSignalData<T>(data: T): ResultState<T> {
    return {
      loading: true,
      error: null,
      data: data
    } 
  }

  private toResultStateObservable<TData, TResult>(
    gqlObservable: Observable<ObservableQuery.Result<TData, "empty" | "complete" | "streaming" | "partial"> | Apollo.MutateResult<TData>>,
    dataExtractor: (data: NonNullable<TData> | NonNullable<DeepPartial<TData>>) => TResult | null,
    isWatchQuery: boolean = true,
  ): Observable<ResultState<TResult>> {
    return gqlObservable.pipe(
        tap(result => {
          // The auth error link has already dealt with these: a redirect or its own toast.
          if (result.error && !authErrorCode(result.error)) this.reportError(result.error.message);
        }),
        map(result => ({
          loading: isWatchQuery? (result.loading ?? true) : false,
          error: result.error?.message ?? null,
          data: result.data ? dataExtractor(result.data) : null
        })),
        catchError((error) => {
          const message = error.message ?? 'An unknown error occurred';
          this.reportError(message);
          return of<ResultState<TResult>>({ loading: false, error: message, data: null });
        }),
      )
  }

  private reportError(message: string) {
    this.toastService.emitNewToast(`Failed GraphQL request: ${message}`, ToastType.Error);
  }

  // ----------------------------Query----------------------------

  private getTopTagsAsSuggestionQuery(): Observable<ResultState<string[]>>{
    return this.toResultStateObservable(
      this.getTopTagsAsSuggestionGQL.fetch(),
      (data) => {
        return this.filterUndefinedResult(
          this.filterUndefinedResult(data?.getTopTags ?? []).map(tag => tag.name)
        );
      },
      false
    )
  }

  getSuggestionsQuery(formValueChanges: Observable<string | null>, field: SearchField): Observable<ResultState<string[]>> {
    return formValueChanges.pipe(
      this.validationService.filterValidInput(field),
      debounceTime(500),
      distinctUntilChanged(),
      switchMap(keyword => 
        (!keyword || keyword.length < 1)? 
        (field === SearchField.Tag? this.getTopTagsAsSuggestionQuery() : of(this.initialSignalData<string[]>([]))) 
        :
        this.toResultStateObservable(
          this.getSuggestionsGQL.fetch({
            variables: {
              input: {
                keyword: {
                  keyWord: keyword
                },
                suggestionType: field
              }
            } as QueryGetSuggestionsArgs
          }),
          (data) => this.filterUndefinedResult(data?.getSuggestions ?? []),
          false
        )        
      )
    )
  }

  getTopTagsQuery(limit? : number): Observable<ResultState<GetTopTagsDetail>> {
    return this.toResultStateObservable(
      this.getTopTagsGQL.fetch(),
      (data) => {
        const tags = this.filterUndefinedResult(
          this.filterUndefinedResult(data?.getTopTags ?? [])
            .filter(tag => tag.name && tag.count)
        ) as GetTopTagsDetail;
        return limit ? tags.slice(0, limit) : tags;
      },
      false
    )
  }
  
  searchVideosQuery(fromPage: SearchFrom,sortBy?: VideoSortOption, author?: string, title?: string,
                    currentPageNumber: number = 1, tags: string[] = []): Observable<ResultState<SearchVideosDetail>> {
    const input = {
      author: { keyWord: author ?? undefined },
      currentPageNumber: currentPageNumber,
      fromPage: fromPage,
      sortBy: sortBy,
      tags: tags,
      titleKeyword: { keyWord: title ?? undefined },
    } as VideoSearchInput;
    return this.toResultStateObservable(
      this.searchVideosGQL.watch({ variables: { input: input }}).valueChanges,
      (data) => ({
        pagination: data.SearchVideos?.pagination ?? { size: 0, currentPageNumber: 0, totalCount: 0 },
        videos: this.filterUndefinedResult(data.SearchVideos?.videos ?? [])
      } as SearchVideosDetail)
    )
  }

  /**
   * One random batch for the Random Picks rail.
   *
   * A no-cache fetch rather than a watch query: every draw is meant to be a new one, so a
   * batch is never worth keeping, and a cached one would first show the batch it replaces.
   */
  randomVideosQuery(tags: string[]): Observable<ResultState<SearchedVideo[]>> {
    return this.toResultStateObservable(
      this.randomVideosGQL.fetch({ variables: { input: { tags } }, fetchPolicy: 'no-cache' }),
      (data) => this.filterUndefinedResult(data.randomVideos ?? []) as SearchedVideo[],
      false
    )
  }

  /** One page of the current user's loved videos or watch history, in a search result's shape. */
  myLibraryQuery(list: LibraryListKind, page: number): Observable<ResultState<SearchVideosDetail>> {
    const variables = { input: { page } };
    const toDetail = (result: DeepPartial<SearchVideosDetail> | undefined) => ({
      pagination: result?.pagination ?? { size: 0, currentPageNumber: 0, totalCount: 0 },
      videos: this.filterUndefinedResult(result?.videos ?? []),
    } as SearchVideosDetail);
    return list === 'loved'
      ? this.toResultStateObservable(this.myLovedVideosGQL.watch({ variables }).valueChanges, data => toDetail(data.myLovedVideos))
      : this.toResultStateObservable(this.myViewHistoryGQL.watch({ variables }).valueChanges, data => toDetail(data.myViewHistory));
  }

  getVideoByIdQuery(videoId: string): Observable<ResultState<VideoDetail | null>> {
    return this.toResultStateObservable(
      this.getVideoByIdGQL.watch({ variables: { videoId } }).valueChanges,
      (data) => (data.getVideoById ?? null) as VideoDetail | null
    )
  }

  browseDirectoryQuery(relativePath?: string, 
                       skipCache: boolean = false, 
                       recursiveCalculation: boolean = true): Observable<ResultState<BrowseDirectoryDetail>> {
    return this.toResultStateObservable(
      this.browseDirectoryGQL.watch({
        variables: { 
          input: { 
            relativePath: relativePath,
            skipCache: skipCache,
            recursiveCalculation: recursiveCalculation
          } 
        }
      }).valueChanges,
      (data) => this.filterUndefinedResult(data.browseDirectory ?? []) as BrowseDirectoryDetail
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
    return this.toResultStateObservable(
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
      (data) => this.filterUndefinedResult(data.searchInDirectory ?? []) as BrowseDirectoryDetail,
      false
    )
  }

  getDirectoryMetadataQuery(relativePath?: string): Observable<ResultState<DirectoryMetadataDetail>> {
    return this.toResultStateObservable(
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

  searchSeriesByPrefixQuery(prefix: string, limit: number): Observable<ResultState<string[]>> {
    return this.toResultStateObservable(
      this.searchSeriesByPrefixGQL.fetch({ variables: { prefix: prefix ?? '', limit } }),
      (data) => this.filterUndefinedResult(data?.searchSeriesByPrefix ?? []),
      false
    )
  }

  getSeriesVideosQuery(name: string): Observable<ResultState<SeriesVideosDetail>> {
    return this.toResultStateObservable(
      this.getSeriesVideosGQL.watch({ variables: { name } }).valueChanges,
      (data) => this.filterUndefinedResult(data?.getSeriesVideos ?? []) as SeriesVideosDetail
    )
  }

  // ----------------------------Mutation----------------------------

  recordVideoViewMutation(videoId: string): Observable<ResultState<VideoRecordViewDetail>> {
    return this.toResultStateObservable(
      this.recordVideoViewGQL.mutate({ variables: { videoId } }),
      (data) => ({
        success: data.recordVideoView?.success ?? false,
        video: data.recordVideoView?.video
      } as VideoRecordViewDetail)
    )
  }

  setVideoLovedMutation(videoId: string, loved: boolean): Observable<ResultState<VideoLovedDetail>> {
    return this.toResultStateObservable(
      this.setVideoLovedGQL.mutate({ variables: { videoId, loved } }),
      (data) => (data.setVideoLoved ?? null) as VideoLovedDetail | null,
      false
    )
  }

  deleteVideoMutation(videoId: string): Observable<ResultState<DeleteVideoDetail>> {
    return this.toResultStateObservable(
      this.deleteVideoGQL.mutate({ variables: { videoId } }),
      (data) => ({
        success: data.deleteVideo?.success ?? false,
        video: data.deleteVideo?.video
      } as DeleteVideoDetail)
    )
  }

  createDirectoryMutation(parentPath: string | undefined, name: string): Observable<ResultState<CreateDirectoryDetail>> {
    return this.toResultStateObservable(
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

  updateVideoMetadataMutation(videoID: string,tags?: string[],
                              title?: string,description?: string,author?: string,
                              series?: SeriesFieldInput): Observable<ResultState<VideoMutationDetail>>{
    return this.toResultStateObservable(this.updateVideoMetadataGQL.mutate({
          variables: {
            input: {
              videoId: videoID,
              name: title,
              introduction: description,
              tags: tags ?? [],
              author: author,
              series: series,
            }
          }
        }
      ),
      (data) => ({
        success: data.updateVideoMetadata?.success ?? false,
        video: data.updateVideoMetadata?.video ?? null
      } as VideoMutationDetail)
    )
  }

  // ----------------------------Subscription----------------------------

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
    return this.toResultStateObservable(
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
    return this.toResultStateObservable(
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

  // ----------------------------Migration----------------------------

  migrationPreflightMutation(input: MigrationPreflightInput) {
    return this.toResultStateObservable(
      this.migrationPreflightGQL.mutate({ variables: { input } }),
      (data) => (data.migrationPreflight ?? null) as MigrationPreflightDetail | null,
      false
    )
  }

  createMigrationTaskMutation(input: CreateMigrationTaskInput) {
    return this.toResultStateObservable(
      this.createMigrationTaskGQL.mutate({ variables: { input } }),
      (data) => (data.createMigrationTask ?? null) as CreateMigrationTaskDetail | null,
      false
    )
  }

  cancelMigrationTaskMutation(input: MigrationTaskActionInput) {
    return this.toResultStateObservable(
      this.cancelMigrationTaskGQL.mutate({ variables: { input } }),
      (data) => (data.cancelMigrationTask ?? null) as CancelMigrationTaskDetail | null,
      false
    )
  }

  getMigrationTasksQuery(input: MigrationTaskQueryInput) {
    return this.toResultStateObservable(
      this.getMigrationTasksGQL.fetch({ variables: { input } }),
      (data) => (data.getMigrationTasks ?? null) as MigrationTaskListDetail | null,
      false
    )
  }

  migrationProgressSubscription(input: MigrationTaskActionInput) {
    return this.toResultStateObservable(
      this.migrationProgressGQL.subscribe({ variables: { input } }),
      (data) => (data.migrationProgressSubscription ?? null) as MigrationProgressDetail | null
    )
  }

  retryMigrationTaskMutation(input: MigrationTaskActionInput) {
    return this.toResultStateObservable(
      this.retryMigrationTaskGQL.mutate({ variables: { input } }),
      (data) => (data.retryMigrationTask ?? null) as RetryMigrationTaskDetail | null,
      false
    )
  }

  // -------------------------Batch migration-------------------------

  migrationBatchPreflightMutation(input: MigrationBatchPreflightInput) {
    return this.toResultStateObservable(
      this.migrationBatchPreflightGQL.mutate({ variables: { input } }),
      (data) => (data.migrationBatchPreflight ?? null) as MigrationBatchPreflightDetail | null,
      false
    )
  }

  createMigrationBatchMutation(input: CreateMigrationBatchInput) {
    return this.toResultStateObservable(
      this.createMigrationBatchGQL.mutate({ variables: { input } }),
      (data) => (data.createMigrationBatch ?? null) as CreateMigrationBatchDetail | null,
      false
    )
  }

  cancelMigrationBatchMutation(input: MigrationBatchActionInput) {
    return this.toResultStateObservable(
      this.cancelMigrationBatchGQL.mutate({ variables: { input } }),
      (data) => (data.cancelMigrationBatch ?? null) as MigrationBatchSummaryDetail | null,
      false
    )
  }

  retryMigrationBatchMutation(input: MigrationBatchActionInput) {
    return this.toResultStateObservable(
      this.retryMigrationBatchGQL.mutate({ variables: { input } }),
      (data) => (data.retryMigrationBatch ?? null) as MigrationBatchSummaryDetail | null,
      false
    )
  }

  migrationBatchProgressSubscription(input: MigrationBatchActionInput) {
    return this.toResultStateObservable(
      this.migrationBatchProgressGQL.subscribe({ variables: { input } }),
      (data) => (data.migrationBatchProgress ?? null) as MigrationBatchProgressDetail | null
    )
  }
}
