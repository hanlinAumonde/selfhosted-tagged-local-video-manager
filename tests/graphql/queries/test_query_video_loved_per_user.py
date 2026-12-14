"""
``Video.loved`` is whether the requesting user loved the video; ``lovedCount`` is how
many users did. Every surface that returns a Video resolves both the same way.

``loved`` is looked up only when a query asks for it, and then once for the whole
response, however many videos it holds.
"""

from unittest.mock import patch

import pytest

from src.context import ContextEnum
from src.features.accounts.models.user_model import Role
from src.features.browsing.services.browse_file_service import VideoEntry
from tests.graphql.conftest import DEFAULT_ADMIN_ID
from tests.graphql.helpers import (
    BROWSE_DIRECTORY,
    BROWSE_DIRECTORY_WITHOUT_LOVED,
    GET_SERIES_VIDEOS,
    GET_VIDEO_BY_ID,
    SEARCH_VIDEOS,
    UPDATE_VIDEO_METADATA,
    assert_no_errors,
    make_relative_path_input,
    make_search_input,
    make_update_input,
)

pytestmark = pytest.mark.query

USER_ID = "b1b1b1b1b1b1b1b1b1b1b1b1"


@pytest.fixture
def love(real_library_service):
    async def _love(user_id: str, video) -> None:
        await real_library_service.set_loved(user_id, str(video.id), True)
    return _love


async def test_search_results_mark_only_what_the_requester_loved(execute_gql, video_factory, love):
    """
    Given two videos, the first loved by the admin, the second only by another user
    When the admin runs SearchVideos
    Then the first is loved: true, the second loved: false
    And both report lovedCount 1
    """
    mine = await video_factory(name="mine", lastModifyTime=200.0)
    theirs = await video_factory(name="theirs", lastModifyTime=100.0)
    await love(DEFAULT_ADMIN_ID, mine)
    await love(USER_ID, theirs)

    result = await execute_gql(SEARCH_VIDEOS, {"input": make_search_input(sortBy="LastUpdate")})

    assert_no_errors(result)
    videos = result.data["SearchVideos"]["videos"]
    assert [(v["name"], v["loved"], v["lovedCount"]) for v in videos] == [
        ("mine", True, 1), ("theirs", False, 1),
    ]


async def test_the_same_video_reads_differently_for_two_users(
    graphql_context, request_auth_for, session_store, execute_gql, video_factory, love
):
    """
    Given a video loved by the admin only
    When a plain user fetches it with getVideoById
    Then it is loved: false with lovedCount 1
    """
    video = await video_factory(name="v")
    await love(DEFAULT_ADMIN_ID, video)
    token = await session_store.create(USER_ID, Role.USER, remember=False)
    graphql_context[ContextEnum.REQUEST_AUTH] = request_auth_for(token)

    result = await execute_gql(GET_VIDEO_BY_ID, {"videoId": str(video.id)})

    assert_no_errors(result)
    assert (result.data["getVideoById"]["loved"], result.data["getVideoById"]["lovedCount"]) == (False, 1)


async def test_series_videos_carry_the_requesters_loved_marks(execute_gql, video_factory, series_factory, love):
    """
    Given a series of two videos, the second loved by the admin
    When the admin runs getSeriesVideos
    Then only the second is loved: true
    """
    first = await video_factory(name="first")
    second = await video_factory(name="second")
    await series_factory("Show", first, second)
    await love(DEFAULT_ADMIN_ID, second)

    result = await execute_gql(GET_SERIES_VIDEOS, {"name": "Show"})

    assert_no_errors(result)
    assert [(v["name"], v["loved"]) for v in result.data["getSeriesVideos"]] == [
        ("first", False), ("second", True),
    ]


async def test_directory_listing_carries_the_requesters_loved_marks(
    execute_gql, video_factory, mock_browse_file_service, love
):
    """
    Given a directory listing two videos, one loved by the admin
    When the admin runs browseDirectory
    Then only that video's node is loved: true
    """
    loved = await video_factory(name="loved")
    plain = await video_factory(name="plain")
    await love(DEFAULT_ADMIN_ID, loved)
    mock_browse_file_service.get_node_list_in_directory.return_value = [
        VideoEntry(document=loved, is_locked=False), VideoEntry(document=plain, is_locked=False),
    ]

    result = await execute_gql(BROWSE_DIRECTORY, {"input": make_relative_path_input("Test-category/Test-resource")})

    assert_no_errors(result)
    assert [(n["node"]["name"], n["node"]["loved"]) for n in result.data["browseDirectory"]] == [
        ("loved", True), ("plain", False),
    ]


async def test_an_edit_result_keeps_the_editors_loved_mark(execute_gql, video_factory, love):
    """
    Given a video loved by the admin
    When the admin edits its name with updateVideoMetadata
    Then the returned video is still loved: true
    """
    video = await video_factory(name="old")
    await love(DEFAULT_ADMIN_ID, video)

    result = await execute_gql(UPDATE_VIDEO_METADATA, {"input": make_update_input(str(video.id), name="new")})

    assert_no_errors(result)
    assert result.data["updateVideoMetadata"]["video"]["loved"] is True


async def test_a_listing_that_does_not_ask_for_loved_never_looks_it_up(
    execute_gql, video_factory, mock_browse_file_service, real_library_service
):
    """
    Given a directory listing two videos
    When the admin runs browseDirectory without asking for loved
    Then the listing is returned
    And no loved mark is looked up
    """
    first = await video_factory(name="first")
    second = await video_factory(name="second")
    mock_browse_file_service.get_node_list_in_directory.return_value = [
        VideoEntry(document=first, is_locked=False), VideoEntry(document=second, is_locked=False),
    ]

    with patch.object(real_library_service, "loved_among", wraps=real_library_service.loved_among) as lookup:
        result = await execute_gql(
            BROWSE_DIRECTORY_WITHOUT_LOVED, {"input": make_relative_path_input("Test-category/Test-resource")}
        )

    assert_no_errors(result)
    assert [n["node"]["name"] for n in result.data["browseDirectory"]] == ["first", "second"]
    lookup.assert_not_called()


async def test_a_listing_that_asks_for_loved_looks_up_every_mark_at_once(
    execute_gql, video_factory, love, real_library_service
):
    """
    Given three videos, the middle one loved by the admin
    When the admin runs SearchVideos asking for loved
    Then only the middle one is loved: true
    And the marks of all three were looked up together, once
    """
    videos = [await video_factory(name=n, lastModifyTime=t) for n, t in (("a", 300.0), ("b", 200.0), ("c", 100.0))]
    await love(DEFAULT_ADMIN_ID, videos[1])

    with patch.object(real_library_service, "loved_among", wraps=real_library_service.loved_among) as lookup:
        result = await execute_gql(SEARCH_VIDEOS, {"input": make_search_input(sortBy="LastUpdate")})

    assert_no_errors(result)
    assert [(v["name"], v["loved"]) for v in result.data["SearchVideos"]["videos"]] == [
        ("a", False), ("b", True), ("c", False),
    ]
    lookup.assert_called_once()
    _user_id, ids = lookup.call_args.args
    assert sorted(ids) == sorted(str(v.id) for v in videos)
