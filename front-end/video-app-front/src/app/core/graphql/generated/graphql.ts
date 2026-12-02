import { DocumentNode } from 'graphql';
import { Injectable } from '@angular/core';
import * as Apollo from 'apollo-angular';
export type Maybe<T> = T | null;
export type InputMaybe<T> = Maybe<T>;
export type Exact<T extends { [key: string]: unknown }> = { [K in keyof T]: T[K] };
export type MakeOptional<T, K extends keyof T> = Omit<T, K> & { [SubKey in K]?: Maybe<T[SubKey]> };
export type MakeMaybe<T, K extends keyof T> = Omit<T, K> & { [SubKey in K]: Maybe<T[SubKey]> };
export type MakeEmpty<T extends { [key: string]: unknown }, K extends keyof T> = { [_ in K]?: never };
export type Incremental<T> = T | { [P in keyof T]?: P extends ' $fragmentName' | '__typename' ? T[P] : never };
/** All built-in and custom scalars, mapped to their actual values */
export type Scalars = {
  ID: { input: string; output: string; }
  String: { input: string; output: string; }
  Boolean: { input: boolean; output: boolean; }
  Int: { input: number; output: number; }
  Float: { input: number; output: number; }
  /** A large integer that may exceed GraphQL's 32-bit Int limit. Serialized as a string. */
  BigInt: { input: string; output: string; }
};

export type AuthUser = {
  __typename?: 'AuthUser';
  id: Scalars['ID']['output'];
  role: Role;
  username: Scalars['String']['output'];
};

export type BatchOperationStatus = {
  __typename?: 'BatchOperationStatus';
  result?: Maybe<VideosBatchOperationResult>;
  status?: Maybe<Scalars['String']['output']>;
};

export enum BatchResultType {
  AlreadyUpToDate = 'AlreadyUpToDate',
  Failure = 'Failure',
  PartialSuccess = 'PartialSuccess',
  Success = 'Success'
}

export type CreateDirectoryInput = {
  name: Scalars['String']['input'];
  parentPath: RelativePathInput;
};

export type CreateMigrationBatchInput = {
  conflictStrategy?: InputMaybe<Scalars['String']['input']>;
  sourceVideoIds: Array<Scalars['String']['input']>;
  targetDirRelativePath: RelativePathInput;
};

export type CreateMigrationBatchResult = {
  __typename?: 'CreateMigrationBatchResult';
  batchId?: Maybe<Scalars['ID']['output']>;
  skipped: Array<SkippedMigrationSource>;
  tasks: Array<MigrationTask>;
};

export type CreateMigrationTaskInput = {
  conflictStrategy?: InputMaybe<Scalars['String']['input']>;
  sourceVideoId: Scalars['String']['input'];
  targetDirRelativePath: RelativePathInput;
};

export enum DirectoryDeletionStrategy {
  DeleteFolder = 'DeleteFolder',
  KeepFolder = 'KeepFolder'
}

export type DirectoryMetadataResult = {
  __typename?: 'DirectoryMetadataResult';
  lastModifiedTime: Scalars['Float']['output'];
  totalSize: Scalars['Float']['output'];
};

export type DirectoryMutationResult = {
  __typename?: 'DirectoryMutationResult';
  name: Scalars['String']['output'];
  path: Scalars['String']['output'];
  success: Scalars['Boolean']['output'];
};

export type FileBrowseNode = {
  __typename?: 'FileBrowseNode';
  node: Video;
};

export type LibraryPageInput = {
  page?: Scalars['Int']['input'];
};

export type MigrationBatchActionInput = {
  batchId: Scalars['String']['input'];
};

export type MigrationBatchPreflightInput = {
  sourceVideoIds: Array<Scalars['String']['input']>;
  targetDirRelativePath: RelativePathInput;
};

export type MigrationBatchPreflightItem = {
  __typename?: 'MigrationBatchPreflightItem';
  result: MigrationPreflightResult;
  sourceVideoId: Scalars['ID']['output'];
};

export type MigrationBatchPreflightResult = {
  __typename?: 'MigrationBatchPreflightResult';
  items: Array<MigrationBatchPreflightItem>;
  spaceAvailable?: Maybe<Scalars['BigInt']['output']>;
  spaceSufficient?: Maybe<Scalars['Boolean']['output']>;
  totalSize: Scalars['BigInt']['output'];
  valid: Scalars['Boolean']['output'];
};

export type MigrationBatchProgress = {
  __typename?: 'MigrationBatchProgress';
  summary?: Maybe<MigrationBatchSummary>;
  task?: Maybe<MigrationProgressStatus>;
};

export type MigrationBatchSummary = {
  __typename?: 'MigrationBatchSummary';
  active: Scalars['Int']['output'];
  batchId: Scalars['ID']['output'];
  cancelled: Scalars['Int']['output'];
  completed: Scalars['Int']['output'];
  failed: Scalars['Int']['output'];
  total: Scalars['Int']['output'];
};

export type MigrationPreflightInput = {
  sourceVideoId: Scalars['String']['input'];
  targetDirRelativePath: RelativePathInput;
};

export type MigrationPreflightResult = {
  __typename?: 'MigrationPreflightResult';
  alreadyMigrating: Scalars['Boolean']['output'];
  conflictExists: Scalars['Boolean']['output'];
  errorMessage?: Maybe<Scalars['String']['output']>;
  sameLocation: Scalars['Boolean']['output'];
  sourceFileSize: Scalars['BigInt']['output'];
  spaceAvailable?: Maybe<Scalars['BigInt']['output']>;
  spaceSufficient?: Maybe<Scalars['Boolean']['output']>;
  valid: Scalars['Boolean']['output'];
};

export type MigrationProgressStatus = {
  __typename?: 'MigrationProgressStatus';
  bytesTransferred: Scalars['BigInt']['output'];
  message?: Maybe<Scalars['String']['output']>;
  progressPercentage: Scalars['Float']['output'];
  status: MigrationStatusEnum;
  taskId: Scalars['String']['output'];
  totalBytes: Scalars['BigInt']['output'];
};

export enum MigrationStatusEnum {
  Cancelled = 'CANCELLED',
  CleaningUp = 'CLEANING_UP',
  Committed = 'COMMITTED',
  Committing = 'COMMITTING',
  Completed = 'COMPLETED',
  Failed = 'FAILED',
  Pending = 'PENDING',
  Processing = 'PROCESSING',
  ProcessDone = 'PROCESS_DONE'
}

export type MigrationTask = {
  __typename?: 'MigrationTask';
  batchId?: Maybe<Scalars['ID']['output']>;
  bytesTransferred: Scalars['BigInt']['output'];
  completedAt?: Maybe<Scalars['Float']['output']>;
  conflictStrategy?: Maybe<Scalars['String']['output']>;
  createdAt: Scalars['Float']['output'];
  errorMessage?: Maybe<Scalars['String']['output']>;
  failedStep?: Maybe<Scalars['String']['output']>;
  fileName: Scalars['String']['output'];
  fileSize: Scalars['BigInt']['output'];
  id: Scalars['ID']['output'];
  renamedTargetPath?: Maybe<Scalars['String']['output']>;
  sourceCategory: Scalars['String']['output'];
  sourcePath: Scalars['String']['output'];
  status: MigrationStatusEnum;
  targetCategory: Scalars['String']['output'];
  targetPath: Scalars['String']['output'];
  updatedAt: Scalars['Float']['output'];
};

export type MigrationTaskActionInput = {
  taskId: Scalars['String']['input'];
};

export type MigrationTaskListResult = {
  __typename?: 'MigrationTaskListResult';
  page: Scalars['Int']['output'];
  pageSize: Scalars['Int']['output'];
  tasks: Array<MigrationTask>;
  totalCount: Scalars['Int']['output'];
};

export type MigrationTaskMutationResult = {
  __typename?: 'MigrationTaskMutationResult';
  errorMessage?: Maybe<Scalars['String']['output']>;
  success: Scalars['Boolean']['output'];
  task?: Maybe<MigrationTask>;
};

export type MigrationTaskQueryInput = {
  batchId?: InputMaybe<Scalars['String']['input']>;
  page?: Scalars['Int']['input'];
  pageSize?: Scalars['Int']['input'];
  statusFilter?: InputMaybe<Array<Scalars['String']['input']>>;
};

