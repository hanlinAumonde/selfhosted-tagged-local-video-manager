import { inject, Injectable } from '@angular/core';
import {
  MigrationPreflightGQL,
  MigrationPreflightInput,
  CreateMigrationGQL,
  CreateMigrationInput,
  CancelMigrationGQL,
  RetryMigrationGQL,
  MigrationActionInput,
  CancelMigrationTaskGQL,
  RetryMigrationTaskGQL,
  MigrationTaskActionInput,
  GetMigrationTasksGQL,
  MigrationTaskQueryInput,
  MigrationProgressGQL,
} from '@core/graphql/generated/graphql';
import { GraphqlResultService } from '@core/graphql/graphql-result.service';
import {
  CancelMigrationTaskDetail,
  RetryMigrationTaskDetail,
  CreateMigrationDetail,
  MigrationPreflightDetail,
  MigrationProgressEvent,
  MigrationSummaryDetail,
  MigrationTaskListDetail,
} from './migration-api.model';

@Injectable({ providedIn: 'root' })
export class MigrationApiService {
  private results = inject(GraphqlResultService);
  private migrationPreflightGQL = inject(MigrationPreflightGQL);
  private createMigrationGQL = inject(CreateMigrationGQL);
  private cancelMigrationGQL = inject(CancelMigrationGQL);
  private retryMigrationGQL = inject(RetryMigrationGQL);
  private cancelMigrationTaskGQL = inject(CancelMigrationTaskGQL);
  private retryMigrationTaskGQL = inject(RetryMigrationTaskGQL);
  private getMigrationTasksGQL = inject(GetMigrationTasksGQL);
  private migrationProgressGQL = inject(MigrationProgressGQL);

  migrationPreflightMutation(input: MigrationPreflightInput) {
    return this.results.toResultState(
      this.migrationPreflightGQL.mutate({ variables: { input } }),
      (data) => (data.migrationPreflight ?? null) as MigrationPreflightDetail | null,
      false
    )
  }

  createMigrationMutation(input: CreateMigrationInput) {
    return this.results.toResultState(
      this.createMigrationGQL.mutate({ variables: { input } }),
      (data) => (data.createMigration ?? null) as CreateMigrationDetail | null,
      false
    )
  }

  cancelMigrationMutation(input: MigrationActionInput) {
    return this.results.toResultState(
      this.cancelMigrationGQL.mutate({ variables: { input } }),
      (data) => (data.cancelMigration ?? null) as MigrationSummaryDetail | null,
      false
    )
  }

  retryMigrationMutation(input: MigrationActionInput) {
    return this.results.toResultState(
      this.retryMigrationGQL.mutate({ variables: { input } }),
      (data) => (data.retryMigration ?? null) as MigrationSummaryDetail | null,
      false
    )
  }

  cancelMigrationTaskMutation(input: MigrationTaskActionInput) {
    return this.results.toResultState(
      this.cancelMigrationTaskGQL.mutate({ variables: { input } }),
      (data) => (data.cancelMigrationTask ?? null) as CancelMigrationTaskDetail | null,
      false
    )
  }

  retryMigrationTaskMutation(input: MigrationTaskActionInput) {
    return this.results.toResultState(
      this.retryMigrationTaskGQL.mutate({ variables: { input } }),
      (data) => (data.retryMigrationTask ?? null) as RetryMigrationTaskDetail | null,
      false
    )
  }

  getMigrationTasksQuery(input: MigrationTaskQueryInput) {
    return this.results.toResultState(
      this.getMigrationTasksGQL.fetch({ variables: { input } }),
      (data) => (data.getMigrationTasks ?? null) as MigrationTaskListDetail | null,
      false
    )
  }

  migrationProgressSubscription(input: MigrationActionInput) {
    return this.results.toResultState(
      this.migrationProgressGQL.subscribe({ variables: { input } }),
      (data) => (data.migrationProgress ?? null) as MigrationProgressEvent | null
    )
  }
}
