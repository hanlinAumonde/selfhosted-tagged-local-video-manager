"""
Behaviour specification — per-user loved marks (``LibraryService.set_loved`` / ``loved_among``).

A loved mark is one ``user_loved`` row per (user, video). ``VideoModel.lovedCount`` moves
only when a row is really inserted or really deleted, so repeated clicks never miscount.
"""

from bson import ObjectId
import pytest

from src.errors import VideoNotFoundError
from src.features.catalog.models.video_model import VideoModel
from tests.unit.features.library.conftest import ALICE, BOB

pytestmark = pytest.mark.unit


async def _loved_count(video) -> int:
    return (await VideoModel.get(video.id)).lovedCount


async def test_loving_a_video_records_it_for_that_user_and_counts_it_once(library, video_factory, loved_rows):
    """
    Given a video nobody has loved
    When a user loves it
    Then that user has a loved row for the video
    And the video's lovedCount is 1
    """
    video = await video_factory(name="v")

    await library.set_loved(ALICE, str(video.id), True)

    assert await loved_rows() == {(ALICE, str(video.id))}
    assert await _loved_count(video) == 1


async def test_loving_a_video_twice_does_not_count_it_twice(library, video_factory, loved_rows):
    """
    Given a video the user has already loved
    When the user loves it again
    Then there is still one loved row for that user and video
    And the video's lovedCount stays 1
    """
    video = await video_factory(name="v")
    await library.set_loved(ALICE, str(video.id), True)

    await library.set_loved(ALICE, str(video.id), True)

    assert await loved_rows() == {(ALICE, str(video.id))}
    assert await _loved_count(video) == 1


async def test_two_users_loving_the_same_video_both_count(library, video_factory):
    """
    Given a video loved by one user
    When a second user loves it
    Then the video's lovedCount is 2
    """
    video = await video_factory(name="v")
    await library.set_loved(ALICE, str(video.id), True)

    await library.set_loved(BOB, str(video.id), True)

    assert await _loved_count(video) == 2


async def test_unloving_removes_only_that_users_mark(library, video_factory, loved_rows):
    """
    Given a video loved by two users
    When one of them unloves it
    Then only the other user's row remains
    And the video's lovedCount is 1
    """
    video = await video_factory(name="v")
    await library.set_loved(ALICE, str(video.id), True)
    await library.set_loved(BOB, str(video.id), True)

    await library.set_loved(ALICE, str(video.id), False)

    assert await loved_rows() == {(BOB, str(video.id))}
    assert await _loved_count(video) == 1


async def test_unloving_a_video_never_loved_leaves_the_count_alone(library, video_factory):
    """
    Given a video loved by someone else, lovedCount 1
    When a user who never loved it unloves it
    Then the video's lovedCount stays 1
    """
    video = await video_factory(name="v")
    await library.set_loved(BOB, str(video.id), True)

    await library.set_loved(ALICE, str(video.id), False)

    assert await _loved_count(video) == 1


async def test_set_loved_returns_the_new_loved_count(library, video_factory):
    """
    Given a video loved by one other user
    When a user loves it
    Then set_loved returns 2, the count now stored
    """
    video = await video_factory(name="v")
    await library.set_loved(BOB, str(video.id), True)

    assert await library.set_loved(ALICE, str(video.id), True) == 2


async def test_loving_an_unknown_video_is_refused_and_writes_nothing(library, loved_rows):
    """
    Given no video with the given id
    When a user loves it
    Then VideoNotFoundError is raised
    And no loved row was written
    """
    with pytest.raises(VideoNotFoundError):
        await library.set_loved(ALICE, str(ObjectId()), True)

    assert await loved_rows() == set()


async def test_loved_among_returns_the_subset_this_user_loved(library, video_factory):
    """
    Given three videos: one loved by the user, one loved only by another user, one by nobody
    When loved_among is asked about all three for the user
    Then only the first video's id is returned
    """
    mine = await video_factory(name="mine")
    theirs = await video_factory(name="theirs")
    nobodys = await video_factory(name="nobodys")
    await library.set_loved(ALICE, str(mine.id), True)
    await library.set_loved(BOB, str(theirs.id), True)

    loved = await library.loved_among(ALICE, [str(v.id) for v in (mine, theirs, nobodys)])

    assert loved == {str(mine.id)}


async def test_loved_among_with_no_videos_returns_empty(library, video_factory):
    """
    Given a user who loved some videos
    When loved_among is asked about an empty list
    Then it returns an empty set
    """
    video = await video_factory(name="v")
    await library.set_loved(ALICE, str(video.id), True)

    assert await library.loved_among(ALICE, []) == set()