export type Mutation = {
  __typename?: 'Mutation';
  cancelMigrationBatch: MigrationBatchSummary;
  cancelMigrationTask: MigrationTaskMutationResult;
  changePassword: Scalars['Boolean']['output'];
  changeUsername: AuthUser;
  createDirectory: DirectoryMutationResult;
  createMigrationBatch: CreateMigrationBatchResult;
  createMigrationTask: MigrationTaskMutationResult;
  deleteVideo: VideoMutationResult;
  login: AuthUser;
  logout: Scalars['Boolean']['output'];
  migrationBatchPreflight: MigrationBatchPreflightResult;
  migrationPreflight: MigrationPreflightResult;
  recordVideoView: VideoMutationResult;
  retryMigrationBatch: MigrationBatchSummary;
  setVideoLoved: VideoLovedResult;
  updateVideoMetadata: VideoMutationResult;
};


export type MutationCancelMigrationBatchArgs = {
  input: MigrationBatchActionInput;
};


export type MutationCancelMigrationTaskArgs = {
  input: MigrationTaskActionInput;
};


export type MutationChangePasswordArgs = {
  currentPassword: Scalars['String']['input'];
  newPassword: Scalars['String']['input'];
};


export type MutationChangeUsernameArgs = {
  username: Scalars['String']['input'];
};


export type MutationCreateDirectoryArgs = {
  input: CreateDirectoryInput;
};


export type MutationCreateMigrationBatchArgs = {
  input: CreateMigrationBatchInput;
};


export type MutationCreateMigrationTaskArgs = {
  input: CreateMigrationTaskInput;
};


export type MutationDeleteVideoArgs = {
  videoId: Scalars['ID']['input'];
};


export type MutationLoginArgs = {
  password: Scalars['String']['input'];
  rememberMe: Scalars['Boolean']['input'];
  username: Scalars['String']['input'];
};


export type MutationMigrationBatchPreflightArgs = {
  input: MigrationBatchPreflightInput;
};


export type MutationMigrationPreflightArgs = {
  input: MigrationPreflightInput;
};


export type MutationRecordVideoViewArgs = {
  videoId: Scalars['ID']['input'];
};


export type MutationRetryMigrationBatchArgs = {
  input: MigrationBatchActionInput;
};


export type MutationSetVideoLovedArgs = {
  loved: Scalars['Boolean']['input'];
  videoId: Scalars['ID']['input'];
};


export type MutationUpdateVideoMetadataArgs = {
  input: UpdateVideoMetadataInput;
};

export type Pagination = {
  __typename?: 'Pagination';
  currentPageNumber: Scalars['Int']['output'];
  size: Scalars['Int']['output'];
  totalCount: Scalars['Int']['output'];
};

export type Query = {
  __typename?: 'Query';
  SearchVideos: VideoSearchResult;
  browseDirectory: Array<FileBrowseNode>;
  getDirectoryMetadata: DirectoryMetadataResult;
  getMigrationTasks: MigrationTaskListResult;
  getSeriesVideos: Array<Video>;
  getSuggestions: Array<Scalars['String']['output']>;
  getTopTags: Array<VideoTag>;
  getVideoById: Video;
  me?: Maybe<AuthUser>;
  myLovedVideos: VideoSearchResult;
  myViewHistory: VideoSearchResult;
  randomVideos: Array<Video>;
  searchInDirectory: Array<FileBrowseNode>;
  searchSeriesByPrefix: Array<Scalars['String']['output']>;
};


export type QuerySearchVideosArgs = {
  input: VideoSearchInput;
};


export type QueryBrowseDirectoryArgs = {
  input: RelativePathInput;
};


export type QueryGetDirectoryMetadataArgs = {
  input: RelativePathInput;
};


export type QueryGetMigrationTasksArgs = {
  input: MigrationTaskQueryInput;
};


export type QueryGetSeriesVideosArgs = {
  name: Scalars['String']['input'];
};


export type QueryGetSuggestionsArgs = {
  input: SuggestionInput;
};


export type QueryGetVideoByIdArgs = {
  videoId: Scalars['ID']['input'];
};


export type QueryMyLovedVideosArgs = {
  input: LibraryPageInput;
};


export type QueryMyViewHistoryArgs = {
  input: LibraryPageInput;
};


export type QueryRandomVideosArgs = {
  input: RandomVideosInput;
};


export type QuerySearchInDirectoryArgs = {
  input: SearchInDirectoryInput;
};


export type QuerySearchSeriesByPrefixArgs = {
  limit: Scalars['Int']['input'];
  prefix: Scalars['String']['input'];
};

export type RandomVideosInput = {
  tags?: Array<Scalars['String']['input']>;
};

export type RelativePathInput = {
  parsedPath?: InputMaybe<Array<Scalars['String']['input']>>;
  recursiveCalculation?: Scalars['Boolean']['input'];
  relativePath?: InputMaybe<Scalars['String']['input']>;
  skipCache?: Scalars['Boolean']['input'];
};

export enum Role {
  Admin = 'ADMIN',
  User = 'USER'
}

export enum SearchField {
  Author = 'Author',
  Name = 'Name',
  Tag = 'Tag'
}

export enum SearchFrom {
  FrontalPage = 'FrontalPage',
  SearchPage = 'SearchPage'
}

export type SearchInDirectoryInput = {
  author: SerachKeyword;
  name: SerachKeyword;
  path: RelativePathInput;
  tags?: Array<Scalars['String']['input']>;
};

export type SerachKeyword = {
  keyWord?: InputMaybe<Scalars['String']['input']>;
};

export type SeriesFieldInput = {
  clear?: Scalars['Boolean']['input'];
  name?: InputMaybe<Scalars['String']['input']>;
  orders?: Array<SeriesOrderEntryInput>;
};

export type SeriesOperationInput = {
  clear?: Scalars['Boolean']['input'];
  name?: InputMaybe<Scalars['String']['input']>;
  orders?: Array<SeriesOrderEntryInput>;
};

export type SeriesOrderEntryInput = {
  order: Scalars['Int']['input'];
  videoId: Scalars['String']['input'];
};

export type SkippedMigrationSource = {
  __typename?: 'SkippedMigrationSource';
  reason: Scalars['String']['output'];
  sourceVideoId: Scalars['ID']['output'];
};

export type Subscription = {
  __typename?: 'Subscription';
  batchDeleteSubscription: BatchOperationStatus;
  batchUpdateSubscription: BatchOperationStatus;
  migrationBatchProgress: MigrationBatchProgress;
  migrationProgressSubscription: MigrationProgressStatus;
  migrationRetrySubscription: MigrationProgressStatus;
};


export type SubscriptionBatchDeleteSubscriptionArgs = {
  input: VideosBatchOperationInput;
};


export type SubscriptionBatchUpdateSubscriptionArgs = {
  input: VideosBatchOperationInput;
};


export type SubscriptionMigrationBatchProgressArgs = {
  input: MigrationBatchActionInput;
};


export type SubscriptionMigrationProgressSubscriptionArgs = {
  input: MigrationTaskActionInput;
};


export type SubscriptionMigrationRetrySubscriptionArgs = {
  input: MigrationTaskActionInput;
};

export type SuggestionInput = {
  keyword: SerachKeyword;
  suggestionType: SearchField;
};

export type TagsOperationMappingInput = {
  addTags?: Array<Scalars['String']['input']>;
  removeTags?: Array<Scalars['String']['input']>;
};

export type UpdateVideoMetadataInput = {
  author?: InputMaybe<Scalars['String']['input']>;
  introduction?: InputMaybe<Scalars['String']['input']>;
  name?: InputMaybe<Scalars['String']['input']>;
  series?: InputMaybe<SeriesFieldInput>;
  tags: Array<Scalars['String']['input']>;
  videoId: Scalars['String']['input'];
};

export type Video = {
  __typename?: 'Video';
  author: Scalars['String']['output'];
  duration: Scalars['Float']['output'];
  id: Scalars['ID']['output'];
  introduction: Scalars['String']['output'];
  isDir: Scalars['Boolean']['output'];
  isLocked: Scalars['Boolean']['output'];
  lastModifyTime: Scalars['Float']['output'];
  loved: Scalars['Boolean']['output'];
  lovedCount: Scalars['Int']['output'];
  name: Scalars['String']['output'];
  relativePath?: Maybe<Scalars['String']['output']>;
  seriesName?: Maybe<Scalars['String']['output']>;
  seriesOrder?: Maybe<Scalars['Int']['output']>;
  size: Scalars['Float']['output'];
  tags: Array<VideoTag>;
  thumbnail?: Maybe<Scalars['String']['output']>;
  viewCount: Scalars['Int']['output'];
};

