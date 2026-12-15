import {
  BrowseDirectoryQuery,
  CreateDirectoryMutation,
  BatchUpdateSubscriptionSubscription,
  GetDirectoryMetadataQuery,
} from '@core/graphql/generated/graphql';

export type BrowseDirectoryDetail = BrowseDirectoryQuery['browseDirectory'];
export type FileBrowseNode = BrowseDirectoryQuery['browseDirectory'][0];
export type BrowsedVideo = BrowseDirectoryQuery['browseDirectory'][0]['node'];
export type CreateDirectoryDetail = CreateDirectoryMutation['createDirectory'];
export type BatchUpdateVideosDetail = BatchUpdateSubscriptionSubscription['batchUpdateSubscription'];
export type DirectoryMetadataDetail = GetDirectoryMetadataQuery['getDirectoryMetadata'];
