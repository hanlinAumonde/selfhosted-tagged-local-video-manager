from dataclasses import dataclass

from src.features.catalog.models.video_model import VideoModel


@dataclass
class LibraryPage:
    """One page of a user's loved list or history, newest first."""

    videos: list[VideoModel]
    total_count: int
    page_number: int
    page_size: int