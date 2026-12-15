import strawberry

from src.config import Settings
from src.context import ContextEnum, get_context_value
from src.errors import DatabaseOperationError
from src.logger import get_logger

from src.features.catalog.services.series_service import SeriesService
from src.features.catalog.services.catalog_service import CatalogService
from src.features.catalog.services.tag_operation_service import TagOperationService
from src.features.catalog.models.data_objects import (
    VideoSearchCriteria, VideoSearchPage
)

from src.schema.utils.validate_input import validate_input
from src.schema.types.fileBrowse_type import VideoMutationResult
from src.schema.types.video_type import UpdateVideoMetadataInput, Video, VideoTag
from src.schema.types.search_type import (
    Author,
    AuthorSearchInput,
    AuthorSearchResult,
    AuthorVideosInput,
    Pagination,
    RandomVideosInput,
    RelatedTagsInput,
    SearchFrom,
    SuggestionInput,
    VideoSearchInput,
    VideoSearchResult,
)


logger = get_logger("catalog_resolver")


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
    return await _video_page(page, info)

async def resolve_search_authors(input: AuthorSearchInput, info: strawberry.Info) -> AuthorSearchResult:
    """
    One page of the authors whose name contains the keyword.

    :param input: The keyword, the order and the page.
    :type input: AuthorSearchInput
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: The authors, each with how many videos they have.
    :rtype: AuthorSearchResult
    """
    validated_input = validate_input(input, logger, "AuthorSearchInput")

    settings: Settings = get_context_value(info, ContextEnum.SETTINGS)
    catalogService: CatalogService = get_context_value(info, ContextEnum.CATALOG_SERVICE)

    page = await catalogService.search_authors(
        keyword=validated_input.keyword,
        sort_by=validated_input.sortBy,
        page_number=validated_input.currentPageNumber,
        page_size=settings.page_size_default.authors,
    )
    return AuthorSearchResult(
        pagination=Pagination(
            size=page.page_size,
            totalCount=page.total_count,
            currentPageNumber=page.page_number,
        ),
        authors=[Author(name=a.name, videoCount=a.video_count) for a in page.authors],
    )


async def resolve_author_videos(input: AuthorVideosInput, info: strawberry.Info) -> VideoSearchResult:
    """
    One page of an author's videos; empty when nobody has that name.

    :param input: The author's exact name, the order and the page.
    :type input: AuthorVideosInput
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: The page, shaped like a video search.
    :rtype: VideoSearchResult
    """
    validated_input = validate_input(input, logger, "AuthorVideosInput")

    settings: Settings = get_context_value(info, ContextEnum.SETTINGS)
    catalogService: CatalogService = get_context_value(info, ContextEnum.CATALOG_SERVICE)

    page = await catalogService.author_videos(
        author=validated_input.name,
        sort_by=validated_input.sortBy,
        page_number=validated_input.currentPageNumber,
        page_size=settings.page_size_default.author_videos,
    )
    return await _video_page(page, info)


async def resolve_related_tags(input: RelatedTagsInput, info: strawberry.Info) -> list[VideoTag]:
    """
    The tags to narrow a video search with, each with how many videos it would leave.

    :param input: The criteria of the video search.
    :type input: RelatedTagsInput
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: The most common tags of the videos found, without the ones already chosen.
    :rtype: list[VideoTag]
    """
    validated_input = validate_input(input, logger, "RelatedTagsInput")

    settings: Settings = get_context_value(info, ContextEnum.SETTINGS)
    catalogService: CatalogService = get_context_value(info, ContextEnum.CATALOG_SERVICE)

    title, author = validated_input.titleKeyword, validated_input.author
    related = await catalogService.related_tags(
        limit=settings.page_size_default.related_tags,
        title_keyword=title.keyWord if title else None,
        author=author.keyWord if author else None,
        tags=validated_input.tags,
    )
    return [VideoTag(name=tag.name, count=tag.count) for tag in related]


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

    positions = await SeriesService.positions_of(picks.videos)
    return [
        Video.from_mongoDB(
            video,
            isLocked=video.path in picks.locked_paths,
            series=positions.get(str(video.id)),
        )
        for video in picks.videos
    ]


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
    positions = await SeriesService.positions_of([video_model])
    return Video.from_mongoDB(
        video_model,
        isLocked=await catalogService.is_locked(video_model.path),
        series=positions.get(str(video_model.id)),
    )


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


async def resolve_update_video_metadata(input: UpdateVideoMetadataInput, info: strawberry.Info) -> VideoMutationResult:
    """
    Resolve function to update the metadata of a video.

    :param input: Input containing the video ID and new metadata.
    :type input: UpdateVideoMetadataInput
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: VideoMutationResult containing a success flag and the updated video.
    :rtype: VideoMutationResult
    """
    validated_input = validate_input(input, logger, "UpdateVideoMetadataInput")

    catalogService: CatalogService = get_context_value(info, ContextEnum.CATALOG_SERVICE)
    video_model = await catalogService.update_metadata(validated_input)

    positions = await SeriesService.positions_of([video_model])
    return VideoMutationResult(
        success=True, 
        video=Video.from_mongoDB(
            video_model,
            series=positions.get(str(video_model.id)),
        )
    )


async def resolve_delete_video(videoId: strawberry.ID, info: strawberry.Info) -> VideoMutationResult:
    """
    Resolve function to delete a video by its ID.

    :param videoId: The ID of the video to delete.
    :type videoId: strawberry.ID
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: VideoMutationResult flagging success; no video is returned, it is gone.
    :rtype: VideoMutationResult
    """
    catalogService: CatalogService = get_context_value(info, ContextEnum.CATALOG_SERVICE)
    await catalogService.delete_video(str(videoId))
    return VideoMutationResult(success=True, video=None)


#-------------------------------------------------------------------------------------------------
#------------------------------- Helpers ---------------------------------------------------------
#-------------------------------------------------------------------------------------------------

async def _video_page(page: VideoSearchPage, info: strawberry.Info) -> VideoSearchResult:
    positions = await SeriesService.positions_of(page.videos)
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
