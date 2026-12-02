import strawberry

from src.config import Settings
from src.context import ContextEnum, get_context_value
from src.errors import DatabaseOperationError
from src.logger import get_logger
from src.resolvers.utils import series_positions, to_browse_nodes, validate_input
from src.schema.types.fileBrowse_type import (
    FileBrowseNode,
    RelativePathInput,
    SearchInDirectoryInput
)
from src.schema.types.search_type import (
    DirectoryMetadataResult,
    LibraryPageInput,
    RandomVideosInput,
    SearchFrom,
    SuggestionInput,
    VideoSearchInput,
    VideoSearchResult,
    Pagination
)
from src.schema.types.video_type import Video, VideoTag
from src.features.browsing.browse_file_service import BrowseFileService, DirectorySearchCriteria
from src.features.catalog.catalog_service import CatalogService, VideoSearchCriteria
from src.features.browsing.dir_metadata_service import DirMetadataService
from src.platform.storage.absolute_path import AbsolutePath
from src.features.catalog.series_service import SeriesService
from src.features.catalog.tag_operation_service import TagOperationService
from src.features.library.library_service import LibraryPage, LibraryService
from src.schema.permissions import require_user

logger = get_logger("query_resolver")
    
async def resolve_search_videos(input: VideoSearchInput, info: strawberry.Info) -> VideoSearchResult:
    """
    Resolve function to search for videos based on various criteria.

    :param input: Filter criteria for searching videos.
    :type input: VideoSearchInput
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: Search results for videos.
    :rtype: VideoSearchResult
    """
    validated_input = validate_input(input, logger, "VideoSearchInput")

    settings: Settings = get_context_value(info, ContextEnum.SETTINGS)
    catalogService: CatalogService = get_context_value(info, ContextEnum.CATALOG_SERVICE)

    if validated_input.fromPage == SearchFrom.FrontalPage.value:
        page_size = settings.page_size_default.homepage_videos
    else:
        page_size = settings.page_size_default.searchpage

    page = await catalogService.search_videos(
        VideoSearchCriteria(
            page_number=validated_input.currentPageNumber or 1,
            page_size=page_size,
            title_keyword=validated_input.titleKeyword.keyWord,
            author=validated_input.author.keyWord,
            tags=validated_input.tags or [],
            sort_by=validated_input.sortBy,
        )
    )

    positions = await series_positions(info, page.videos)
    return VideoSearchResult(
        pagination=Pagination(
            size=page.page_size,
            totalCount=page.total_count,
            currentPageNumber=page.page_number,
        ),
        videos=[
            Video.from_mongoDB(
                video,
                isLocked=video.path in page.locked_paths,
                series=positions.get(str(video.id)),
            )
            for video in page.videos
        ],
    )

async def resolve_random_videos(input: RandomVideosInput, info: strawberry.Info) -> list[Video]:
    """
    One random batch for the homepage's Random Picks rail. The batch size is the homepage
    rail size, not something the client chooses.

    :param input: The pick tags.
    :type input: RandomVideosInput
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: The batch, videos carrying every pick tag first.
    :rtype: list[Video]
    """
    validated_input = validate_input(input, logger, "RandomVideosInput")

    settings: Settings = get_context_value(info, ContextEnum.SETTINGS)
    catalogService: CatalogService = get_context_value(info, ContextEnum.CATALOG_SERVICE)

    picks = await catalogService.random_videos(
        tags=validated_input.tags, size=settings.page_size_default.homepage_videos,
    )

    positions = await series_positions(info, picks.videos)
    return [
        Video.from_mongoDB(
            video,
            isLocked=video.path in picks.locked_paths,
            series=positions.get(str(video.id)),
        )
        for video in picks.videos
    ]

async def resolve_my_loved_videos(input: LibraryPageInput, info: strawberry.Info) -> VideoSearchResult:
    """
    One page of the videos the requesting user loved, the most recently loved first.

    :param input: The page to read.
    :type input: LibraryPageInput
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :rtype: VideoSearchResult
    """
    validated = validate_input(input, logger, "LibraryPageInput")
    library: LibraryService = get_context_value(info, ContextEnum.LIBRARY_SERVICE)
    user = await require_user(info)
    page = await library.loved_page(user.id, validated.page, _library_page_size(info))
    return await _library_result(page, info)


async def resolve_my_view_history(input: LibraryPageInput, info: strawberry.Info) -> VideoSearchResult:
    """
    One page of the videos the requesting user watched, the most recently watched first.

    :param input: The page to read.
    :type input: LibraryPageInput
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :rtype: VideoSearchResult
    """
    validated = validate_input(input, logger, "LibraryPageInput")
    library: LibraryService = get_context_value(info, ContextEnum.LIBRARY_SERVICE)
    user = await require_user(info)
    page = await library.history_page(user.id, validated.page, _library_page_size(info))
    return await _library_result(page, info)


