from typing import Optional
from beanie import Document, Indexed, PydanticObjectId, before_event, Insert, Replace
import pymongo

from src.config import get_settings
from src.constants.catalog import UNKNOWN_AUTHOR

class VideoModel(Document):
    category: str
    path: Indexed(str, pymongo.ASCENDING, unique=True)  # type: ignore
    isDir: bool
    lastModifyTime: Indexed(float, pymongo.DESCENDING)  # type: ignore
    name: str
    size: float
    tags: list[str]

    author: Optional[str] = UNKNOWN_AUTHOR
    introduction: Optional[str] = ""
    viewCount: Optional[int] = 0
    # How many users loved it. Moved only by LibraryService with $inc, so writes here
    # that hold a copy across an await must $set the fields they change, not save().
    lovedCount: int = 0
    thumbnail: Optional[str] = None
    duration: Optional[float] = 0.0

    # Back-reference to SeriesModel, kept by SeriesService alone; the series' videoIds
    # remain the source of truth for membership and order.
    seriesId: Optional[PydanticObjectId] = None

    @before_event(Insert, Replace)
    def validate_category(self):
        valid = get_settings().get_valid_categories()
        if self.category not in valid:
            raise ValueError(f"Invalid category '{self.category}'. Must be one of {valid}")

    class Settings:
        name = "videos"
        indexes = [
            [("category", pymongo.ASCENDING)],
            [("tags", pymongo.ASCENDING)],
            [("viewCount", pymongo.DESCENDING)],
            [("author", pymongo.ASCENDING)],
            # Most Viewed: view count, then newest on disk
            [("viewCount", pymongo.DESCENDING), ("lastModifyTime", pymongo.DESCENDING)],
            # Most Loved: love count, then newest on disk
            [("lovedCount", pymongo.DESCENDING), ("lastModifyTime", pymongo.DESCENDING)],
            [("duration", pymongo.DESCENDING)],
            [("seriesId", pymongo.ASCENDING)],
        ]
