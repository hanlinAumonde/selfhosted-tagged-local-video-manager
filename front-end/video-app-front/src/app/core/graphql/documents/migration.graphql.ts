import { gql } from 'apollo-angular';

export const MIGRATION_PREFLIGHT = gql`
  mutation MigrationPreflight($input: MigrationPreflightInput!) {
    migrationPreflight(input: $input) {
      valid
      totalSize
      spaceAvailable
      spaceSufficient
      items {
        sourceVideoId
        result {
          valid
          sourceFileSize
          conflictExists
          alreadyMigrating
          sameLocation
          errorMessage
        }
      }
    }
  }
`;

export const CREATE_MIGRATION = gql`
  mutation CreateMigration($input: CreateMigrationInput!) {
    createMigration(input: $input) {
      migrationId
      tasks {
        id
        sourcePath
        sourceCategory
        targetPath
        targetCategory
        fileName
        fileSize
        bytesTransferred
        status
        errorMessage
        failedStep
        conflictStrategy
        renamedTargetPath
        createdAt
        updatedAt
        completedAt
        migrationId
      }
      skipped {
        sourceVideoId
        reason
      }
    }
  }
`;

export const CANCEL_MIGRATION = gql`
  mutation CancelMigration($input: MigrationActionInput!) {
    cancelMigration(input: $input) {
      migrationId
      total
      active
      completed
      failed
      cancelled
    }
  }
`;

export const RETRY_MIGRATION = gql`
  mutation RetryMigration($input: MigrationActionInput!) {
    retryMigration(input: $input) {
      migrationId
      total
      active
      completed
      failed
      cancelled
    }
  }
`;

export const CANCEL_MIGRATION_TASK = gql`
  mutation CancelMigrationTask($input: MigrationTaskActionInput!) {
    cancelMigrationTask(input: $input) {
      success
      errorMessage
      task {
        id
        sourcePath
        targetPath
        fileName
        status
      }
    }
  }
`;

export const RETRY_MIGRATION_TASK = gql`
  mutation RetryMigrationTask($input: MigrationTaskActionInput!) {
    retryMigrationTask(input: $input) {
      success
      errorMessage
      task {
        id
        status
      }
    }
  }
`;

export const GET_MIGRATION_TASKS = gql`
  query GetMigrationTasks($input: MigrationTaskQueryInput!) {
    getMigrationTasks(input: $input) {
      totalCount
      page
      pageSize
      tasks {
        id
        sourcePath
        sourceCategory
        targetPath
        targetCategory
        fileName
        fileSize
        bytesTransferred
        status
        errorMessage
        failedStep
        conflictStrategy
        renamedTargetPath
        createdAt
        updatedAt
        completedAt
        migrationId
      }
    }
  }
`;

export const MIGRATION_PROGRESS = gql`
  subscription MigrationProgress($input: MigrationActionInput!) {
    migrationProgress(input: $input) {
      summary {
        migrationId
        total
        active
        completed
        failed
        cancelled
      }
      task {
        taskId
        status
        bytesTransferred
        totalBytes
        progressPercentage
        message
      }
    }
  }
`;