def _library_page_size(info: strawberry.Info) -> int:
    settings: Settings = get_context_value(info, ContextEnum.SETTINGS)
    return settings.page_size_default.library


async def _library_result(page: LibraryPage, info: strawberry.Info) -> VideoSearchResult:
    catalogService: CatalogService = get_context_value(info, ContextEnum.CATALOG_SERVICE)
    locked = await catalogService.locked_paths(v.path for v in page.videos)
    positions = await series_positions(info, page.videos)
    return VideoSearchResult(
        pagination=Pagination(
            size=page.page_size,
            totalCount=page.total_count,
            currentPageNumber=page.page_number,
        ),
        videos=[
            Video.from_mongoDB(
                video,
                isLocked=video.path in locked,
                series=positions.get(str(video.id)),
            )
            for video in page.videos
        ],
    )


async def resolve_get_top_tags(info: strawberry.Info) -> list[VideoTag]:
    """
    Resolve function to retrieve the top video tags.

    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: List of top video tags.
    :rtype: list[VideoTag]
    """
    settings: Settings = get_context_value(info, ContextEnum.SETTINGS)
    tagOperationService: TagOperationService = get_context_value(info, ContextEnum.TAG_OPERATION_SERVICE)
    limit = settings.page_size_default.homepage_tags
    try:
        tag_docs = await tagOperationService.get_top_tag_docs(limit)
        return [VideoTag(name=tag.name, count=tag.tag_count) for tag in tag_docs]
    except Exception as e:
        logger.exception(f"Database operation error during get top tags: {e}")
        raise DatabaseOperationError(operation="get top tags",
                                        details=f"Limit-{limit}")

async def resolve_get_suggestions(input: SuggestionInput, info: strawberry.Info) -> list[str]:
    """
    Resolve function to get suggestions based on a keyword and suggestion type.

    :param input: Input containing the keyword and suggestion type.
    :type input: SuggestionInput
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: Suggestion results.
    :rtype: SuggestionResults
    """
    validated_input = validate_input(input, logger, "SuggestionInput")

    if not validated_input.keyword.keyWord:
        return []

    catalogService: CatalogService = get_context_value(info, ContextEnum.CATALOG_SERVICE)
    return await catalogService.suggest(
        field_name=validated_input.suggestionType,
        keyword=validated_input.keyword.keyWord,
    )

async def resolve_get_video_by_id(videoId: strawberry.ID, info: strawberry.Info) -> Video:
    """
    Resolve function to retrieve a video by its ID.

    :param videoId: The ID of the video to retrieve.
    :type videoId: strawberry.ID
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: The video corresponding to the given ID.
    :rtype: Video
    """
    catalogService: CatalogService = get_context_value(info, ContextEnum.CATALOG_SERVICE)
    video_model = await catalogService.get_video(str(videoId))

    # Returned rather than refused: the player page needs the metadata in order to show
    # why playback is unavailable.
    positions = await series_positions(info, [video_model])
    return Video.from_mongoDB(
        video_model,
        isLocked=await catalogService.is_locked(video_model.path),
        series=positions.get(str(video_model.id)),
    )

async def resolve_browse_directory(input: RelativePathInput, info: strawberry.Info) -> list[FileBrowseNode]:
    """
    Resolve function to browse videos in a directory specified by a relative path.

    :param input: The relative path input to browse.
    :type input: RelativePathInput
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: List of file browse nodes in the specified directory.
    :rtype: list[FileBrowseNode]
    """
    validated_input = validate_input(input, logger, "RelativePathInput")

    browseFileService: BrowseFileService = get_context_value(info, ContextEnum.BROWSE_FILE_SERVICE)
    entries = await browseFileService.get_node_list_in_directory(
        AbsolutePath.from_relative_path(
            parsedPath=validated_input.parsedPath,
            handlerService=get_context_value(info, ContextEnum.RESOURCE_HANDLER_SERVICE),
            settings=get_context_value(info, ContextEnum.SETTINGS)
        ),
        skipCache=validated_input.skipCache,
        recursiveCalculation=validated_input.recursiveCalculation
    )
    return await to_browse_nodes(entries, info)


