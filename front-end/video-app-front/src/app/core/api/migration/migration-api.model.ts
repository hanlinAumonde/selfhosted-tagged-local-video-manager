import {
  MigrationPreflightMutation,
  CreateMigrationMutation,
  CancelMigrationMutation,
  CancelMigrationTaskMutation,
  RetryMigrationTaskMutation,
  GetMigrationTasksQuery,
  MigrationProgressSubscription,
} from '@core/graphql/generated/graphql';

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
