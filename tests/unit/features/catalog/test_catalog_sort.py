"""
Behaviour specification — the global sort options.

The catalogue orders by ``lastModifyTime`` as its fallback for any unrecognised sort
value, and ``LastUpdate`` asks for that order explicitly. What a user loved or watched
recently is personal and lives on the profile pages, so the global sorts are only
newest on disk, most viewed and longest.
"""

import pytest

from src.features.catalog.catalog_service import VideoSearchCriteria, VideoSortOption

pytestmark = pytest.mark.unit


class _NoLocks:
    """A lock registry that never reports a lock; sorting does not depend on lock state."""

    async def locked_paths(self, db_paths) -> set[str]:
        return set()

    async def is_locked(self, db_path: str) -> bool:
        return False


def _criteria(**kwargs) -> VideoSearchCriteria:
    return VideoSearchCriteria(page_number=1, page_size=10, **kwargs)


# -----------------------------------------------------------------------
# ---------------------- Ordering by file mtime --------------------------
# -----------------------------------------------------------------------

async def test_last_update_sort_orders_by_last_modify_time_descending(
    catalog_svc_factory, init_db, video_factory,
):
    await video_factory(name="oldest_on_disk", lastModifyTime=100.0)
    await video_factory(name="newest_on_disk", lastModifyTime=300.0)
    await video_factory(name="middle_on_disk", lastModifyTime=200.0)
    svc = catalog_svc_factory(_NoLocks())

    page = await svc.search_videos(_criteria(sort_by=VideoSortOption.LastUpdate.value))

    assert [v.name for v in page.videos] == [
        "newest_on_disk", "middle_on_disk", "oldest_on_disk",
    ]


async def test_most_viewed_breaks_ties_by_newest_on_disk(
    catalog_svc_factory, init_db, video_factory,
):
    """
    Given two videos viewed 5 times, one modified at 100 and one at 300, and one viewed 9 times
    When the catalogue is sorted by MostViewed
    Then the 9-view video leads, then the tie in newest-on-disk order
    """
    await video_factory(name="tie_older", viewCount=5, lastModifyTime=100.0)
    await video_factory(name="tie_newer", viewCount=5, lastModifyTime=300.0)
    await video_factory(name="top", viewCount=9, lastModifyTime=50.0)
    svc = catalog_svc_factory(_NoLocks())

    page = await svc.search_videos(_criteria(sort_by=VideoSortOption.MostViewed.value))

    assert [v.name for v in page.videos] == ["top", "tie_newer", "tie_older"]
