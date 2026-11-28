from typing import Optional
import strawberry

from src.features.catalog.series_service import SeriesPlacement
from src.features.catalog.video_model import VideoModel
from src.features.catalog.video_tag_model import VideoTagModel
from src.schema.types.pydantic_types.batch_operation_type import SeriesOrderEntryInputModel
from src.schema.types.pydantic_types.video_type import (
    SeriesFieldInputModel,
    UpdateVideoMetadataInputModel,
)

@strawberry.type
class VideoTag:
    name: str
    count: int

@strawberry.type
class Video:
    id: strawberry.ID
    isDir: bool
    viewCount: int
    lastModifyTime: float
    name: str
    introduction: str
    author: str
    # Whether the requesting user loved it; lovedCount is how many users did.
    loved: bool
    lovedCount: int
    size: float
    tags: list[VideoTag]
    duration: float

    # if None use default thumbnail in public/static/default_thumbnail.jpg
    thumbnail: Optional[str] = None

    seriesName: Optional[str] = None
    seriesOrder: Optional[int] = None

    # True while a migration task holds this file. The frontend disables every action on
    # a locked video; the backend enforces the same rule in its mutations.
    isLocked: bool = False

    # Where this row was found, relative to the directory that was asked about. Null for
    # an ordinary listing, whose rows are all in that directory; set for a search result,
    # which may come from any depth below it.
    relativePath: Optional[str] = None

    @classmethod
    async def from_mongoDB(
        cls,
        videoModel: VideoModel,
        getTagsCount: bool = False,
        isLocked: bool = False,
        relativePath: Optional[str] = None,
        series: Optional[SeriesPlacement] = None,
        loved: bool = False,
    ) -> "Video":
        """
        Convert a VideoModel instance from MongoDB to a Video GraphQL type.

        :param videoModel: The source document.
        :type videoModel: VideoModel
        :param getTagsCount: Whether to look up reference counts for the video's tags.
        :type getTagsCount: bool
        :param isLocked: Whether a migration task currently holds this file. Passed in
            rather than queried here, so a list of videos costs one lookup instead of N —
            see ``find_locked_paths``.
        :type isLocked: bool
        :param relativePath: The sub-directory this row was found in, relative to the
            directory that was asked about. Only a search has one.
        :type relativePath: Optional[str]
        :param series: Where the video sits in its series. Passed in for the same reason
            as ``isLocked``: the database stores only a ``seriesId``, and a list of videos
            should resolve all their positions with one lookup — see ``positions_of``.
        :type series: Optional[SeriesPlacement]
        :param loved: Whether the requesting user loved it. Passed in for the same reason
            as ``isLocked`` — see ``LibraryService.loved_among``.
        :type loved: bool
        :return: The GraphQL representation.
        :rtype: Video
        """
        tag_names = videoModel.tags or []

        if tag_names and getTagsCount:
            tag_models = await VideoTagModel.find({"name": {"$in": tag_names}}).to_list()
            tag_dict = {tag.name: tag.tag_count for tag in tag_models}
        else:
            tag_dict = {}

        return cls(
            id=str(videoModel.id),
            isDir=videoModel.isDir,
            viewCount=videoModel.viewCount or 0,
            lastModifyTime=videoModel.lastModifyTime,
            name=videoModel.name,
            introduction=videoModel.introduction or "",
            author=videoModel.author or "Unknown",
            loved=loved,
            lovedCount=videoModel.lovedCount,
            size=int(videoModel.size),
            tags=[
                VideoTag(name=tag_name, count=tag_dict.get(tag_name, 0))
                for tag_name in tag_names
            ],
            thumbnail=videoModel.thumbnail,
            duration=videoModel.duration or 0.0,
            seriesName=series.series_name if series else None,
            seriesOrder=series.order if series else None,
            isLocked=isLocked,
            relativePath=relativePath,
        )
    
    @classmethod
    def create_new(cls, id: strawberry.ID, name: str, isDir: bool, lastModifyTime: float, size: float, duration: float = 0.0) -> "Video":
        """
        Create a Video that has no record of its own, such as a directory row, with every
        metadata field at its default.

        :param id: The id to publish; a directory has none in the database.
        :type id: strawberry.ID
        :param name: The name shown for the row.
        :type name: str
        :param isDir: Whether the row is a directory.
        :type isDir: bool
        :param lastModifyTime: Modification time, in seconds since the epoch.
        :type lastModifyTime: float
        :param size: Size in bytes.
        :type size: float
        :param duration: Duration in seconds.
        :type duration: float
        :rtype: Video
        """
        return cls(
            id=id,
            isDir=isDir,
            viewCount=0,
            lastModifyTime=lastModifyTime,
            name=name,
            introduction="",
            author="Unknown",
            loved=False,
            lovedCount=0,
            size=size,
            tags=[],
            thumbnail=None,
            duration=duration,
            seriesName=None,
            seriesOrder=None,
        )


@strawberry.type
class VideoLovedResult:
    id: strawberry.ID
    loved: bool
    lovedCount: int


@strawberry.experimental.pydantic.input(model=SeriesOrderEntryInputModel)
class SeriesOrderEntryInput:
    videoId: strawberry.auto
    order: strawberry.auto


@strawberry.experimental.pydantic.input(model=SeriesFieldInputModel)
class SeriesFieldInput:
    name: strawberry.auto
    clear: strawberry.auto
    orders: list[SeriesOrderEntryInput] = strawberry.field(default_factory=list)


@strawberry.experimental.pydantic.input(model=UpdateVideoMetadataInputModel)
class UpdateVideoMetadataInput:
    videoId: strawberry.auto
    name: strawberry.auto
    introduction: strawberry.auto
    author: strawberry.auto
    tags: strawberry.auto
    series: Optional[SeriesFieldInput] = None