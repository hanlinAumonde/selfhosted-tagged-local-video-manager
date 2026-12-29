import strawberry

from src.features.accounts import accounts_resolver
from src.features.browsing import browsing_resolver
from src.features.catalog import catalog_resolver
from src.features.library import library_resolver
from src.features.migration import migration_resolver

from src.schema.utils.permissions import IsAdmin, IsAuthenticated
from src.schema.types.fileBrowse_type import FileBrowseNode
from src.schema.types.migration_type import MigrationTaskListResult
from src.schema.types.account_type import AuthUser
from src.schema.types.video_type import Video, VideoTag
from src.schema.types.search_type import (
    AuthorSearchResult,
    DirectoryMetadataResult,
    VideoSearchResult,
)


@strawberry.type
class Query:
    SearchVideos: VideoSearchResult = strawberry.field(resolver=catalog_resolver.resolve_search_videos, permission_classes=[IsAuthenticated])

    searchAuthors: AuthorSearchResult = strawberry.field(resolver=catalog_resolver.resolve_search_authors, permission_classes=[IsAuthenticated])

    authorVideos: VideoSearchResult = strawberry.field(resolver=catalog_resolver.resolve_author_videos, permission_classes=[IsAuthenticated])

    relatedTags: list[VideoTag] = strawberry.field(resolver=catalog_resolver.resolve_related_tags, permission_classes=[IsAuthenticated])

    randomVideos: list[Video] = strawberry.field(resolver=catalog_resolver.resolve_random_videos, permission_classes=[IsAuthenticated])

    getTopTags: list[VideoTag] = strawberry.field(resolver=catalog_resolver.resolve_get_top_tags, permission_classes=[IsAuthenticated])

    getSuggestions: list[str] = strawberry.field(resolver=catalog_resolver.resolve_get_suggestions, permission_classes=[IsAuthenticated])

    getVideoById: Video = strawberry.field(resolver=catalog_resolver.resolve_get_video_by_id, permission_classes=[IsAuthenticated])

    browseDirectory: list[FileBrowseNode] = strawberry.field(resolver=browsing_resolver.resolve_browse_directory, permission_classes=[IsAdmin])

    listSubdirectories: list[str] = strawberry.field(resolver=browsing_resolver.resolve_list_subdirectories, permission_classes=[IsAdmin])

    searchInDirectory: list[FileBrowseNode] = strawberry.field(resolver=browsing_resolver.resolve_search_in_directory, permission_classes=[IsAdmin])

    getDirectoryMetadata: DirectoryMetadataResult = strawberry.field(resolver=browsing_resolver.resolve_directory_metadata, permission_classes=[IsAdmin])

    searchSeriesByPrefix: list[str] = strawberry.field(resolver=catalog_resolver.resolve_search_series_by_prefix, permission_classes=[IsAuthenticated])

    getSeriesVideos: list[Video] = strawberry.field(resolver=catalog_resolver.resolve_get_series_videos, permission_classes=[IsAuthenticated])

    getMigrationTasks: MigrationTaskListResult = strawberry.field(resolver=migration_resolver.resolve_get_migration_tasks, permission_classes=[IsAdmin])

    myLovedVideos: VideoSearchResult = strawberry.field(resolver=library_resolver.resolve_my_loved_videos, permission_classes=[IsAuthenticated])

    myViewHistory: VideoSearchResult = strawberry.field(resolver=library_resolver.resolve_my_view_history, permission_classes=[IsAuthenticated])

    # Public: an anonymous client gets null, which is how it learns it must log in.
    me: AuthUser | None = strawberry.field(resolver=accounts_resolver.resolve_me)
