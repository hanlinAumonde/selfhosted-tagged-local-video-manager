import strawberry
from src.schema.permissions import IsAdmin, IsAuthenticated

from src.schema.types.fileBrowse_type import DirectoryMutationResult, VideoMutationResult
from src.schema.types.migration_type import (
    CreateMigrationBatchResult,
    MigrationBatchPreflightResult,
    MigrationBatchSummary,
    MigrationPreflightResult,
    MigrationTaskMutationResult,
)
from src.resolvers import account_resolver, mutation_resolver, migration_resolver
from src.schema.types.account_type import AuthUser
from src.schema.types.video_type import VideoLovedResult

@strawberry.type
class Mutation:
    updateVideoMetadata: VideoMutationResult = strawberry.mutation(resolver=mutation_resolver.resolve_update_video_metadata, permission_classes=[IsAdmin])

    recordVideoView: VideoMutationResult = strawberry.mutation(resolver=mutation_resolver.resolve_record_video_view, permission_classes=[IsAuthenticated])

    setVideoLoved: VideoLovedResult = strawberry.mutation(resolver=mutation_resolver.resolve_set_video_loved, permission_classes=[IsAuthenticated])

    deleteVideo: VideoMutationResult = strawberry.mutation(resolver=mutation_resolver.resolve_delete_video, permission_classes=[IsAdmin])

    createDirectory: DirectoryMutationResult = strawberry.mutation(resolver=mutation_resolver.resolve_create_directory, permission_classes=[IsAdmin])

    migrationPreflight: MigrationPreflightResult = strawberry.mutation(resolver=migration_resolver.resolve_migration_preflight, permission_classes=[IsAdmin])

    createMigrationTask: MigrationTaskMutationResult = strawberry.mutation(resolver=migration_resolver.resolve_create_migration_task, permission_classes=[IsAdmin])

    cancelMigrationTask: MigrationTaskMutationResult = strawberry.mutation(resolver=migration_resolver.resolve_cancel_migration_task, permission_classes=[IsAdmin])

    retryMigrationTask: MigrationTaskMutationResult = strawberry.mutation(resolver=migration_resolver.resolve_retry_migration_task, permission_classes=[IsAdmin])

    migrationBatchPreflight: MigrationBatchPreflightResult = strawberry.mutation(resolver=migration_resolver.resolve_migration_batch_preflight, permission_classes=[IsAdmin])

    createMigrationBatch: CreateMigrationBatchResult = strawberry.mutation(resolver=migration_resolver.resolve_create_migration_batch, permission_classes=[IsAdmin])

    cancelMigrationBatch: MigrationBatchSummary = strawberry.mutation(resolver=migration_resolver.resolve_cancel_migration_batch, permission_classes=[IsAdmin])

    retryMigrationBatch: MigrationBatchSummary = strawberry.mutation(resolver=migration_resolver.resolve_retry_migration_batch, permission_classes=[IsAdmin])

    # Public: the only way to obtain a session.
    login: AuthUser = strawberry.mutation(resolver=account_resolver.resolve_login)

    logout: bool = strawberry.mutation(resolver=account_resolver.resolve_logout, permission_classes=[IsAuthenticated])

    changePassword: bool = strawberry.mutation(resolver=account_resolver.resolve_change_password, permission_classes=[IsAuthenticated])

    changeUsername: AuthUser = strawberry.mutation(resolver=account_resolver.resolve_change_username, permission_classes=[IsAuthenticated])
