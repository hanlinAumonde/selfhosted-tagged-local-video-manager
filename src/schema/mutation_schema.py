import strawberry

from src.features.accounts import accounts_resolver
from src.features.browsing import browsing_resolver
from src.features.catalog import catalog_resolver
from src.features.library import library_resolver
from src.features.migration import migration_resolver

from src.schema.utils.permissions import IsAdmin, IsAuthenticated
from src.schema.types.fileBrowse_type import DirectoryMutationResult, VideoMutationResult
from src.schema.types.account_type import AuthUser
from src.schema.types.video_type import VideoLovedResult
from src.schema.types.migration_type import (
    CreateMigrationResult,
    MigrationPreflightResult,
    MigrationSummary,
    MigrationTaskMutationResult,
)

@strawberry.type
class Mutation:
    updateVideoMetadata: VideoMutationResult = strawberry.mutation(resolver=catalog_resolver.resolve_update_video_metadata, permission_classes=[IsAdmin])

    recordVideoView: VideoMutationResult = strawberry.mutation(resolver=library_resolver.resolve_record_video_view, permission_classes=[IsAuthenticated])

    setVideoLoved: VideoLovedResult = strawberry.mutation(resolver=library_resolver.resolve_set_video_loved, permission_classes=[IsAuthenticated])

    deleteVideo: VideoMutationResult = strawberry.mutation(resolver=catalog_resolver.resolve_delete_video, permission_classes=[IsAdmin])

    createDirectory: DirectoryMutationResult = strawberry.mutation(resolver=browsing_resolver.resolve_create_directory, permission_classes=[IsAdmin])

    migrationPreflight: MigrationPreflightResult = strawberry.mutation(resolver=migration_resolver.resolve_migration_preflight, permission_classes=[IsAdmin])

    createMigration: CreateMigrationResult = strawberry.mutation(resolver=migration_resolver.resolve_create_migration, permission_classes=[IsAdmin])

    cancelMigration: MigrationSummary = strawberry.mutation(resolver=migration_resolver.resolve_cancel_migration, permission_classes=[IsAdmin])

    retryMigration: MigrationSummary = strawberry.mutation(resolver=migration_resolver.resolve_retry_migration, permission_classes=[IsAdmin])

    cancelMigrationTask: MigrationTaskMutationResult = strawberry.mutation(resolver=migration_resolver.resolve_cancel_migration_task, permission_classes=[IsAdmin])

    retryMigrationTask: MigrationTaskMutationResult = strawberry.mutation(resolver=migration_resolver.resolve_retry_migration_task, permission_classes=[IsAdmin])

    # Public: the only way to obtain a session.
    login: AuthUser = strawberry.mutation(resolver=accounts_resolver.resolve_login)

    logout: bool = strawberry.mutation(resolver=accounts_resolver.resolve_logout, permission_classes=[IsAuthenticated])

    changePassword: bool = strawberry.mutation(resolver=accounts_resolver.resolve_change_password, permission_classes=[IsAuthenticated])

    changeUsername: AuthUser = strawberry.mutation(resolver=accounts_resolver.resolve_change_username, permission_classes=[IsAuthenticated])
