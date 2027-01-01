import { VideoFilters } from "@core/api/catalog/catalog-api.model";
import { APP_PATHS } from "@core/constants/app-paths";
import { AuthorSortOption, VideoSortOption } from "@core/graphql/generated/graphql";

export type TextFilters = Omit<VideoFilters, 'tags'>;

export interface VideoSearchCriteria extends VideoFilters {
  sortBy: VideoSortOption;
}

export const VIDEO_SEARCH_SORT_OPTIONS = [
  { value: VideoSortOption.LastUpdate, label: 'Last Updated' },
  { value: VideoSortOption.MostLoved, label: 'Most Loved' },
  { value: VideoSortOption.MostViewed, label: 'Most Viewed' },
  { value: VideoSortOption.Longest, label: 'Longest' },
];


export const URL_PARAMS = ['tag', 'author', 'title', 'sort', 'page'];

export type SearchMode = 'videos' | 'authors';

export const MODES: { value: SearchMode; label: string }[] = [
  { value: 'videos', label: 'Videos' },
  { value: 'authors', label: 'Authors' },
];

export const PAGES: Record<SearchMode, string> = {
  videos: APP_PATHS.videoSearch,
  authors: APP_PATHS.authorSearch,
};

export const AUTHOR_SEARCH_SORT_OPTIONS = [
  { value: AuthorSortOption.LastUpdate, label: 'Last Updated' },
  { value: AuthorSortOption.Name, label: 'Name' },
];
