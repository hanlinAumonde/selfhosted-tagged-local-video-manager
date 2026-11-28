"""
Behaviour specification — ``LibraryService.forget``: deleted videos leave no loved marks
or history behind, whoever they belonged to.
"""

import pytest

from tests.unit.features.library.conftest import ALICE, BOB

pytestmark = pytest.mark.unit


async def test_forget_removes_loved_and_history_rows_of_the_given_videos_only(
    library, video_factory, loved_rows, history_rows, add_history
):
    """
    Given video A loved by two users and in one user's history,
      video B only in a user's history,
      video C loved by nobody and in nobody's history,
      and video D, kept, loved and viewed by a user
    When A, B and C are forgotten
    Then no loved or history row refers to A, B or C
    And D's loved and history rows remain
    """
    a, b, c, d = [await video_factory(name=n) for n in ("a", "b", "c", "d")]
    await library.set_loved(ALICE, str(a.id), True)
    await library.set_loved(BOB, str(a.id), True)
    await add_history(ALICE, a.id, 100.0)
    await add_history(BOB, b.id, 100.0)
    await library.set_loved(ALICE, str(d.id), True)
    await add_history(ALICE, d.id, 100.0)

    await library.forget([str(a.id), str(b.id), str(c.id)])

    assert await loved_rows() == {(ALICE, str(d.id))}
    assert set(await history_rows()) == {(ALICE, str(d.id))}


async def test_forget_with_no_videos_changes_nothing(
    library, video_factory, loved_rows, history_rows, add_history
):
    """
    Given loved and history rows for some videos
    When forget is called with an empty list
    Then every row remains
    """
    video = await video_factory(name="v")
    await library.set_loved(ALICE, str(video.id), True)
    await add_history(BOB, video.id, 100.0)

    await library.forget([])

    assert await loved_rows() == {(ALICE, str(video.id))}
    assert set(await history_rows()) == {(BOB, str(video.id))}
