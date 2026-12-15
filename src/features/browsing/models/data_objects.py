from enum import Enum
from collections.abc import Callable
from dataclasses import dataclass, field

from src.platform.storage.file_info import FileInfo

from src.features.catalog.models.video_model import VideoModel


class DirectoryDeletionStrategy(str, Enum):
    #: The videos go, the folder stays listed even though it now holds nothing.
    KeepFolder = "KeepFolder"

    #: The folder stops being listed. It also leaves the storage when nothing else is
    #: inside it; otherwise it is left exactly where it is and only marked as deleted.
    DeleteFolder = "DeleteFolder"


class BatchResultType(str, Enum):
    """How a batch operation ended. Published as-is over GraphQL."""
    Success = "Success"
    PartialSuccess = "PartialSuccess"
    Failure = "Failure"
    AlreadyUpToDate = "AlreadyUpToDate"


@dataclass(slots=True)
class BatchProgress:
    """
    One progress report from a running batch operation.

    Carries either a running commentary (``status`` alone) or a settled outcome
    (``result_type`` plus ``message``); the transport decides how to render each.
    """
    result_type: BatchResultType | None = None
    message: str | None = None
    status: str | None = None

@dataclass(slots=True)
class PendingVideo:
    """A video file seen while walking a directory, awaiting its database document."""
    db_path: str
    fs_path: str
    name: str
    mtime: float
    size: float


@dataclass(slots=True)
class DirectoryEntry:
    """
    A sub-directory in a listing, described by the aggregate of what it contains.

    Has no database document of its own: directories are not tracked in the videos
    collection, they are summarised on the fly from ``DirMetadataService``.
    """
    name: str
    size: float
    last_modify_time: float


@dataclass(slots=True)
class VideoEntry:
    """
    A video file in a listing, paired with whether unfinished background work holds it.

    ``is_locked`` is resolved in bulk for the whole directory rather than per file, so it
    is carried here instead of being looked up again downstream.

    ``relative_dir`` is empty for an ordinary listing, where every row sits in the
    directory being listed. A search descends, so its results carry the sub-directory they
    were found in — without it two same-named results are indistinguishable.
    """
    document: VideoModel
    is_locked: bool
    relative_dir: str = ""


#: What one row of a directory listing can be.
BrowseEntry = DirectoryEntry | VideoEntry

#: Decides whether one video file met during a directory walk belongs in the result.
SearchOperator = Callable[[FileInfo], bool | None]

@dataclass(slots=True)
class DirectorySearchCriteria:
    """
    What a search inside one directory is asking for.

    A blank field is not a filter: the panel sends all three fields every time, and an
    untouched box must not narrow the result set.

    ``name`` and ``author`` arrive as regexes whose metacharacters are already escaped by
    ``SearchKeywordModel`` — the same contract ``CatalogService.search_videos`` works
    under, so the two search surfaces cannot drift apart on what a dot means.
    """
    name: str | None = None
    author: str | None = None
    tags: list[str] = field(default_factory=list)



@dataclass(slots=True, frozen=True)
class DirFlags:
    """
    What a listing needs to know about a directory that its aggregates cannot say.

    Both answers come from the same document, so they are fetched together: asking them
    one at a time would put two queries on every row of a listing.
    """
    user_created: bool = False
    user_deleted: bool = False
