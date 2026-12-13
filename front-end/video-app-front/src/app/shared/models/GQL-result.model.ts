import {
    SearchAuthorsQuery,
    BatchUpdateSubscriptionSubscription,
    BrowseDirectoryQuery,
    CancelMigrationMutation,
    CancelMigrationTaskMutation,
    RetryMigrationTaskMutation,
    CreateMigrationMutation,
    CreateDirectoryMutation,
    DeleteVideoMutation,
    GetDirectoryMetadataQuery,
    GetMigrationTasksQuery,
    GetSeriesVideosQuery,
    GetTopTagsQuery,
    GetVideoByIdQuery,
    MigrationPreflightMutation,
    MigrationProgressSubscription,
    RecordVideoViewMutation,
    RelatedTagsQuery,
    SetVideoLovedMutation,
    SearchVideosQuery,
    UpdateVideoMetadataMutation
} from "../../core/graphql/generated/graphql";

export interface ResultState<T> {
    loading: boolean;
    error: string | null
    data: T | null;
}

export type VideoDetail = GetVideoByIdQuery['getVideoById'];

export type GetTopTagsDetail = GetTopTagsQuery['getTopTags'];

export type AuthorSearchDetail = SearchAuthorsQuery['searchAuthors'];

export type RelatedTagsDetail = RelatedTagsQuery['relatedTags'];

export type SearchVideosDetail = SearchVideosQuery['SearchVideos'];
export type SearchedVideo = SearchVideosQuery['SearchVideos']['videos'][0];

export type VideoMutationDetail = UpdateVideoMetadataMutation['updateVideoMetadata'];

export type VideoRecordViewDetail = RecordVideoViewMutation['recordVideoView'];

export type VideoLovedDetail = SetVideoLovedMutation['setVideoLoved'];

export type BrowseDirectoryDetail = BrowseDirectoryQuery['browseDirectory'];
export type FileBrowseNode = BrowseDirectoryQuery['browseDirectory'][0];
export type BrowsedVideo = BrowseDirectoryQuery['browseDirectory'][0]['node'];

export type DeleteVideoDetail = DeleteVideoMutation['deleteVideo'];

export type CreateDirectoryDetail = CreateDirectoryMutation['createDirectory'];

export type BatchUpdateVideosDetail = BatchUpdateSubscriptionSubscription['batchUpdateSubscription'];

export type DirectoryMetadataDetail = GetDirectoryMetadataQuery['getDirectoryMetadata'];

export type SeriesVideosDetail = GetSeriesVideosQuery['getSeriesVideos'];
export type SeriesVideoItem = GetSeriesVideosQuery['getSeriesVideos'][0];

export type MigrationPreflightDetail = MigrationPreflightMutation['migrationPreflight'];
export type MigrationPreflightItem = MigrationPreflightDetail['items'][0];
export type CreateMigrationDetail = CreateMigrationMutation['createMigration'];
export type MigrationSummaryDetail = CancelMigrationMutation['cancelMigration'];
export type CancelMigrationTaskDetail = CancelMigrationTaskMutation['cancelMigrationTask'];
export type RetryMigrationTaskDetail = RetryMigrationTaskMutation['retryMigrationTask'];
export type MigrationTaskListDetail = GetMigrationTasksQuery['getMigrationTasks'];
export type MigrationTaskItem = MigrationTaskListDetail['tasks'][0];
export type MigrationProgressEvent = MigrationProgressSubscription['migrationProgress'];
/** One task's live frame, as relayed by its migration's progress stream. */
export type MigrationProgressDetail = NonNullable<MigrationProgressEvent['task']>;
