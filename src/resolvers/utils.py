import strawberry

from src.context import ContextEnum, get_context_value
from src.errors import InputValidationError
from src.features.catalog.series_service import SeriesPlacement, SeriesService
from src.features.catalog.video_model import VideoModel
from src.schema.types.video_type import Video


def validate_input(input, logger, name: str):
    """
    Validate the input data and return the validated object.

    :param input: The input data, typically a Strawberry input type which contains a `to_pydantic` method.
    :type input: Any
    :param logger: The `loguru` logger instance to log validation errors.
    :type logger: Logger
    :param name: The name of the input field for error reporting.
    :type name: str
    """
    try:
        return input.to_pydantic()
    except Exception as e:
        logger.exception(f"Input validation error: {e}")
        raise InputValidationError(field=name, issue="Invalid input data")


async def series_positions(info: strawberry.Info, video_models: list) -> dict[str, SeriesPlacement]:
    """
    The series placement of each given video, in one lookup.

    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :param video_models: The videos to place.
    :type video_models: list[VideoModel]
    :return: Placement by video id; a video in no series has no entry.
    :rtype: dict[str, SeriesPlacement]
    """
    seriesService: SeriesService = get_context_value(info, ContextEnum.SERIES_SERVICE)
    return await seriesService.positions_of(video_models)


async def to_video(video_model: VideoModel, info: strawberry.Info) -> Video:
    """
    Present one video document, with its series placement.

    :param video_model: The video to present.
    :type video_model: VideoModel
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :rtype: Video
    """
    seriesService: SeriesService = get_context_value(info, ContextEnum.SERIES_SERVICE)
    positions = await seriesService.positions_of([video_model])
    return Video.from_mongoDB(
        video_model,
        series=positions.get(str(video_model.id)),
    )
