"""
``randomVideos``: one random batch for the homepage's Random Picks rail, published with
the same ``Video`` fields as ``SearchVideos`` so the frontend renders the same cards.
"""

import time

import pytest
from beanie import PydanticObjectId

from src.context import ContextEnum
from src.features.accounts.models.user_model import Role
from src.features.migration.models.migration_task_model import MigrationTaskModel
from src.platform.jobs.task_model import TaskStatus
from tests.graphql.helpers import RANDOM_VIDEOS, assert_error_contains, assert_no_errors

pytestmark = pytest.mark.query

USER_ID = "b1b1b1b1b1b1b1b1b1b1b1b1"


async def lock(video) -> None:
    now = time.time()
    await MigrationTaskModel(
        source_path=video.path,
        source_category=video.category,
        target_path=f"Target-category/Target-resource/{video.name}.mp4",
        target_category="Target-category",
        file_name=video.name,
        file_size=100,
        status=TaskStatus.PROCESSING,
        migration_id=PydanticObjectId(),
        created_at=now,
        updated_at=now,
    ).insert()


async def test_a_batch_holds_the_homepage_rail_size(execute_gql, video_factory, test_settings):
    """
    Scenario: G1 — batch size comes from the server
    Given 3 more videos than the homepage rail size, with assorted tags
    When randomVideos is asked with no pick tags
    Then exactly the homepage rail size of distinct videos comes back
    """
    homepage_size = test_settings.page_size_default.homepage_videos
    for i in range(homepage_size + 3):
        await video_factory(name=f"v{i}", tags=[["a"], ["b"], []][i % 3])

    result = await execute_gql(RANDOM_VIDEOS, {"input": {"tags": []}})

    assert_no_errors(result)
    ids = [v["id"] for v in result.data["randomVideos"]]
    assert len(ids) == homepage_size
    assert len(set(ids)) == homepage_size


async def test_each_pick_carries_its_lock_and_series_placement(
    execute_gql, video_factory, series_factory,
):
    """
    Scenario: G1 — card fields match SearchVideos
    Given a plain video "plain", a video "moving" mid-migration, and "first" then "episode" in series "Show"
    When randomVideos is asked with no pick tags
    Then all four come back
    And "moving" is locked, "episode" carries series "Show" at order 2, "plain" neither
    """
    plain = await video_factory(name="plain", author="ann", tags=["x"])
    moving = await video_factory(name="moving")
    first = await video_factory(name="first", tags=["y"])
    episode = await video_factory(name="episode")
    await series_factory("Show", first, episode)
    await lock(moving)

    result = await execute_gql(RANDOM_VIDEOS, {"input": {"tags": []}})

    assert_no_errors(result)
    by_name = {v["name"]: v for v in result.data["randomVideos"]}
    assert set(by_name) == {"plain", "moving", "first", "episode"}
    assert (by_name["plain"]["isLocked"], by_name["plain"]["seriesName"], by_name["plain"]["author"]) == (False, None, "ann")
    assert by_name["moving"]["isLocked"] is True
    assert (by_name["episode"]["seriesName"], by_name["episode"]["seriesOrder"]) == ("Show", 2)
    assert by_name["plain"]["id"] == str(plain.id)


async def test_pick_tags_narrow_the_pool(execute_gql, video_factory):
    """
    Scenario: G1 — pick tags reach the service
    Given a video tagged a and one tagged b
    When randomVideos is asked with pick tag a
    Then only the a-tagged video comes back
    """
    await video_factory(name="has_a", tags=["a"])
    await video_factory(name="has_b", tags=["b"])

    result = await execute_gql(RANDOM_VIDEOS, {"input": {"tags": ["a"]}})

    assert_no_errors(result)
    assert [v["name"] for v in result.data["randomVideos"]] == ["has_a"]


@pytest.mark.parametrize(
    "tags",
    [["x" * 31], [f"t{i}" for i in range(51)]],
    ids=["tag-too-long", "too-many-tags"],
)
async def test_tags_beyond_the_limits_are_refused(execute_gql, init_db, tags):
    """
    Scenario: G2 — input validation reuses validate_tag_list
    Given a pick tag longer than 30 characters, or 51 pick tags
    When randomVideos is asked with them
    Then the request fails with an input validation error
    """
    result = await execute_gql(RANDOM_VIDEOS, {"input": {"tags": tags}})

    assert result.data is None
    assert_error_contains(result, "Input validation error on field 'RandomVideosInput'")


async def test_a_plain_user_may_draw(
    graphql_context, request_auth_for, session_store, execute_gql, video_factory,
):
    """
    Scenario: G3 — ordinary users are allowed
    Given a request authenticated as a plain user, and one video
    When randomVideos is asked
    Then it succeeds with that video
    """
    await video_factory(name="only")
    token = await session_store.create(USER_ID, Role.USER, remember=False)
    graphql_context[ContextEnum.REQUEST_AUTH] = request_auth_for(token)

    result = await execute_gql(RANDOM_VIDEOS, {"input": {"tags": []}})

    assert_no_errors(result)
    assert [v["name"] for v in result.data["randomVideos"]] == ["only"]


async def test_an_anonymous_request_is_unauthenticated(
    graphql_context, request_auth_for, execute_gql, init_db,
):
    """
    Scenario: G3 — anonymous requests are refused
    Given an anonymous request
    When randomVideos is asked
    Then the error code is UNAUTHENTICATED
    """
    graphql_context[ContextEnum.REQUEST_AUTH] = request_auth_for(None)

    result = await execute_gql(RANDOM_VIDEOS, {"input": {"tags": []}})

    assert [e.extensions["code"] for e in result.errors] == ["UNAUTHENTICATED"]
