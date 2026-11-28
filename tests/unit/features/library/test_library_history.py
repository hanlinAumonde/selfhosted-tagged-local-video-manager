"""
Behaviour specification — view history (``LibraryService.record_view``).

One ``view_history`` row per (user, video): watching again only refreshes ``viewed_at``.
Beyond ``view_history_limit`` rows a user's oldest views are dropped.
"""

import time

import pytest

from tests.unit.features.library.conftest import ALICE, BOB

pytestmark = pytest.mark.unit


async def test_recording_a_view_adds_the_video_to_that_users_history(library, video_factory, history_rows):
    """
    Given a user with no history
    When the user's view of a video is recorded
    Then the user has one history row for it, stamped with the current time
    """
    video = await video_factory(name="v")
    before = time.time()

    await library.record_view(ALICE, str(video.id))

    rows = await history_rows()
    assert list(rows) == [(ALICE, str(video.id))]
    assert before <= rows[(ALICE, str(video.id))] <= time.time()


async def test_watching_again_refreshes_the_time_without_a_second_row(
    library, video_factory, history_rows, add_history
):
    """
    Given a user whose history has a video viewed at an old time
    When the user's view of it is recorded again
    Then there is still one row for that video
    And its viewed_at moved forward
    """
    video = await video_factory(name="v")
    await add_history(ALICE, video.id, 100.0)

    await library.record_view(ALICE, str(video.id))

    rows = await history_rows()
    assert list(rows) == [(ALICE, str(video.id))]
    assert rows[(ALICE, str(video.id))] > 100.0


async def test_history_beyond_the_limit_drops_the_oldest_views(
    library_with_limit, video_factory, history_rows, add_history
):
    """
    Given a limit of 3 and a user who already viewed 3 videos at different times
    When the user views a 4th video
    Then the user has 3 rows
    And the one viewed longest ago is gone
    """
    oldest, middle, newer, fresh = [await video_factory(name=n) for n in ("oldest", "middle", "newer", "fresh")]
    await add_history(ALICE, middle.id, 200.0)
    await add_history(ALICE, oldest.id, 100.0)
    await add_history(ALICE, newer.id, 300.0)

    await library_with_limit(3).record_view(ALICE, str(fresh.id))

    assert {vid for _, vid in await history_rows()} == {str(middle.id), str(newer.id), str(fresh.id)}


async def test_trimming_one_users_history_leaves_other_users_alone(
    library_with_limit, video_factory, history_rows, add_history
):
    """
    Given a limit of 2, and another user who already has 2 history rows
    When a user views a 3rd video in their own history
    Then the other user's 2 rows are untouched
    """
    a, b, c = [await video_factory(name=n) for n in ("a", "b", "c")]
    await add_history(BOB, a.id, 100.0)
    await add_history(BOB, b.id, 200.0)
    await add_history(ALICE, a.id, 100.0)
    await add_history(ALICE, b.id, 200.0)

    await library_with_limit(2).record_view(ALICE, str(c.id))

    rows = await history_rows()
    assert {vid for uid, vid in rows if uid == BOB} == {str(a.id), str(b.id)}
    assert {vid for uid, vid in rows if uid == ALICE} == {str(b.id), str(c.id)}
