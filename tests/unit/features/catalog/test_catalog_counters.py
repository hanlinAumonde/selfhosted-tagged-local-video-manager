"""
Behaviour specification — catalogue writes leave counters other writers own alone.

``lovedCount`` is moved by ``LibraryService`` with ``$inc``. A whole-document ``save()``
of a copy read before such a write puts the old count back, so the catalogue's writes
that hold a copy across an await write only the fields they change.
"""

import asyncio

import pytest

from src.features.catalog.services.catalog_service import VideoSearchCriteria, VideoSortOption
from src.features.catalog.models.video_model import VideoModel
from src.schema.types.pydantic_types.video_type import UpdateVideoMetadataInputModel

pytestmark = pytest.mark.unit


async def _a_user_loves(video_id) -> None:
    """What LibraryService.set_loved does to the video, landing mid-operation."""
    await VideoModel.get_pymongo_collection().update_one({"_id": video_id}, {"$inc": {"lovedCount": 1}})


class _NoLocks:
    async def locked_paths(self, db_paths) -> set[str]:
        return set()

    async def is_locked(self, db_path: str) -> bool:
        return False


class _LovedWhileCheckingTheLock(_NoLocks):
    """The edit awaits the lock check after reading the video: a love lands right there."""

    def __init__(self, video_id):
        self.video_id = video_id

    async def is_locked(self, db_path: str) -> bool:
        await _a_user_loves(self.video_id)
        return False


async def test_concurrent_views_are_all_counted(catalog_svc_factory, init_db, video_factory):
    """
    Given a video with viewCount 0
    When five views of it are recorded concurrently
    Then the stored viewCount is 5
    """
    video = await video_factory(name="v", viewCount=0)
    svc = catalog_svc_factory(_NoLocks())

    await asyncio.gather(*(svc.record_view(str(video.id)) for _ in range(5)))

    assert (await VideoModel.get(video.id)).viewCount == 5


async def test_metadata_edit_does_not_put_back_a_stale_loved_count(catalog_svc_factory, init_db, video_factory):
    """
    Given a video with lovedCount 0
    And a user loves it while an admin's edit of its name is in flight
    When the edit completes
    Then the stored name is the new one
    And the stored lovedCount is 1
    """
    video = await video_factory(name="old")
    svc = catalog_svc_factory(_LovedWhileCheckingTheLock(video.id))

    await svc.update_metadata(UpdateVideoMetadataInputModel(videoId=str(video.id), name="new", tags=[]))

    stored = await VideoModel.get(video.id)
    assert stored.name == "new"
    assert stored.lovedCount == 1


async def test_duration_backfill_does_not_put_back_a_stale_loved_count(catalog_svc_factory, init_db, video_factory):
    """
    Given a video with no duration yet and lovedCount 0
    And a user loves it while a search is probing its duration
    When the search completes
    Then the stored duration is the probed one
    And the stored lovedCount is 1
    """
    video = await video_factory(name="v", duration=0.0)
    svc = catalog_svc_factory(_NoLocks())

    async def probe_while_loved(*_args, **_kwargs) -> float:
        await _a_user_loves(video.id)
        return 42.0
    svc.ffmpegService.get_video_duration.side_effect = probe_while_loved

    await svc.search_videos(VideoSearchCriteria(page_number=1, page_size=10, sort_by=VideoSortOption.LastUpdate.value))

    stored = await VideoModel.get(video.id)
    assert stored.duration == 42.0
    assert stored.lovedCount == 1
