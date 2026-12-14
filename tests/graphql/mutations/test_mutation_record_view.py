"""Tests for the ``recordVideoView`` mutation."""

from bson import ObjectId
import pytest

from src.context import ContextEnum
from src.features.accounts.models.user_model import Role
from src.features.catalog.models.video_model import VideoModel
from src.features.library.models.view_history_model import ViewHistoryModel
from tests.graphql.conftest import DEFAULT_ADMIN_ID
from tests.graphql.helpers import (
    RECORD_VIDEO_VIEW,
    assert_error_contains,
    assert_no_errors,
)


pytestmark = pytest.mark.mutation

USER_ID = "b1b1b1b1b1b1b1b1b1b1b1b1"


async def _history() -> set[tuple[str, str]]:
    return {(str(r.user_id), str(r.video_id)) for r in await ViewHistoryModel.find_all().to_list()}


async def test_record_video_view_increments_count(execute_gql, video_factory):
    video = await video_factory(name="v", viewCount=2)

    result = await execute_gql(RECORD_VIDEO_VIEW, {"videoId": str(video.id)})

    assert_no_errors(result)
    payload = result.data["recordVideoView"]
    assert payload["success"] is True
    assert payload["video"]["viewCount"] == 3
    assert (await VideoModel.get(video.id)).viewCount == 3


async def test_record_video_view_starts_from_zero(execute_gql, video_factory):
    video = await video_factory(name="v", viewCount=None)

    result = await execute_gql(RECORD_VIDEO_VIEW, {"videoId": str(video.id)})

    assert_no_errors(result)
    assert result.data["recordVideoView"]["video"]["viewCount"] == 1


async def test_record_video_view_writes_the_requesters_history(
    graphql_context, request_auth_for, session_store, execute_gql, video_factory
):
    """
    Given a video, and a request from a plain user
    When the user records a view of it
    Then the user's history holds the video, and nobody else's does
    """
    video = await video_factory(name="v")
    token = await session_store.create(USER_ID, Role.USER, remember=False)
    graphql_context[ContextEnum.REQUEST_AUTH] = request_auth_for(token)

    result = await execute_gql(RECORD_VIDEO_VIEW, {"videoId": str(video.id)})

    assert_no_errors(result)
    assert await _history() == {(USER_ID, str(video.id))}


async def test_record_video_view_not_found_writes_no_history(execute_gql, init_db):
    missing = str(ObjectId())
    result = await execute_gql(RECORD_VIDEO_VIEW, {"videoId": missing})
    assert_error_contains(result, missing)
    assert await _history() == set()


async def test_record_video_view_invalid_id(execute_gql, init_db):
    result = await execute_gql(RECORD_VIDEO_VIEW, {"videoId": "not-an-oid"})
    assert_error_contains(result, "record_video_view")


async def test_record_video_view_missing_argument(execute_gql, init_db):
    result = await execute_gql(RECORD_VIDEO_VIEW, {})
    assert_error_contains(result, "videoId")


async def test_the_admin_view_is_recorded_under_the_admin(execute_gql, video_factory):
    """
    Given a video, and the default admin request
    When the admin records a view
    Then the history row is the admin's
    """
    video = await video_factory(name="v")

    await execute_gql(RECORD_VIDEO_VIEW, {"videoId": str(video.id)})

    assert await _history() == {(DEFAULT_ADMIN_ID, str(video.id))}