async def resolve_search_in_directory(input: SearchInDirectoryInput, info: strawberry.Info) -> list[FileBrowseNode]:
    """
    Resolve function to search the catalogued videos under a directory and everything
    below it, by name, author and tags.

    Results are published as ``FileBrowseNode`` — the same shape ``browseDirectory``
    returns — so the frontend renders them through the table it already has, with every
    row action working as it does in an ordinary listing.

    :param input: The directory to search and the fields to match.
    :type input: SearchInDirectoryInput
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: List of file browse nodes matching the search.
    :rtype: list[FileBrowseNode]
    """
    validated_input = validate_input(input, logger, "SearchInDirectoryInput")

    browseFileService: BrowseFileService = get_context_value(info, ContextEnum.BROWSE_FILE_SERVICE)
    entries = await browseFileService.search_videos_in_directory(
        AbsolutePath.from_relative_path(
            parsedPath=validated_input.path.parsedPath,
            handlerService=get_context_value(info, ContextEnum.RESOURCE_HANDLER_SERVICE),
            settings=get_context_value(info, ContextEnum.SETTINGS)
        ),
        DirectorySearchCriteria(
            name=validated_input.name.keyWord,
            author=validated_input.author.keyWord,
            tags=validated_input.tags,
        )
    )
    return await to_browse_nodes(entries, info)




async def resolve_search_series_by_prefix(prefix: str, limit: int, info: strawberry.Info) -> list[str]:
    """
    Resolve function to look up series names containing the given keyword (case-insensitive),
    with names starting with it ranked first. Used for the autocomplete dropdown in the video
    edit panel.

    :param prefix: The keyword to search for; matched anywhere in the series name.
    :type prefix: str
    :param limit: The maximum number of series names to return.
    :type limit: int
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: List of series names matching the keyword.
    :rtype: list[str]
    """
    if limit <= 0:
        return []
    try:
        seriesService: SeriesService = get_context_value(info, ContextEnum.SERIES_SERVICE)
        return await seriesService.search_by_prefix(prefix or "", limit)
    except Exception as e:
        logger.exception(f"Database operation error during search series by prefix: {e}")
        raise DatabaseOperationError(operation="search series by prefix",
                                        details=f"Prefix-{prefix}, Limit-{limit}")

async def resolve_get_series_videos(name: str, info: strawberry.Info) -> list[Video]:
    """
    Resolve function to retrieve all videos belonging to a series, ordered by seriesOrder
    ascending. Videos outside the currently configured categories are excluded.

    :param name: The name of the series to retrieve videos for.
    :type name: str
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: List of videos in the specified series.
    :rtype: list[Video]
    """
    if not name:
        return []
    try:
        settings: Settings = get_context_value(info, ContextEnum.SETTINGS)
        seriesService: SeriesService = get_context_value(info, ContextEnum.SERIES_SERVICE)
        valid_categories = settings.get_valid_categories()
        video_models = await seriesService.get_videos_in_series(name, valid_categories)
        catalogService: CatalogService = get_context_value(info, ContextEnum.CATALOG_SERVICE)
        locked_paths = await catalogService.locked_paths(vm.path for vm in video_models)
        positions = await seriesService.positions_of(video_models)
        return [
            Video.from_mongoDB(
                vm,
                isLocked=vm.path in locked_paths,
                series=positions.get(str(vm.id)),
            )
            for vm in video_models
        ]
    except Exception as e:
        logger.exception(f"Database operation error during get series videos: {e}")
        raise DatabaseOperationError(operation="get series videos", details=f"Name-{name}")

async def resolve_directory_metadata(input: RelativePathInput, info: strawberry.Info) -> DirectoryMetadataResult:
    """
    Resolve function to get metadata of a directory specified by a relative path.

    :param input: The relative path input of the directory.
    :type input: RelativePathInput
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: Directory metadata result containing total size and last modified time.
    :rtype: DirectoryMetadataResult
    """
    validated_input = validate_input(input, logger, "RelativePathInput")
    
    abs_path = AbsolutePath.from_relative_path(
        parsedPath=validated_input.parsedPath,
        handlerService=get_context_value(info, ContextEnum.RESOURCE_HANDLER_SERVICE),
        settings=get_context_value(info, ContextEnum.SETTINGS)
    )
    if abs_path.is_root_level() or abs_path.is_category_level():
        return DirectoryMetadataResult(
            totalSize=0.0,
            lastModifiedTime=0.0
        )
    dirMetadataService: DirMetadataService = get_context_value(info, ContextEnum.DIR_METADATA_SERVICE)
    size, last_update_time = await dirMetadataService.calculate_directory_metadata(
        abs_path,
        skipCache=True,
        recursiveCalculation=True
    )

    return DirectoryMetadataResult(
        totalSize=size,
        lastModifiedTime=last_update_time
    )