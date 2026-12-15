"""
Behaviour specification — a user's own pages (``LibraryService.loved_page`` / ``history_page``).

Newest first, paged by skip + limit over the user's rows. A row whose video document is
gone is skipped rather than failing the page.
"""

import pytest
from beanie import PydanticObjectId

from src.features.catalog.models.video_model import VideoModel
from tests.unit.features.library.conftest import ALICE, BOB

pytestmark = pytest.mark.unit


def names(page) -> list[str]:
    return [v.name for v in page.videos]


class TestLovedPage:
    async def test_lists_the_users_loved_videos_newest_first(self, library, video_factory, add_loved):
        """
        Given alice loved videos a, b, c at times 100, 300, 200
        When her first loved page of size 20 is read
        Then it lists b, c, a
        And the total count is 3, the page number 1, the page size 20
        """
        a, b, c = [await video_factory(name=n) for n in ("a", "b", "c")]
        await add_loved(ALICE, a.id, 100.0)
        await add_loved(ALICE, b.id, 300.0)
        await add_loved(ALICE, c.id, 200.0)

        page = await library.loved_page(ALICE, page_number=1, page_size=20)

        assert names(page) == ["b", "c", "a"]
        assert (page.total_count, page.page_number, page.page_size) == (3, 1, 20)

    async def test_a_later_page_holds_the_rest_and_one_past_the_end_is_empty(
        self, library, video_factory, add_loved
    ):
        """
        Given alice loved 5 videos at distinct times
        When pages 2 and 4 of size 2 are read
        Then page 2 holds the 3rd and 4th newest
        And page 4 holds nothing but still reports a total of 5
        """
        videos = [await video_factory(name=f"v{i}") for i in range(5)]
        for i, v in enumerate(videos):
            await add_loved(ALICE, v.id, 100.0 + i)

        second = await library.loved_page(ALICE, page_number=2, page_size=2)
        beyond = await library.loved_page(ALICE, page_number=4, page_size=2)

        assert names(second) == ["v2", "v1"]
        assert (beyond.videos, beyond.total_count) == ([], 5)

    async def test_only_the_users_own_marks_are_listed(self, library, video_factory, add_loved):
        """
        Given alice loved a, and bob loved a and b
        When alice's loved page is read
        Then it lists only a, with a total of 1
        """
        a, b = [await video_factory(name=n) for n in ("a", "b")]
        await add_loved(ALICE, a.id, 100.0)
        await add_loved(BOB, a.id, 100.0)
        await add_loved(BOB, b.id, 200.0)

        page = await library.loved_page(ALICE, page_number=1, page_size=20)

        assert (names(page), page.total_count) == (["a"], 1)

    async def test_a_mark_whose_video_is_gone_is_skipped(self, library, video_factory, add_loved):
        """
        Given alice loved a, b and c, and b's video document was deleted behind the library's back
        When her loved page is read
        Then it lists c and a, in order, without failing
        """
        a, b, c = [await video_factory(name=n) for n in ("a", "b", "c")]
        await add_loved(ALICE, a.id, 100.0)
        await add_loved(ALICE, b.id, 200.0)
        await add_loved(ALICE, c.id, 300.0)
        await VideoModel.find_one({"_id": PydanticObjectId(b.id)}).delete()

        page = await library.loved_page(ALICE, page_number=1, page_size=20)

        assert names(page) == ["c", "a"]


class TestHistoryPage:
    async def test_lists_the_users_history_most_recently_viewed_first(
        self, library, video_factory, add_history
    ):
        """
        Given alice viewed a, b, c at times 300, 100, 200, and bob viewed b
        When her first history page is read
        Then it lists a, c, b with a total of 3
        """
        a, b, c = [await video_factory(name=n) for n in ("a", "b", "c")]
        await add_history(ALICE, a.id, 300.0)
        await add_history(ALICE, b.id, 100.0)
        await add_history(ALICE, c.id, 200.0)
        await add_history(BOB, b.id, 900.0)

        page = await library.history_page(ALICE, page_number=1, page_size=20)

        assert (names(page), page.total_count) == (["a", "c", "b"], 3)

    async def test_watching_again_moves_a_video_to_the_top(self, library, video_factory, add_history):
        """
        Given alice viewed a at 100 and b at 200
        When her view of a is recorded now
        Then her history page lists a before b
        """
        a, b = [await video_factory(name=n) for n in ("a", "b")]
        await add_history(ALICE, a.id, 100.0)
        await add_history(ALICE, b.id, 200.0)

        await library.record_view(ALICE, str(a.id))

        assert names(await library.history_page(ALICE, page_number=1, page_size=20)) == ["a", "b"]

    async def test_a_view_whose_video_is_gone_is_skipped(self, library, video_factory, add_history):
        """
        Given alice viewed a and b, and a's video document was deleted behind the library's back
        When her history page is read
        Then it lists only b
        """
        a, b = [await video_factory(name=n) for n in ("a", "b")]
        await add_history(ALICE, a.id, 100.0)
        await add_history(ALICE, b.id, 200.0)
        await VideoModel.find_one({"_id": PydanticObjectId(a.id)}).delete()

        page = await library.history_page(ALICE, page_number=1, page_size=20)

        assert names(page) == ["b"]