export type VideoLovedResult = {
  __typename?: 'VideoLovedResult';
  id: Scalars['ID']['output'];
  loved: Scalars['Boolean']['output'];
  lovedCount: Scalars['Int']['output'];
};

export type VideoMutationResult = {
  __typename?: 'VideoMutationResult';
  success: Scalars['Boolean']['output'];
  video?: Maybe<Video>;
};

export type VideoSearchInput = {
  author: SerachKeyword;
  currentPageNumber?: InputMaybe<Scalars['Int']['input']>;
  fromPage: SearchFrom;
  sortBy: VideoSortOption;
  tags: Array<Scalars['String']['input']>;
  titleKeyword: SerachKeyword;
};

export type VideoSearchResult = {
  __typename?: 'VideoSearchResult';
  pagination: Pagination;
  videos: Array<Video>;
};

export enum VideoSortOption {
  LastUpdate = 'LastUpdate',
  Longest = 'Longest',
  MostViewed = 'MostViewed'
}

export type VideoTag = {
  __typename?: 'VideoTag';
  count: Scalars['Int']['output'];
  name: Scalars['String']['output'];
};

export type VideosBatchOperationInput = {
  author?: InputMaybe<Scalars['String']['input']>;
  directoryDeletion?: InputMaybe<DirectoryDeletionStrategy>;
  relativePath: RelativePathInput;
  seriesOperation?: InputMaybe<SeriesOperationInput>;
  tagsOperation?: InputMaybe<TagsOperationMappingInput>;
  videoIds: Array<Scalars['String']['input']>;
};

export type VideosBatchOperationResult = {
  __typename?: 'VideosBatchOperationResult';
  message?: Maybe<Scalars['String']['output']>;
  resultType: BatchResultType;
};

export type MeQueryVariables = Exact<{ [key: string]: never; }>;


export type MeQuery = { __typename?: 'Query', me?: { __typename?: 'AuthUser', id: string, username: string, role: Role } | null };

export type LoginMutationVariables = Exact<{
  username: Scalars['String']['input'];
  password: Scalars['String']['input'];
  rememberMe: Scalars['Boolean']['input'];
}>;


export type LoginMutation = { __typename?: 'Mutation', login: { __typename?: 'AuthUser', id: string, username: string, role: Role } };

export type LogoutMutationVariables = Exact<{ [key: string]: never; }>;


export type LogoutMutation = { __typename?: 'Mutation', logout: boolean };

export type ChangeUsernameMutationVariables = Exact<{
  username: Scalars['String']['input'];
}>;


export type ChangeUsernameMutation = { __typename?: 'Mutation', changeUsername: { __typename?: 'AuthUser', id: string, username: string, role: Role } };

export type ChangePasswordMutationVariables = Exact<{
  currentPassword: Scalars['String']['input'];
  newPassword: Scalars['String']['input'];
}>;


export type ChangePasswordMutation = { __typename?: 'Mutation', changePassword: boolean };

export type MyLovedVideosQueryVariables = Exact<{
  input: LibraryPageInput;
}>;


export type MyLovedVideosQuery = { __typename?: 'Query', myLovedVideos: { __typename?: 'VideoSearchResult', pagination: { __typename?: 'Pagination', size: number, totalCount: number, currentPageNumber: number }, videos: Array<{ __typename?: 'Video', id: string, name: string, author: string, viewCount: number, lovedCount: number, lastModifyTime: number, thumbnail?: string | null, duration: number, isLocked: boolean }> } };

export type MyViewHistoryQueryVariables = Exact<{
  input: LibraryPageInput;
}>;


export type MyViewHistoryQuery = { __typename?: 'Query', myViewHistory: { __typename?: 'VideoSearchResult', pagination: { __typename?: 'Pagination', size: number, totalCount: number, currentPageNumber: number }, videos: Array<{ __typename?: 'Video', id: string, name: string, author: string, viewCount: number, lovedCount: number, lastModifyTime: number, thumbnail?: string | null, duration: number, isLocked: boolean }> } };

export type MigrationPreflightMutationVariables = Exact<{
  input: MigrationPreflightInput;
}>;


export type MigrationPreflightMutation = { __typename?: 'Mutation', migrationPreflight: { __typename?: 'MigrationPreflightResult', valid: boolean, sourceFileSize: string, conflictExists: boolean, spaceAvailable?: string | null, spaceSufficient?: boolean | null, alreadyMigrating: boolean, sameLocation: boolean, errorMessage?: string | null } };

export type CreateMigrationTaskMutationVariables = Exact<{
  input: CreateMigrationTaskInput;
}>;


export type CreateMigrationTaskMutation = { __typename?: 'Mutation', createMigrationTask: { __typename?: 'MigrationTaskMutationResult', success: boolean, errorMessage?: string | null, task?: { __typename?: 'MigrationTask', id: string, sourcePath: string, sourceCategory: string, targetPath: string, targetCategory: string, fileName: string, fileSize: string, bytesTransferred: string, status: MigrationStatusEnum, errorMessage?: string | null, failedStep?: string | null, conflictStrategy?: string | null, renamedTargetPath?: string | null, createdAt: number, updatedAt: number, completedAt?: number | null, batchId?: string | null } | null } };

export type CancelMigrationTaskMutationVariables = Exact<{
  input: MigrationTaskActionInput;
}>;


export type CancelMigrationTaskMutation = { __typename?: 'Mutation', cancelMigrationTask: { __typename?: 'MigrationTaskMutationResult', success: boolean, errorMessage?: string | null, task?: { __typename?: 'MigrationTask', id: string, sourcePath: string, targetPath: string, fileName: string, status: MigrationStatusEnum } | null } };

export type GetMigrationTasksQueryVariables = Exact<{
  input: MigrationTaskQueryInput;
}>;


export type GetMigrationTasksQuery = { __typename?: 'Query', getMigrationTasks: { __typename?: 'MigrationTaskListResult', totalCount: number, page: number, pageSize: number, tasks: Array<{ __typename?: 'MigrationTask', id: string, sourcePath: string, sourceCategory: string, targetPath: string, targetCategory: string, fileName: string, fileSize: string, bytesTransferred: string, status: MigrationStatusEnum, errorMessage?: string | null, failedStep?: string | null, conflictStrategy?: string | null, renamedTargetPath?: string | null, createdAt: number, updatedAt: number, completedAt?: number | null, batchId?: string | null }> } };

export type MigrationProgressSubscriptionVariables = Exact<{
  input: MigrationTaskActionInput;
}>;


export type MigrationProgressSubscription = { __typename?: 'Subscription', migrationProgressSubscription: { __typename?: 'MigrationProgressStatus', taskId: string, status: MigrationStatusEnum, bytesTransferred: string, totalBytes: string, progressPercentage: number, message?: string | null } };

export type MigrationRetrySubscriptionVariables = Exact<{
  input: MigrationTaskActionInput;
}>;


export type MigrationRetrySubscription = { __typename?: 'Subscription', migrationRetrySubscription: { __typename?: 'MigrationProgressStatus', taskId: string, status: MigrationStatusEnum, bytesTransferred: string, totalBytes: string, progressPercentage: number, message?: string | null } };

export type MigrationBatchPreflightMutationVariables = Exact<{
  input: MigrationBatchPreflightInput;
}>;


export type MigrationBatchPreflightMutation = { __typename?: 'Mutation', migrationBatchPreflight: { __typename?: 'MigrationBatchPreflightResult', valid: boolean, totalSize: string, spaceAvailable?: string | null, spaceSufficient?: boolean | null, items: Array<{ __typename?: 'MigrationBatchPreflightItem', sourceVideoId: string, result: { __typename?: 'MigrationPreflightResult', valid: boolean, sourceFileSize: string, conflictExists: boolean, alreadyMigrating: boolean, sameLocation: boolean, errorMessage?: string | null } }> } };

export type CreateMigrationBatchMutationVariables = Exact<{
  input: CreateMigrationBatchInput;
}>;


