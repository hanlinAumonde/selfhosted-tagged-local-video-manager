from dataclasses import dataclass, field
from enum import Enum

from beanie import PydanticObjectId

from src.features.catalog.models.video_model import VideoModel


class VideoSortOption(str, Enum):
    """How a result page is ordered. Published over GraphQL as-is."""
    LastUpdate = "LastUpdate"
    MostViewed = "MostViewed"
    MostLoved = "MostLoved"
    Longest = "Longest"


class AuthorSortOption(str, Enum):
    """How a page of authors is ordered. Published over GraphQL as-is."""
    LastUpdate = "LastUpdate"
    Name = "Name"


class SearchField(str, Enum):
    """Which field an autocomplete request is about."""
    Name = "Name"
    Author = "Author"
    Tag = "Tag"


@dataclass(slots=True)
class VideoSearchCriteria:
    """
    What a caller is asking for.

    Page size is decided by the caller rather than here, because it depends on which
    surface is asking — the homepage rails show fewer than the search page.
    """
    page_number: int
    page_size: int
    title_keyword: str | None = None
    author: str | None = None
    tags: list[str] = field(default_factory=list)
    sort_by: str = VideoSortOption.LastUpdate.value


@dataclass(slots=True)
class VideoSearchPage:
    """
    One page of results.

    ``locked_paths`` is resolved once for the whole page rather than per video, so callers
    can mark every row without an extra query each.
    """
    videos: list[VideoModel]
    locked_paths: set[str]
    total_count: int
    page_size: int
    page_number: int


@dataclass(slots=True)
class AuthorSummary:
    """An author as the search lists them: the name, and how many videos carry it."""
    name: str
    video_count: int


@dataclass(slots=True)
class AuthorSearchPage:
    """One page of authors."""
    authors: list[AuthorSummary]
    total_count: int
    page_size: int
    page_number: int


@dataclass(slots=True)
class RelatedTag:
    """A tag to narrow a search with, and how many videos would be left."""
    name: str
    count: int


@dataclass(slots=True)
class RandomPicks:
    """
    One random batch for the homepage. Like ``VideoSearchPage``, ``locked_paths`` covers
    the whole batch in one query.
    """
    videos: list[VideoModel]
    locked_paths: set[str]


@dataclass(frozen=True)
class SeriesPlacement:
    """Where one video sits: its series, and its 1-based position in it."""

    video_id: str
    series_name: str
    order: int


@dataclass(frozen=True)
class SeriesChange:
    """
    What a write did. ``changed`` exists because the order no longer lives on the videos:
    a reorder writes no video document, so a caller counting video writes alone would
    report it as a no-op.
    """

    series_id: PydanticObjectId | None
    changed: bool