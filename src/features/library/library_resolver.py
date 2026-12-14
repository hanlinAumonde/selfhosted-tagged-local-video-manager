import strawberry

from src.config import Settings
from src.context import ContextEnum, get_context_value
from src.logger import get_logger

from src.features.catalog.services.catalog_service import CatalogService
from src.features.library.services.library_service import LibraryService
from src.features.catalog.services.series_service import SeriesService
from src.features.library.models.data_objects import LibraryPage

from src.schema.utils.permissions import require_user
from src.schema.utils.validate_input import validate_input
from src.schema.types.fileBrowse_type import VideoMutationResult
from src.schema.types.search_type import LibraryPageInput, Pagination, VideoSearchResult
from src.schema.types.video_type import Video, VideoLovedResult

logger = get_logger("library_resolver")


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


async def resolve_record_video_view(videoId: strawberry.ID, info: strawberry.Info) -> VideoMutationResult:
    """
    Resolve function to record a view for a video: the global view count goes up, and the
    video goes to the top of the requesting user's history.

    :param videoId: The ID of the video to record a view for.
    :type videoId: strawberry.ID
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: VideoMutationResult containing the video with its updated view count.
    :rtype: VideoMutationResult
    """
    catalogService: CatalogService = get_context_value(info, ContextEnum.CATALOG_SERVICE)
    library: LibraryService = get_context_value(info, ContextEnum.LIBRARY_SERVICE)
    user = await require_user(info)
    video_model = await catalogService.record_view(str(videoId))
    await library.record_view(user.id, str(videoId))

    positions = await SeriesService.positions_of([video_model])
    return VideoMutationResult(
        success=True, 
        video=Video.from_mongoDB(
            video_model,
            series=positions.get(str(video_model.id)),
        )
    )


async def resolve_set_video_loved(videoId: strawberry.ID, loved: bool, info: strawberry.Info) -> VideoLovedResult:
    """
    Resolve function to love or unlove a video for the requesting user.

    :param videoId: The video to mark.
    :type videoId: strawberry.ID
    :param loved: True to love, False to unlove.
    :type loved: bool
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :return: The user's mark and the video's count of users who loved it.
    :rtype: VideoLovedResult
    """
    library: LibraryService = get_context_value(info, ContextEnum.LIBRARY_SERVICE)
    user = await require_user(info)
    loved_count = await library.set_loved(user.id, str(videoId), loved)
    return VideoLovedResult(id=videoId, loved=loved, lovedCount=loved_count)


#-------------------------------------------------------------------------------------------------
#------------------------------- Helpers ---------------------------------------------------------
#-------------------------------------------------------------------------------------------------

def _library_page_size(info: strawberry.Info) -> int:
    settings: Settings = get_context_value(info, ContextEnum.SETTINGS)
    return settings.page_size_default.library


async def _library_result(page: LibraryPage, info: strawberry.Info) -> VideoSearchResult:
    catalogService: CatalogService = get_context_value(info, ContextEnum.CATALOG_SERVICE)
    locked = await catalogService.locked_paths(v.path for v in page.videos)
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
                isLocked=video.path in locked,
                series=positions.get(str(video.id)),
            )
            for video in page.videos
        ],
    )