export type CreateMigrationBatchMutation = { __typename?: 'Mutation', createMigrationBatch: { __typename?: 'CreateMigrationBatchResult', batchId?: string | null, tasks: Array<{ __typename?: 'MigrationTask', id: string, sourcePath: string, sourceCategory: string, targetPath: string, targetCategory: string, fileName: string, fileSize: string, bytesTransferred: string, status: MigrationStatusEnum, errorMessage?: string | null, failedStep?: string | null, conflictStrategy?: string | null, renamedTargetPath?: string | null, createdAt: number, updatedAt: number, completedAt?: number | null, batchId?: string | null }>, skipped: Array<{ __typename?: 'SkippedMigrationSource', sourceVideoId: string, reason: string }> } };

export type CancelMigrationBatchMutationVariables = Exact<{
  input: MigrationBatchActionInput;
}>;


export type CancelMigrationBatchMutation = { __typename?: 'Mutation', cancelMigrationBatch: { __typename?: 'MigrationBatchSummary', batchId: string, total: number, active: number, completed: number, failed: number, cancelled: number } };

export type RetryMigrationBatchMutationVariables = Exact<{
  input: MigrationBatchActionInput;
}>;


export type RetryMigrationBatchMutation = { __typename?: 'Mutation', retryMigrationBatch: { __typename?: 'MigrationBatchSummary', batchId: string, total: number, active: number, completed: number, failed: number, cancelled: number } };

export type MigrationBatchProgressSubscriptionVariables = Exact<{
  input: MigrationBatchActionInput;
}>;


export type MigrationBatchProgressSubscription = { __typename?: 'Subscription', migrationBatchProgress: { __typename?: 'MigrationBatchProgress', summary?: { __typename?: 'MigrationBatchSummary', batchId: string, total: number, active: number, completed: number, failed: number, cancelled: number } | null, task?: { __typename?: 'MigrationProgressStatus', taskId: string, status: MigrationStatusEnum, bytesTransferred: string, totalBytes: string, progressPercentage: number, message?: string | null } | null } };

export type UpdateVideoMetadataMutationVariables = Exact<{
  input: UpdateVideoMetadataInput;
}>;


export type UpdateVideoMetadataMutation = { __typename?: 'Mutation', updateVideoMetadata: { __typename?: 'VideoMutationResult', success: boolean, video?: { __typename?: 'Video', id: string, name: string, author: string, introduction: string, seriesName?: string | null, seriesOrder?: number | null, tags: Array<{ __typename?: 'VideoTag', name: string }> } | null } };

export type RecordVideoViewMutationVariables = Exact<{
  videoId: Scalars['ID']['input'];
}>;


export type RecordVideoViewMutation = { __typename?: 'Mutation', recordVideoView: { __typename?: 'VideoMutationResult', success: boolean, video?: { __typename?: 'Video', id: string, viewCount: number } | null } };

export type SetVideoLovedMutationVariables = Exact<{
  videoId: Scalars['ID']['input'];
  loved: Scalars['Boolean']['input'];
}>;


export type SetVideoLovedMutation = { __typename?: 'Mutation', setVideoLoved: { __typename?: 'VideoLovedResult', id: string, loved: boolean, lovedCount: number } };

export type CreateDirectoryMutationVariables = Exact<{
  input: CreateDirectoryInput;
}>;


export type CreateDirectoryMutation = { __typename?: 'Mutation', createDirectory: { __typename?: 'DirectoryMutationResult', success: boolean, name: string, path: string } };

export type DeleteVideoMutationVariables = Exact<{
  videoId: Scalars['ID']['input'];
}>;


export type DeleteVideoMutation = { __typename?: 'Mutation', deleteVideo: { __typename?: 'VideoMutationResult', success: boolean, video?: { __typename?: 'Video', id: string } | null } };

export type SearchVideosQueryVariables = Exact<{
  input: VideoSearchInput;
}>;


export type SearchVideosQuery = { __typename?: 'Query', SearchVideos: { __typename?: 'VideoSearchResult', pagination: { __typename?: 'Pagination', size: number, totalCount: number, currentPageNumber: number }, videos: Array<{ __typename?: 'Video', id: string, name: string, author: string, viewCount: number, lovedCount: number, lastModifyTime: number, thumbnail?: string | null, duration: number, isLocked: boolean }> } };

export type RandomVideosQueryVariables = Exact<{
  input: RandomVideosInput;
}>;


export type RandomVideosQuery = { __typename?: 'Query', randomVideos: Array<{ __typename?: 'Video', id: string, name: string, author: string, viewCount: number, lovedCount: number, lastModifyTime: number, thumbnail?: string | null, duration: number, isLocked: boolean }> };

export type GetTopTagsQueryVariables = Exact<{ [key: string]: never; }>;


export type GetTopTagsQuery = { __typename?: 'Query', getTopTags: Array<{ __typename?: 'VideoTag', name: string, count: number }> };

export type GetTopTagsAsSuggestionQueryVariables = Exact<{ [key: string]: never; }>;


export type GetTopTagsAsSuggestionQuery = { __typename?: 'Query', getTopTags: Array<{ __typename?: 'VideoTag', name: string }> };

export type GetVideoByIdQueryVariables = Exact<{
  videoId: Scalars['ID']['input'];
}>;


export type GetVideoByIdQuery = { __typename?: 'Query', getVideoById: { __typename?: 'Video', id: string, name: string, author: string, viewCount: number, loved: boolean, lovedCount: number, lastModifyTime: number, introduction: string, duration: number, seriesName?: string | null, seriesOrder?: number | null, isLocked: boolean, tags: Array<{ __typename?: 'VideoTag', name: string }> } };

export type SearchSeriesByPrefixQueryVariables = Exact<{
  prefix: Scalars['String']['input'];
  limit: Scalars['Int']['input'];
}>;


export type SearchSeriesByPrefixQuery = { __typename?: 'Query', searchSeriesByPrefix: Array<string> };

export type GetSeriesVideosQueryVariables = Exact<{
  name: Scalars['String']['input'];
}>;


export type GetSeriesVideosQuery = { __typename?: 'Query', getSeriesVideos: Array<{ __typename?: 'Video', id: string, name: string, seriesOrder?: number | null, thumbnail?: string | null, duration: number, isLocked: boolean }> };

export type GetSuggestionsQueryVariables = Exact<{
  input: SuggestionInput;
}>;


export type GetSuggestionsQuery = { __typename?: 'Query', getSuggestions: Array<string> };

export type BrowseDirectoryQueryVariables = Exact<{
  input: RelativePathInput;
}>;


export type BrowseDirectoryQuery = { __typename?: 'Query', browseDirectory: Array<{ __typename?: 'FileBrowseNode', node: { __typename?: 'Video', id: string, isDir: boolean, name: string, author: string, lastModifyTime: number, introduction: string, size: number, duration: number, seriesName?: string | null, seriesOrder?: number | null, isLocked: boolean, relativePath?: string | null, tags: Array<{ __typename?: 'VideoTag', name: string }> } }> };

export type SearchInDirectoryQueryVariables = Exact<{
  input: SearchInDirectoryInput;
}>;


export type SearchInDirectoryQuery = { __typename?: 'Query', searchInDirectory: Array<{ __typename?: 'FileBrowseNode', node: { __typename?: 'Video', id: string, isDir: boolean, name: string, author: string, lastModifyTime: number, introduction: string, size: number, duration: number, seriesName?: string | null, seriesOrder?: number | null, isLocked: boolean, relativePath?: string | null, tags: Array<{ __typename?: 'VideoTag', name: string }> } }> };

export type GetDirectoryMetadataQueryVariables = Exact<{
  input: RelativePathInput;
}>;


export type GetDirectoryMetadataQuery = { __typename?: 'Query', getDirectoryMetadata: { __typename?: 'DirectoryMetadataResult', totalSize: number, lastModifiedTime: number } };

export type BatchUpdateSubscriptionSubscriptionVariables = Exact<{
  input: VideosBatchOperationInput;
}>;


export type BatchUpdateSubscriptionSubscription = { __typename?: 'Subscription', batchUpdateSubscription: { __typename?: 'BatchOperationStatus', status?: string | null, result?: { __typename?: 'VideosBatchOperationResult', resultType: BatchResultType, message?: string | null } | null } };

export type BatchDeleteSubscriptionSubscriptionVariables = Exact<{
  input: VideosBatchOperationInput;
}>;


export type BatchDeleteSubscriptionSubscription = { __typename?: 'Subscription', batchDeleteSubscription: { __typename?: 'BatchOperationStatus', status?: string | null, result?: { __typename?: 'VideosBatchOperationResult', resultType: BatchResultType, message?: string | null } | null } };

