import {
  GetVideoByIdQuery,
  GetTopTagsQuery,
  SearchAuthorsQuery,
  RelatedTagsQuery,
  SearchVideosQuery,
  UpdateVideoMetadataMutation,
  DeleteVideoMutation,
  GetSeriesVideosQuery,
} from '@core/graphql/generated/graphql';
import { ResultState } from '@core/graphql/result-state';

export type VideoDetail = GetVideoByIdQuery['getVideoById'];
export type GetTopTagsDetail = GetTopTagsQuery['getTopTags'];
export type AuthorSearchDetail = SearchAuthorsQuery['searchAuthors'];
export type RelatedTagsDetail = RelatedTagsQuery['relatedTags'];
export type SearchVideosDetail = SearchVideosQuery['SearchVideos'];
export type SearchedVideo = SearchVideosQuery['SearchVideos']['videos'][0];
export type VideoMutationDetail = UpdateVideoMetadataMutation['updateVideoMetadata'];
export type DeleteVideoDetail = DeleteVideoMutation['deleteVideo'];
export type SeriesVideosDetail = GetSeriesVideosQuery['getSeriesVideos'];
export type SeriesVideoItem = GetSeriesVideosQuery['getSeriesVideos'][0];

/** What a video search matches on; an empty value leaves that part out. */
export interface VideoFilters {
  tags: string[];
  author: string;
  title: string;
}

/** A tag on offer; the count, where known, is how many videos adding it would leave. */
export interface TagSuggestion {
  name: string;
  count?: number;
}

/**
 * Tag suggestions with the text they answer: they trail the typing, so the ones on show may
 * still be those of an earlier text.
 */
export interface TagSuggestions extends ResultState<TagSuggestion[]> {
  keyword: string;
}
