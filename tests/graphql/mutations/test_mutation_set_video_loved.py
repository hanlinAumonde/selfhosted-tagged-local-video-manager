"""Tests for the ``setVideoLoved`` mutation: a user's own loved mark."""

from bson import ObjectId
import pytest

from src.context import ContextEnum
from src.features.accounts.models.user_model import Role
from src.features.library.models.user_loved_model import UserLovedModel
from tests.graphql.conftest import DEFAULT_ADMIN_ID
from tests.graphql.helpers import SET_VIDEO_LOVED, assert_error_contains, assert_no_errors

pytestmark = pytest.mark.mutation

USER_ID = "b1b1b1b1b1b1b1b1b1b1b1b1"
OTHER_ID = "c2c2c2c2c2c2c2c2c2c2c2c2"


@pytest.fixture
async def as_user(graphql_context, request_auth_for, session_store):
    token = await session_store.create(USER_ID, Role.USER, remember=False)
    graphql_context[ContextEnum.REQUEST_AUTH] = request_auth_for(token)


async def test_a_plain_user_can_love_a_video(as_user, execute_gql, video_factory):
    """
    Given a video nobody loved, and a request from a plain user
    When the user calls setVideoLoved(loved: true)
    Then the result is { id, loved: true, lovedCount: 1 }
    """
    video = await video_factory(name="v")

    result = await execute_gql(SET_VIDEO_LOVED, {"videoId": str(video.id), "loved": True})

    assert_no_errors(result)
    assert result.data["setVideoLoved"] == {"id": str(video.id), "loved": True, "lovedCount": 1}


async def test_unloving_returns_the_lowered_count(execute_gql, video_factory, real_library_service):
    """
    Given a video loved by the requesting user and one other user
    When the user calls setVideoLoved(loved: false)
    Then the result is { loved: false, lovedCount: 1 }
    """
    video = await video_factory(name="v")
    await real_library_service.set_loved(DEFAULT_ADMIN_ID, str(video.id), True)
    await real_library_service.set_loved(OTHER_ID, str(video.id), True)

    result = await execute_gql(SET_VIDEO_LOVED, {"videoId": str(video.id), "loved": False})

    assert_no_errors(result)
    assert result.data["setVideoLoved"] == {"id": str(video.id), "loved": False, "lovedCount": 1}


async def test_loving_an_unknown_video_is_an_error(execute_gql, init_db):
    """
    Given no video with the given id
    When setVideoLoved is called for it
    Then the response carries an error naming the id
    """
    missing = str(ObjectId())

    result = await execute_gql(SET_VIDEO_LOVED, {"videoId": missing, "loved": True})

    assert_error_contains(result, missing)


async def test_an_anonymous_request_cannot_love(graphql_context, request_auth_for, execute_gql, video_factory):
    """
    Given an anonymous request
    When setVideoLoved is called
    Then the error code is UNAUTHENTICATED
    And no loved row was written
    """
    graphql_context[ContextEnum.REQUEST_AUTH] = request_auth_for(None)
    video = await video_factory(name="v")

    result = await execute_gql(SET_VIDEO_LOVED, {"videoId": str(video.id), "loved": True})

    assert [e.extensions["code"] for e in result.errors] == ["UNAUTHENTICATED"]
    assert await UserLovedModel.count() == 0
