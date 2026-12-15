import { inject, Injectable } from '@angular/core';
import { debounceTime, distinctUntilChanged, map, Observable, of, switchMap } from 'rxjs';
import {
  GetSuggestionsGQL,
  GetTopTagsGQL,
  GetVideoByIdGQL,
  SearchVideosGQL,
  RelatedTagsGQL,
  SearchAuthorsGQL,
  AuthorVideosGQL,
  AuthorSortOption,
  RandomVideosGQL,
  QueryGetSuggestionsArgs,
  SearchField,
  UpdateVideoMetadataGQL,
  VideoSearchInput,
  SearchFrom,
  VideoSortOption,
  DeleteVideoGQL,
  SearchSeriesByPrefixGQL,
  GetSeriesVideosGQL,
  SeriesFieldInput,
} from '@core/graphql/generated/graphql';
import { ResultState, initialResultState, withoutUndefined } from '@core/graphql/result-state';
import { GraphqlResultService } from '@core/graphql/graphql-result.service';
import {
  AuthorSearchDetail,
  DeleteVideoDetail,
  GetTopTagsDetail,
  RelatedTagsDetail,
  SearchVideosDetail,
  SearchedVideo,
  SeriesVideosDetail,
  VideoDetail,
  VideoMutationDetail,
  TagSuggestions,
  VideoFilters,
} from './catalog-api.model';
import { filterValidInput } from '../suggestion-input-filter/suggestion-input-filter';
import { toVideoPage } from '../video-page';

@Injectable({ providedIn: 'root' })
export class CatalogApiService {
  private results = inject(GraphqlResultService);
  private getSuggestionsGQL = inject(GetSuggestionsGQL);
  private getTopTagsGQL = inject(GetTopTagsGQL);
  private searchVideosGQL = inject(SearchVideosGQL);
  private searchAuthorsGQL = inject(SearchAuthorsGQL);
  private authorVideosGQL = inject(AuthorVideosGQL);
  private relatedTagsGQL = inject(RelatedTagsGQL);
  private randomVideosGQL = inject(RandomVideosGQL);
  private getVideoByIdGQL = inject(GetVideoByIdGQL);
  private searchSeriesByPrefixGQL = inject(SearchSeriesByPrefixGQL);
  private getSeriesVideosGQL = inject(GetSeriesVideosGQL);
  private updateVideoMetadataGQL = inject(UpdateVideoMetadataGQL);
  private deleteVideoGQL = inject(DeleteVideoGQL);

  getSuggestionsQuery(formValueChanges: Observable<string | null>, field: SearchField): Observable<ResultState<string[]>> {
    return this.typingPaused(formValueChanges, field).pipe(
      switchMap(keyword => keyword ? this.suggestionsOf(keyword, field) : of(initialResultState<string[]>([])))
    )
  }

  /**
   * The existing tags to suggest: those matching the typed text or, while there is none, the
   * ones most common among the videos given, with how many of them carry each.
   */
  tagSuggestionsQuery(typed: Observable<string | null>, videoFilters: Observable<VideoFilters>): Observable<TagSuggestions> {
    return this.typingPaused(typed, SearchField.Tag).pipe(
      switchMap(keyword => keyword
        ? this.suggestionsOf(keyword, SearchField.Tag).pipe(
            map(result => ({ ...result, keyword, data: result.data?.map(name => ({ name })) ?? null })),
          )
        : videoFilters.pipe(
            switchMap(filters => this.relatedTagsQuery(filters)),
            map(result => ({ ...result, keyword: '' })),
          )
      )
    )
  }

  private typingPaused(typed: Observable<string | null>, field: SearchField) {
    return typed.pipe(
      filterValidInput(field),
      debounceTime(500),
      distinctUntilChanged(),
    )
  }

  private suggestionsOf(keyword: string, field: SearchField): Observable<ResultState<string[]>> {
    return this.results.toResultState(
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
      (data) => withoutUndefined(data?.getSuggestions ?? []),
      false
    )
  }

