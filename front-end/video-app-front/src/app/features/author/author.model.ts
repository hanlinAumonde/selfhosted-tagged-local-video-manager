import { VideoSortOption } from "@core/graphql/generated/graphql";

export const SORT_OPTIONS = [
  { value: VideoSortOption.LastUpdate, label: 'Last Updated', icon: 'update' },
  { value: VideoSortOption.MostLoved, label: 'Most Loved', icon: 'favorite' },
  { value: VideoSortOption.MostViewed, label: 'Most Viewed', icon: 'visibility' },
];