export const MeDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"query","name":{"kind":"Name","value":"Me"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"me"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"id"}},{"kind":"Field","name":{"kind":"Name","value":"username"}},{"kind":"Field","name":{"kind":"Name","value":"role"}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class MeGQL extends Apollo.Query<MeQuery, MeQueryVariables> {
    override document = MeDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const LoginDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"mutation","name":{"kind":"Name","value":"Login"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"username"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"String"}}}},{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"password"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"String"}}}},{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"rememberMe"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"Boolean"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"login"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"username"},"value":{"kind":"Variable","name":{"kind":"Name","value":"username"}}},{"kind":"Argument","name":{"kind":"Name","value":"password"},"value":{"kind":"Variable","name":{"kind":"Name","value":"password"}}},{"kind":"Argument","name":{"kind":"Name","value":"rememberMe"},"value":{"kind":"Variable","name":{"kind":"Name","value":"rememberMe"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"id"}},{"kind":"Field","name":{"kind":"Name","value":"username"}},{"kind":"Field","name":{"kind":"Name","value":"role"}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class LoginGQL extends Apollo.Mutation<LoginMutation, LoginMutationVariables> {
    override document = LoginDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const LogoutDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"mutation","name":{"kind":"Name","value":"Logout"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"logout"}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class LogoutGQL extends Apollo.Mutation<LogoutMutation, LogoutMutationVariables> {
    override document = LogoutDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const ChangeUsernameDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"mutation","name":{"kind":"Name","value":"ChangeUsername"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"username"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"String"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"changeUsername"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"username"},"value":{"kind":"Variable","name":{"kind":"Name","value":"username"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"id"}},{"kind":"Field","name":{"kind":"Name","value":"username"}},{"kind":"Field","name":{"kind":"Name","value":"role"}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class ChangeUsernameGQL extends Apollo.Mutation<ChangeUsernameMutation, ChangeUsernameMutationVariables> {
    override document = ChangeUsernameDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const ChangePasswordDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"mutation","name":{"kind":"Name","value":"ChangePassword"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"currentPassword"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"String"}}}},{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"newPassword"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"String"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"changePassword"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"currentPassword"},"value":{"kind":"Variable","name":{"kind":"Name","value":"currentPassword"}}},{"kind":"Argument","name":{"kind":"Name","value":"newPassword"},"value":{"kind":"Variable","name":{"kind":"Name","value":"newPassword"}}}]}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class ChangePasswordGQL extends Apollo.Mutation<ChangePasswordMutation, ChangePasswordMutationVariables> {
    override document = ChangePasswordDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const MyLovedVideosDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"query","name":{"kind":"Name","value":"MyLovedVideos"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"input"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"LibraryPageInput"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"myLovedVideos"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"input"},"value":{"kind":"Variable","name":{"kind":"Name","value":"input"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"pagination"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"size"}},{"kind":"Field","name":{"kind":"Name","value":"totalCount"}},{"kind":"Field","name":{"kind":"Name","value":"currentPageNumber"}}]}},{"kind":"Field","name":{"kind":"Name","value":"videos"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"id"}},{"kind":"Field","name":{"kind":"Name","value":"name"}},{"kind":"Field","name":{"kind":"Name","value":"author"}},{"kind":"Field","name":{"kind":"Name","value":"viewCount"}},{"kind":"Field","name":{"kind":"Name","value":"lovedCount"}},{"kind":"Field","name":{"kind":"Name","value":"lastModifyTime"}},{"kind":"Field","name":{"kind":"Name","value":"thumbnail"}},{"kind":"Field","name":{"kind":"Name","value":"duration"}},{"kind":"Field","name":{"kind":"Name","value":"isLocked"}}]}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class MyLovedVideosGQL extends Apollo.Query<MyLovedVideosQuery, MyLovedVideosQueryVariables> {
    override document = MyLovedVideosDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const MyViewHistoryDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"query","name":{"kind":"Name","value":"MyViewHistory"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"input"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"LibraryPageInput"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"myViewHistory"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"input"},"value":{"kind":"Variable","name":{"kind":"Name","value":"input"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"pagination"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"size"}},{"kind":"Field","name":{"kind":"Name","value":"totalCount"}},{"kind":"Field","name":{"kind":"Name","value":"currentPageNumber"}}]}},{"kind":"Field","name":{"kind":"Name","value":"videos"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"id"}},{"kind":"Field","name":{"kind":"Name","value":"name"}},{"kind":"Field","name":{"kind":"Name","value":"author"}},{"kind":"Field","name":{"kind":"Name","value":"viewCount"}},{"kind":"Field","name":{"kind":"Name","value":"lovedCount"}},{"kind":"Field","name":{"kind":"Name","value":"lastModifyTime"}},{"kind":"Field","name":{"kind":"Name","value":"thumbnail"}},{"kind":"Field","name":{"kind":"Name","value":"duration"}},{"kind":"Field","name":{"kind":"Name","value":"isLocked"}}]}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class MyViewHistoryGQL extends Apollo.Query<MyViewHistoryQuery, MyViewHistoryQueryVariables> {
    override document = MyViewHistoryDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const MigrationPreflightDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"mutation","name":{"kind":"Name","value":"MigrationPreflight"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"input"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"MigrationPreflightInput"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"migrationPreflight"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"input"},"value":{"kind":"Variable","name":{"kind":"Name","value":"input"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"valid"}},{"kind":"Field","name":{"kind":"Name","value":"sourceFileSize"}},{"kind":"Field","name":{"kind":"Name","value":"conflictExists"}},{"kind":"Field","name":{"kind":"Name","value":"spaceAvailable"}},{"kind":"Field","name":{"kind":"Name","value":"spaceSufficient"}},{"kind":"Field","name":{"kind":"Name","value":"alreadyMigrating"}},{"kind":"Field","name":{"kind":"Name","value":"sameLocation"}},{"kind":"Field","name":{"kind":"Name","value":"errorMessage"}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class MigrationPreflightGQL extends Apollo.Mutation<MigrationPreflightMutation, MigrationPreflightMutationVariables> {
    override document = MigrationPreflightDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const CreateMigrationTaskDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"mutation","name":{"kind":"Name","value":"CreateMigrationTask"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"input"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"CreateMigrationTaskInput"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"createMigrationTask"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"input"},"value":{"kind":"Variable","name":{"kind":"Name","value":"input"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"success"}},{"kind":"Field","name":{"kind":"Name","value":"errorMessage"}},{"kind":"Field","name":{"kind":"Name","value":"task"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"id"}},{"kind":"Field","name":{"kind":"Name","value":"sourcePath"}},{"kind":"Field","name":{"kind":"Name","value":"sourceCategory"}},{"kind":"Field","name":{"kind":"Name","value":"targetPath"}},{"kind":"Field","name":{"kind":"Name","value":"targetCategory"}},{"kind":"Field","name":{"kind":"Name","value":"fileName"}},{"kind":"Field","name":{"kind":"Name","value":"fileSize"}},{"kind":"Field","name":{"kind":"Name","value":"bytesTransferred"}},{"kind":"Field","name":{"kind":"Name","value":"status"}},{"kind":"Field","name":{"kind":"Name","value":"errorMessage"}},{"kind":"Field","name":{"kind":"Name","value":"failedStep"}},{"kind":"Field","name":{"kind":"Name","value":"conflictStrategy"}},{"kind":"Field","name":{"kind":"Name","value":"renamedTargetPath"}},{"kind":"Field","name":{"kind":"Name","value":"createdAt"}},{"kind":"Field","name":{"kind":"Name","value":"updatedAt"}},{"kind":"Field","name":{"kind":"Name","value":"completedAt"}},{"kind":"Field","name":{"kind":"Name","value":"batchId"}}]}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class CreateMigrationTaskGQL extends Apollo.Mutation<CreateMigrationTaskMutation, CreateMigrationTaskMutationVariables> {
    override document = CreateMigrationTaskDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const CancelMigrationTaskDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"mutation","name":{"kind":"Name","value":"CancelMigrationTask"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"input"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"MigrationTaskActionInput"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"cancelMigrationTask"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"input"},"value":{"kind":"Variable","name":{"kind":"Name","value":"input"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"success"}},{"kind":"Field","name":{"kind":"Name","value":"errorMessage"}},{"kind":"Field","name":{"kind":"Name","value":"task"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"id"}},{"kind":"Field","name":{"kind":"Name","value":"sourcePath"}},{"kind":"Field","name":{"kind":"Name","value":"targetPath"}},{"kind":"Field","name":{"kind":"Name","value":"fileName"}},{"kind":"Field","name":{"kind":"Name","value":"status"}}]}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class CancelMigrationTaskGQL extends Apollo.Mutation<CancelMigrationTaskMutation, CancelMigrationTaskMutationVariables> {
    override document = CancelMigrationTaskDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const GetMigrationTasksDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"query","name":{"kind":"Name","value":"GetMigrationTasks"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"input"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"MigrationTaskQueryInput"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"getMigrationTasks"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"input"},"value":{"kind":"Variable","name":{"kind":"Name","value":"input"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"totalCount"}},{"kind":"Field","name":{"kind":"Name","value":"page"}},{"kind":"Field","name":{"kind":"Name","value":"pageSize"}},{"kind":"Field","name":{"kind":"Name","value":"tasks"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"id"}},{"kind":"Field","name":{"kind":"Name","value":"sourcePath"}},{"kind":"Field","name":{"kind":"Name","value":"sourceCategory"}},{"kind":"Field","name":{"kind":"Name","value":"targetPath"}},{"kind":"Field","name":{"kind":"Name","value":"targetCategory"}},{"kind":"Field","name":{"kind":"Name","value":"fileName"}},{"kind":"Field","name":{"kind":"Name","value":"fileSize"}},{"kind":"Field","name":{"kind":"Name","value":"bytesTransferred"}},{"kind":"Field","name":{"kind":"Name","value":"status"}},{"kind":"Field","name":{"kind":"Name","value":"errorMessage"}},{"kind":"Field","name":{"kind":"Name","value":"failedStep"}},{"kind":"Field","name":{"kind":"Name","value":"conflictStrategy"}},{"kind":"Field","name":{"kind":"Name","value":"renamedTargetPath"}},{"kind":"Field","name":{"kind":"Name","value":"createdAt"}},{"kind":"Field","name":{"kind":"Name","value":"updatedAt"}},{"kind":"Field","name":{"kind":"Name","value":"completedAt"}},{"kind":"Field","name":{"kind":"Name","value":"batchId"}}]}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class GetMigrationTasksGQL extends Apollo.Query<GetMigrationTasksQuery, GetMigrationTasksQueryVariables> {
    override document = GetMigrationTasksDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const MigrationProgressDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"subscription","name":{"kind":"Name","value":"MigrationProgress"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"input"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"MigrationTaskActionInput"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"migrationProgressSubscription"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"input"},"value":{"kind":"Variable","name":{"kind":"Name","value":"input"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"taskId"}},{"kind":"Field","name":{"kind":"Name","value":"status"}},{"kind":"Field","name":{"kind":"Name","value":"bytesTransferred"}},{"kind":"Field","name":{"kind":"Name","value":"totalBytes"}},{"kind":"Field","name":{"kind":"Name","value":"progressPercentage"}},{"kind":"Field","name":{"kind":"Name","value":"message"}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class MigrationProgressGQL extends Apollo.Subscription<MigrationProgressSubscription, MigrationProgressSubscriptionVariables> {
    override document = MigrationProgressDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const MigrationRetryDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"subscription","name":{"kind":"Name","value":"MigrationRetry"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"input"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"MigrationTaskActionInput"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"migrationRetrySubscription"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"input"},"value":{"kind":"Variable","name":{"kind":"Name","value":"input"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"taskId"}},{"kind":"Field","name":{"kind":"Name","value":"status"}},{"kind":"Field","name":{"kind":"Name","value":"bytesTransferred"}},{"kind":"Field","name":{"kind":"Name","value":"totalBytes"}},{"kind":"Field","name":{"kind":"Name","value":"progressPercentage"}},{"kind":"Field","name":{"kind":"Name","value":"message"}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class MigrationRetryGQL extends Apollo.Subscription<MigrationRetrySubscription, MigrationRetrySubscriptionVariables> {
    override document = MigrationRetryDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const MigrationBatchPreflightDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"mutation","name":{"kind":"Name","value":"MigrationBatchPreflight"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"input"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"MigrationBatchPreflightInput"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"migrationBatchPreflight"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"input"},"value":{"kind":"Variable","name":{"kind":"Name","value":"input"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"valid"}},{"kind":"Field","name":{"kind":"Name","value":"totalSize"}},{"kind":"Field","name":{"kind":"Name","value":"spaceAvailable"}},{"kind":"Field","name":{"kind":"Name","value":"spaceSufficient"}},{"kind":"Field","name":{"kind":"Name","value":"items"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"sourceVideoId"}},{"kind":"Field","name":{"kind":"Name","value":"result"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"valid"}},{"kind":"Field","name":{"kind":"Name","value":"sourceFileSize"}},{"kind":"Field","name":{"kind":"Name","value":"conflictExists"}},{"kind":"Field","name":{"kind":"Name","value":"alreadyMigrating"}},{"kind":"Field","name":{"kind":"Name","value":"sameLocation"}},{"kind":"Field","name":{"kind":"Name","value":"errorMessage"}}]}}]}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class MigrationBatchPreflightGQL extends Apollo.Mutation<MigrationBatchPreflightMutation, MigrationBatchPreflightMutationVariables> {
    override document = MigrationBatchPreflightDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const CreateMigrationBatchDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"mutation","name":{"kind":"Name","value":"CreateMigrationBatch"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"input"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"CreateMigrationBatchInput"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"createMigrationBatch"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"input"},"value":{"kind":"Variable","name":{"kind":"Name","value":"input"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"batchId"}},{"kind":"Field","name":{"kind":"Name","value":"tasks"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"id"}},{"kind":"Field","name":{"kind":"Name","value":"sourcePath"}},{"kind":"Field","name":{"kind":"Name","value":"sourceCategory"}},{"kind":"Field","name":{"kind":"Name","value":"targetPath"}},{"kind":"Field","name":{"kind":"Name","value":"targetCategory"}},{"kind":"Field","name":{"kind":"Name","value":"fileName"}},{"kind":"Field","name":{"kind":"Name","value":"fileSize"}},{"kind":"Field","name":{"kind":"Name","value":"bytesTransferred"}},{"kind":"Field","name":{"kind":"Name","value":"status"}},{"kind":"Field","name":{"kind":"Name","value":"errorMessage"}},{"kind":"Field","name":{"kind":"Name","value":"failedStep"}},{"kind":"Field","name":{"kind":"Name","value":"conflictStrategy"}},{"kind":"Field","name":{"kind":"Name","value":"renamedTargetPath"}},{"kind":"Field","name":{"kind":"Name","value":"createdAt"}},{"kind":"Field","name":{"kind":"Name","value":"updatedAt"}},{"kind":"Field","name":{"kind":"Name","value":"completedAt"}},{"kind":"Field","name":{"kind":"Name","value":"batchId"}}]}},{"kind":"Field","name":{"kind":"Name","value":"skipped"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"sourceVideoId"}},{"kind":"Field","name":{"kind":"Name","value":"reason"}}]}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class CreateMigrationBatchGQL extends Apollo.Mutation<CreateMigrationBatchMutation, CreateMigrationBatchMutationVariables> {
    override document = CreateMigrationBatchDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const CancelMigrationBatchDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"mutation","name":{"kind":"Name","value":"CancelMigrationBatch"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"input"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"MigrationBatchActionInput"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"cancelMigrationBatch"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"input"},"value":{"kind":"Variable","name":{"kind":"Name","value":"input"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"batchId"}},{"kind":"Field","name":{"kind":"Name","value":"total"}},{"kind":"Field","name":{"kind":"Name","value":"active"}},{"kind":"Field","name":{"kind":"Name","value":"completed"}},{"kind":"Field","name":{"kind":"Name","value":"failed"}},{"kind":"Field","name":{"kind":"Name","value":"cancelled"}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class CancelMigrationBatchGQL extends Apollo.Mutation<CancelMigrationBatchMutation, CancelMigrationBatchMutationVariables> {
    override document = CancelMigrationBatchDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const RetryMigrationBatchDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"mutation","name":{"kind":"Name","value":"RetryMigrationBatch"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"input"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"MigrationBatchActionInput"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"retryMigrationBatch"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"input"},"value":{"kind":"Variable","name":{"kind":"Name","value":"input"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"batchId"}},{"kind":"Field","name":{"kind":"Name","value":"total"}},{"kind":"Field","name":{"kind":"Name","value":"active"}},{"kind":"Field","name":{"kind":"Name","value":"completed"}},{"kind":"Field","name":{"kind":"Name","value":"failed"}},{"kind":"Field","name":{"kind":"Name","value":"cancelled"}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class RetryMigrationBatchGQL extends Apollo.Mutation<RetryMigrationBatchMutation, RetryMigrationBatchMutationVariables> {
    override document = RetryMigrationBatchDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const MigrationBatchProgressDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"subscription","name":{"kind":"Name","value":"MigrationBatchProgress"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"input"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"MigrationBatchActionInput"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"migrationBatchProgress"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"input"},"value":{"kind":"Variable","name":{"kind":"Name","value":"input"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"summary"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"batchId"}},{"kind":"Field","name":{"kind":"Name","value":"total"}},{"kind":"Field","name":{"kind":"Name","value":"active"}},{"kind":"Field","name":{"kind":"Name","value":"completed"}},{"kind":"Field","name":{"kind":"Name","value":"failed"}},{"kind":"Field","name":{"kind":"Name","value":"cancelled"}}]}},{"kind":"Field","name":{"kind":"Name","value":"task"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"taskId"}},{"kind":"Field","name":{"kind":"Name","value":"status"}},{"kind":"Field","name":{"kind":"Name","value":"bytesTransferred"}},{"kind":"Field","name":{"kind":"Name","value":"totalBytes"}},{"kind":"Field","name":{"kind":"Name","value":"progressPercentage"}},{"kind":"Field","name":{"kind":"Name","value":"message"}}]}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class MigrationBatchProgressGQL extends Apollo.Subscription<MigrationBatchProgressSubscription, MigrationBatchProgressSubscriptionVariables> {
    override document = MigrationBatchProgressDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const UpdateVideoMetadataDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"mutation","name":{"kind":"Name","value":"UpdateVideoMetadata"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"input"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"UpdateVideoMetadataInput"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"updateVideoMetadata"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"input"},"value":{"kind":"Variable","name":{"kind":"Name","value":"input"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"success"}},{"kind":"Field","name":{"kind":"Name","value":"video"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"id"}},{"kind":"Field","name":{"kind":"Name","value":"name"}},{"kind":"Field","name":{"kind":"Name","value":"tags"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"name"}}]}},{"kind":"Field","name":{"kind":"Name","value":"author"}},{"kind":"Field","name":{"kind":"Name","value":"introduction"}},{"kind":"Field","name":{"kind":"Name","value":"seriesName"}},{"kind":"Field","name":{"kind":"Name","value":"seriesOrder"}}]}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class UpdateVideoMetadataGQL extends Apollo.Mutation<UpdateVideoMetadataMutation, UpdateVideoMetadataMutationVariables> {
    override document = UpdateVideoMetadataDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const RecordVideoViewDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"mutation","name":{"kind":"Name","value":"RecordVideoView"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"videoId"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"ID"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"recordVideoView"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"videoId"},"value":{"kind":"Variable","name":{"kind":"Name","value":"videoId"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"success"}},{"kind":"Field","name":{"kind":"Name","value":"video"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"id"}},{"kind":"Field","name":{"kind":"Name","value":"viewCount"}}]}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class RecordVideoViewGQL extends Apollo.Mutation<RecordVideoViewMutation, RecordVideoViewMutationVariables> {
    override document = RecordVideoViewDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const SetVideoLovedDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"mutation","name":{"kind":"Name","value":"SetVideoLoved"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"videoId"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"ID"}}}},{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"loved"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"Boolean"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"setVideoLoved"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"videoId"},"value":{"kind":"Variable","name":{"kind":"Name","value":"videoId"}}},{"kind":"Argument","name":{"kind":"Name","value":"loved"},"value":{"kind":"Variable","name":{"kind":"Name","value":"loved"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"id"}},{"kind":"Field","name":{"kind":"Name","value":"loved"}},{"kind":"Field","name":{"kind":"Name","value":"lovedCount"}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class SetVideoLovedGQL extends Apollo.Mutation<SetVideoLovedMutation, SetVideoLovedMutationVariables> {
    override document = SetVideoLovedDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const CreateDirectoryDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"mutation","name":{"kind":"Name","value":"CreateDirectory"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"input"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"CreateDirectoryInput"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"createDirectory"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"input"},"value":{"kind":"Variable","name":{"kind":"Name","value":"input"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"success"}},{"kind":"Field","name":{"kind":"Name","value":"name"}},{"kind":"Field","name":{"kind":"Name","value":"path"}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class CreateDirectoryGQL extends Apollo.Mutation<CreateDirectoryMutation, CreateDirectoryMutationVariables> {
    override document = CreateDirectoryDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const DeleteVideoDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"mutation","name":{"kind":"Name","value":"DeleteVideo"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"videoId"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"ID"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"deleteVideo"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"videoId"},"value":{"kind":"Variable","name":{"kind":"Name","value":"videoId"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"success"}},{"kind":"Field","name":{"kind":"Name","value":"video"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"id"}}]}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class DeleteVideoGQL extends Apollo.Mutation<DeleteVideoMutation, DeleteVideoMutationVariables> {
    override document = DeleteVideoDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const SearchVideosDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"query","name":{"kind":"Name","value":"SearchVideos"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"input"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"VideoSearchInput"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"SearchVideos"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"input"},"value":{"kind":"Variable","name":{"kind":"Name","value":"input"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"pagination"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"size"}},{"kind":"Field","name":{"kind":"Name","value":"totalCount"}},{"kind":"Field","name":{"kind":"Name","value":"currentPageNumber"}}]}},{"kind":"Field","name":{"kind":"Name","value":"videos"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"id"}},{"kind":"Field","name":{"kind":"Name","value":"name"}},{"kind":"Field","name":{"kind":"Name","value":"author"}},{"kind":"Field","name":{"kind":"Name","value":"viewCount"}},{"kind":"Field","name":{"kind":"Name","value":"lovedCount"}},{"kind":"Field","name":{"kind":"Name","value":"lastModifyTime"}},{"kind":"Field","name":{"kind":"Name","value":"thumbnail"}},{"kind":"Field","name":{"kind":"Name","value":"duration"}},{"kind":"Field","name":{"kind":"Name","value":"isLocked"}}]}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class SearchVideosGQL extends Apollo.Query<SearchVideosQuery, SearchVideosQueryVariables> {
    override document = SearchVideosDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const RandomVideosDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"query","name":{"kind":"Name","value":"RandomVideos"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"input"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"RandomVideosInput"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"randomVideos"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"input"},"value":{"kind":"Variable","name":{"kind":"Name","value":"input"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"id"}},{"kind":"Field","name":{"kind":"Name","value":"name"}},{"kind":"Field","name":{"kind":"Name","value":"author"}},{"kind":"Field","name":{"kind":"Name","value":"viewCount"}},{"kind":"Field","name":{"kind":"Name","value":"lovedCount"}},{"kind":"Field","name":{"kind":"Name","value":"lastModifyTime"}},{"kind":"Field","name":{"kind":"Name","value":"thumbnail"}},{"kind":"Field","name":{"kind":"Name","value":"duration"}},{"kind":"Field","name":{"kind":"Name","value":"isLocked"}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class RandomVideosGQL extends Apollo.Query<RandomVideosQuery, RandomVideosQueryVariables> {
    override document = RandomVideosDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const GetTopTagsDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"query","name":{"kind":"Name","value":"GetTopTags"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"getTopTags"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"name"}},{"kind":"Field","name":{"kind":"Name","value":"count"}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class GetTopTagsGQL extends Apollo.Query<GetTopTagsQuery, GetTopTagsQueryVariables> {
    override document = GetTopTagsDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const GetTopTagsAsSuggestionDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"query","name":{"kind":"Name","value":"GetTopTagsAsSuggestion"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"getTopTags"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"name"}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class GetTopTagsAsSuggestionGQL extends Apollo.Query<GetTopTagsAsSuggestionQuery, GetTopTagsAsSuggestionQueryVariables> {
    override document = GetTopTagsAsSuggestionDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const GetVideoByIdDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"query","name":{"kind":"Name","value":"GetVideoById"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"videoId"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"ID"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"getVideoById"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"videoId"},"value":{"kind":"Variable","name":{"kind":"Name","value":"videoId"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"id"}},{"kind":"Field","name":{"kind":"Name","value":"name"}},{"kind":"Field","name":{"kind":"Name","value":"tags"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"name"}}]}},{"kind":"Field","name":{"kind":"Name","value":"author"}},{"kind":"Field","name":{"kind":"Name","value":"viewCount"}},{"kind":"Field","name":{"kind":"Name","value":"loved"}},{"kind":"Field","name":{"kind":"Name","value":"lovedCount"}},{"kind":"Field","name":{"kind":"Name","value":"lastModifyTime"}},{"kind":"Field","name":{"kind":"Name","value":"introduction"}},{"kind":"Field","name":{"kind":"Name","value":"duration"}},{"kind":"Field","name":{"kind":"Name","value":"seriesName"}},{"kind":"Field","name":{"kind":"Name","value":"seriesOrder"}},{"kind":"Field","name":{"kind":"Name","value":"isLocked"}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class GetVideoByIdGQL extends Apollo.Query<GetVideoByIdQuery, GetVideoByIdQueryVariables> {
    override document = GetVideoByIdDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const SearchSeriesByPrefixDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"query","name":{"kind":"Name","value":"SearchSeriesByPrefix"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"prefix"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"String"}}}},{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"limit"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"Int"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"searchSeriesByPrefix"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"prefix"},"value":{"kind":"Variable","name":{"kind":"Name","value":"prefix"}}},{"kind":"Argument","name":{"kind":"Name","value":"limit"},"value":{"kind":"Variable","name":{"kind":"Name","value":"limit"}}}]}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class SearchSeriesByPrefixGQL extends Apollo.Query<SearchSeriesByPrefixQuery, SearchSeriesByPrefixQueryVariables> {
    override document = SearchSeriesByPrefixDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const GetSeriesVideosDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"query","name":{"kind":"Name","value":"GetSeriesVideos"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"name"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"String"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"getSeriesVideos"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"name"},"value":{"kind":"Variable","name":{"kind":"Name","value":"name"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"id"}},{"kind":"Field","name":{"kind":"Name","value":"name"}},{"kind":"Field","name":{"kind":"Name","value":"seriesOrder"}},{"kind":"Field","name":{"kind":"Name","value":"thumbnail"}},{"kind":"Field","name":{"kind":"Name","value":"duration"}},{"kind":"Field","name":{"kind":"Name","value":"isLocked"}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class GetSeriesVideosGQL extends Apollo.Query<GetSeriesVideosQuery, GetSeriesVideosQueryVariables> {
    override document = GetSeriesVideosDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const GetSuggestionsDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"query","name":{"kind":"Name","value":"GetSuggestions"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"input"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"SuggestionInput"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"getSuggestions"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"input"},"value":{"kind":"Variable","name":{"kind":"Name","value":"input"}}}]}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class GetSuggestionsGQL extends Apollo.Query<GetSuggestionsQuery, GetSuggestionsQueryVariables> {
    override document = GetSuggestionsDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const BrowseDirectoryDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"query","name":{"kind":"Name","value":"BrowseDirectory"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"input"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"RelativePathInput"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"browseDirectory"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"input"},"value":{"kind":"Variable","name":{"kind":"Name","value":"input"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"node"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"id"}},{"kind":"Field","name":{"kind":"Name","value":"isDir"}},{"kind":"Field","name":{"kind":"Name","value":"name"}},{"kind":"Field","name":{"kind":"Name","value":"tags"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"name"}}]}},{"kind":"Field","name":{"kind":"Name","value":"author"}},{"kind":"Field","name":{"kind":"Name","value":"lastModifyTime"}},{"kind":"Field","name":{"kind":"Name","value":"introduction"}},{"kind":"Field","name":{"kind":"Name","value":"size"}},{"kind":"Field","name":{"kind":"Name","value":"duration"}},{"kind":"Field","name":{"kind":"Name","value":"seriesName"}},{"kind":"Field","name":{"kind":"Name","value":"seriesOrder"}},{"kind":"Field","name":{"kind":"Name","value":"isLocked"}},{"kind":"Field","name":{"kind":"Name","value":"relativePath"}}]}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class BrowseDirectoryGQL extends Apollo.Query<BrowseDirectoryQuery, BrowseDirectoryQueryVariables> {
    override document = BrowseDirectoryDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const SearchInDirectoryDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"query","name":{"kind":"Name","value":"SearchInDirectory"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"input"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"SearchInDirectoryInput"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"searchInDirectory"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"input"},"value":{"kind":"Variable","name":{"kind":"Name","value":"input"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"node"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"id"}},{"kind":"Field","name":{"kind":"Name","value":"isDir"}},{"kind":"Field","name":{"kind":"Name","value":"name"}},{"kind":"Field","name":{"kind":"Name","value":"tags"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"name"}}]}},{"kind":"Field","name":{"kind":"Name","value":"author"}},{"kind":"Field","name":{"kind":"Name","value":"lastModifyTime"}},{"kind":"Field","name":{"kind":"Name","value":"introduction"}},{"kind":"Field","name":{"kind":"Name","value":"size"}},{"kind":"Field","name":{"kind":"Name","value":"duration"}},{"kind":"Field","name":{"kind":"Name","value":"seriesName"}},{"kind":"Field","name":{"kind":"Name","value":"seriesOrder"}},{"kind":"Field","name":{"kind":"Name","value":"isLocked"}},{"kind":"Field","name":{"kind":"Name","value":"relativePath"}}]}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class SearchInDirectoryGQL extends Apollo.Query<SearchInDirectoryQuery, SearchInDirectoryQueryVariables> {
    override document = SearchInDirectoryDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const GetDirectoryMetadataDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"query","name":{"kind":"Name","value":"GetDirectoryMetadata"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"input"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"RelativePathInput"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"getDirectoryMetadata"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"input"},"value":{"kind":"Variable","name":{"kind":"Name","value":"input"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"totalSize"}},{"kind":"Field","name":{"kind":"Name","value":"lastModifiedTime"}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class GetDirectoryMetadataGQL extends Apollo.Query<GetDirectoryMetadataQuery, GetDirectoryMetadataQueryVariables> {
    override document = GetDirectoryMetadataDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const BatchUpdateSubscriptionDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"subscription","name":{"kind":"Name","value":"BatchUpdateSubscription"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"input"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"VideosBatchOperationInput"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"batchUpdateSubscription"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"input"},"value":{"kind":"Variable","name":{"kind":"Name","value":"input"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"result"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"resultType"}},{"kind":"Field","name":{"kind":"Name","value":"message"}}]}},{"kind":"Field","name":{"kind":"Name","value":"status"}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class BatchUpdateSubscriptionGQL extends Apollo.Subscription<BatchUpdateSubscriptionSubscription, BatchUpdateSubscriptionSubscriptionVariables> {
    override document = BatchUpdateSubscriptionDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }
export const BatchDeleteSubscriptionDocument = {"kind":"Document","definitions":[{"kind":"OperationDefinition","operation":"subscription","name":{"kind":"Name","value":"BatchDeleteSubscription"},"variableDefinitions":[{"kind":"VariableDefinition","variable":{"kind":"Variable","name":{"kind":"Name","value":"input"}},"type":{"kind":"NonNullType","type":{"kind":"NamedType","name":{"kind":"Name","value":"VideosBatchOperationInput"}}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"batchDeleteSubscription"},"arguments":[{"kind":"Argument","name":{"kind":"Name","value":"input"},"value":{"kind":"Variable","name":{"kind":"Name","value":"input"}}}],"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"result"},"selectionSet":{"kind":"SelectionSet","selections":[{"kind":"Field","name":{"kind":"Name","value":"resultType"}},{"kind":"Field","name":{"kind":"Name","value":"message"}}]}},{"kind":"Field","name":{"kind":"Name","value":"status"}}]}}]}}]} as unknown as DocumentNode;

  @Injectable({
    providedIn: 'root'
  })
  export class BatchDeleteSubscriptionGQL extends Apollo.Subscription<BatchDeleteSubscriptionSubscription, BatchDeleteSubscriptionSubscriptionVariables> {
    override document = BatchDeleteSubscriptionDocument;
    
    constructor(apollo: Apollo.Apollo) {
      super(apollo);
    }
  }