  getTopTagsQuery(limit? : number): Observable<ResultState<GetTopTagsDetail>> {
    return this.results.toResultState(
      this.getTopTagsGQL.fetch(),
      (data) => {
        const tags = withoutUndefined(
          withoutUndefined(data?.getTopTags ?? [])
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
    return this.results.toResultState(
      this.searchVideosGQL.watch({ variables: { input: input }}).valueChanges,
      (data) => toVideoPage(data.SearchVideos)
    )
  }

  searchAuthorsQuery(keyword: string, sortBy: AuthorSortOption, page: number): Observable<ResultState<AuthorSearchDetail>> {
    return this.results.toResultState(
      this.searchAuthorsGQL.watch({ variables: { input: { keyword, sortBy, currentPageNumber: page } } }).valueChanges,
      (data) => ({
        pagination: data.searchAuthors?.pagination ?? { size: 0, currentPageNumber: 0, totalCount: 0 },
        authors: withoutUndefined(data.searchAuthors?.authors ?? []),
      } as AuthorSearchDetail)
    )
  }

  /** One page of the videos of exactly this author, in a search result's shape. */
  authorVideosQuery(name: string, sortBy: VideoSortOption, page: number): Observable<ResultState<SearchVideosDetail>> {
    return this.results.toResultState(
      this.authorVideosGQL.watch({ variables: { input: { name, sortBy, currentPageNumber: page } } }).valueChanges,
      (data) => toVideoPage(data.authorVideos)
    )
  }

  /**
   * The tags found most often on the videos a search matches, each with how many of them
   * carry it. Fails without a toast: they are an aid to searching, not what was searched for.
   */
  private relatedTagsQuery({ tags, author, title }: VideoFilters): Observable<ResultState<RelatedTagsDetail>> {
    return this.results.toResultState(
      this.relatedTagsGQL.fetch({
        variables: {
          input: { tags, author: { keyWord: author || undefined }, titleKeyword: { keyWord: title || undefined } }
        }
      }),
      (data) => withoutUndefined(data.relatedTags ?? []) as RelatedTagsDetail,
      false,
      false
    )
  }

  /**
   * One random batch for the Random Picks rail.
   *
   * A no-cache fetch rather than a watch query: every draw is meant to be a new one, so a
   * batch is never worth keeping, and a cached one would first show the batch it replaces.
   */
  randomVideosQuery(tags: string[]): Observable<ResultState<SearchedVideo[]>> {
    return this.results.toResultState(
      this.randomVideosGQL.fetch({ variables: { input: { tags } }, fetchPolicy: 'no-cache' }),
      (data) => withoutUndefined(data.randomVideos ?? []) as SearchedVideo[],
      false
    )
  }

  getVideoByIdQuery(videoId: string): Observable<ResultState<VideoDetail | null>> {
    return this.results.toResultState(
      this.getVideoByIdGQL.watch({ variables: { videoId } }).valueChanges,
      (data) => (data.getVideoById ?? null) as VideoDetail | null
    )
  }

  searchSeriesByPrefixQuery(prefix: string, limit: number): Observable<ResultState<string[]>> {
    return this.results.toResultState(
      this.searchSeriesByPrefixGQL.fetch({ variables: { prefix: prefix ?? '', limit } }),
      (data) => withoutUndefined(data?.searchSeriesByPrefix ?? []),
      false
    )
  }

  getSeriesVideosQuery(name: string): Observable<ResultState<SeriesVideosDetail>> {
    return this.results.toResultState(
      this.getSeriesVideosGQL.watch({ variables: { name } }).valueChanges,
      (data) => withoutUndefined(data?.getSeriesVideos ?? []) as SeriesVideosDetail
    )
  }

  updateVideoMetadataMutation(videoID: string,tags?: string[],
                              title?: string,description?: string,author?: string,
                              series?: SeriesFieldInput): Observable<ResultState<VideoMutationDetail>>{
    return this.results.toResultState(this.updateVideoMetadataGQL.mutate({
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

  deleteVideoMutation(videoId: string): Observable<ResultState<DeleteVideoDetail>> {
    return this.results.toResultState(
      this.deleteVideoGQL.mutate({ variables: { videoId } }),
      (data) => ({
        success: data.deleteVideo?.success ?? false,
        video: data.deleteVideo?.video
      } as DeleteVideoDetail)
    )
  }
}
