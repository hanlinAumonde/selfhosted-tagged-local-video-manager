"""
``myLovedVideos`` / ``myViewHistory``: the requesting user's own pages, published in the
same ``VideoSearchResult`` shape as a search so the frontend renders them with the same cards.
"""

import asyncio
import time

import pytest
from beanie import PydanticObjectId

from src.context import ContextEnum
from src.features.accounts.models.user_model import Role
from src.features.migration.models.migration_task_model import MigrationTaskModel
from src.platform.jobs.task_model import TaskStatus
from tests.graphql.conftest import DEFAULT_ADMIN_ID
from tests.graphql.helpers import MY_LOVED_VIDEOS, MY_VIEW_HISTORY, assert_error_contains, assert_no_errors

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


async def test_loved_videos_are_paged_newest_first_with_their_card_fields(
    execute_gql, video_factory, series_factory, real_library_service
):
    """
    Given the admin loved a, then b (in series "Show"), then c (mid-migration)
    When the admin asks for myLovedVideos page 1
    Then the videos are c, b, a, all loved: true with lovedCount 1
    And c is locked, b carries its series placement
    And the pagination reads size 20, total 3, page 1
    """
    a, b, c = [await video_factory(name=n) for n in ("a", "b", "c")]
    await series_factory("Show", b)
    await lock(c)
    for v in (a, b, c):
        await real_library_service.set_loved(DEFAULT_ADMIN_ID, str(v.id), True)
        await asyncio.sleep(0.02)

    result = await execute_gql(MY_LOVED_VIDEOS, {"input": {"page": 1}})

    assert_no_errors(result)
    data = result.data["myLovedVideos"]
    assert data["pagination"] == {"size": 20, "totalCount": 3, "currentPageNumber": 1}
    assert [
        (v["name"], v["loved"], v["lovedCount"], v["isLocked"], v["seriesName"]) for v in data["videos"]
    ] == [
        ("c", True, 1, True, None),
        ("b", True, 1, False, "Show"),
        ("a", True, 1, False, None),
    ]


async def test_history_marks_only_what_the_requester_loved(
    execute_gql, video_factory, real_library_service
):
    """
    Given the admin watched a then b, and loved only b; another user loved a
    When the admin asks for myViewHistory page 1
    Then the videos are b (loved: true) then a (loved: false, lovedCount 1)
    """
    a, b = [await video_factory(name=n) for n in ("a", "b")]
    await real_library_service.record_view(DEFAULT_ADMIN_ID, str(a.id))
    await asyncio.sleep(0.02)
    await real_library_service.record_view(DEFAULT_ADMIN_ID, str(b.id))
    await real_library_service.set_loved(DEFAULT_ADMIN_ID, str(b.id), True)
    await real_library_service.set_loved(USER_ID, str(a.id), True)

    result = await execute_gql(MY_VIEW_HISTORY, {"input": {"page": 1}})

    assert_no_errors(result)
    assert [(v["name"], v["loved"], v["lovedCount"]) for v in result.data["myViewHistory"]["videos"]] == [
        ("b", True, 1), ("a", False, 1),
    ]


@pytest.mark.parametrize(
    "document, field",
    [(MY_LOVED_VIDEOS, "myLovedVideos"), (MY_VIEW_HISTORY, "myViewHistory")],
    ids=["loved", "history"],
)
async def test_a_plain_user_reads_their_own_pages(
    graphql_context, request_auth_for, session_store, execute_gql, video_factory, real_library_service,
    document, field,
):
    """
    Given a video the plain user both loved and watched, and another only the admin did
    When the plain user asks for their page
    Then it lists just their video
    """
    mine, admins = [await video_factory(name=n) for n in ("mine", "admins")]
    for user, video in ((USER_ID, mine), (DEFAULT_ADMIN_ID, admins)):
        await real_library_service.set_loved(user, str(video.id), True)
        await real_library_service.record_view(user, str(video.id))
    token = await session_store.create(USER_ID, Role.USER, remember=False)
    graphql_context[ContextEnum.REQUEST_AUTH] = request_auth_for(token)

    result = await execute_gql(document, {"input": {"page": 1}})

    assert_no_errors(result)
    assert [v["name"] for v in result.data[field]["videos"]] == ["mine"]


@pytest.mark.parametrize("document", [MY_LOVED_VIDEOS, MY_VIEW_HISTORY], ids=["loved", "history"])
async def test_an_anonymous_request_is_unauthenticated(graphql_context, request_auth_for, execute_gql, init_db, document):
    """
    Given an anonymous request
    When it asks for either page
    Then the error code is UNAUTHENTICATED
    """
    graphql_context[ContextEnum.REQUEST_AUTH] = request_auth_for(None)

    result = await execute_gql(document, {"input": {"page": 1}})

    assert [e.extensions["code"] for e in result.errors] == ["UNAUTHENTICATED"]


@pytest.mark.parametrize("document", [MY_LOVED_VIDEOS, MY_VIEW_HISTORY], ids=["loved", "history"])
async def test_a_page_below_one_is_refused(execute_gql, init_db, document):
    """
    Given a request for page 0
    When either page is asked for
    Then the response carries an input validation error
    """
    result = await execute_gql(document, {"input": {"page": 0}})

    assert_error_contains(result, "LibraryPageInput")
