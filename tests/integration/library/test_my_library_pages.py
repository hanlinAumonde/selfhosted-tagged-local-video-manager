"""
Journey: a plain user loves and watches videos, then reads their own Loved and History
pages. The pages are the library's rows joined to the catalog's videos, so a video the
admin deletes must leave both pages together.
"""

import asyncio

from src.features.accounts.models.user_model import Role
from tests.integration.conftest import INTEGRATION_ADMIN_ID
from tests.integration.graphql_documents import (
    DELETE_VIDEO,
    MY_LOVED_VIDEOS,
    MY_VIEW_HISTORY,
    RECORD_VIDEO_VIEW,
    SET_VIDEO_LOVED,
)
from tests.integration.helpers import DRAMA_DIR, RESOURCE_DIR, assert_no_errors, discover_videos

USER_ID = "f1f1f1f1f1f1f1f1f1f1f1f1"


async def _step(execute_gql, document: str, **variables) -> None:
    assert_no_errors(await execute_gql(document, variables))
    # Rows are ordered by time.time(), which on Windows can tick slower than two calls.
    await asyncio.sleep(0.02)


async def _page(execute_gql, document: str, field: str) -> tuple[list[tuple[str, bool]], int]:
    """(name, loved) of each video on page 1, and the total count."""
    result = await execute_gql(document, {"input": {"page": 1}})
    assert_no_errors(result)
    data = result.data[field]
    return [(v["name"], v["loved"]) for v in data["videos"]], data["pagination"]["totalCount"]


class TestMyLibraryPages:
    async def test_own_pages_list_newest_first_and_drop_a_deleted_video(self, execute_gql, act_as, init_db):
        """
        Given four discovered videos and a plain user
        When the user loves charlie, then alpha
        And watches alpha, then beta, then charlie, then alpha again
        Then their Loved page lists alpha, charlie
        And their History page lists alpha, charlie, beta, with only alpha and charlie loved
        When the admin deletes alpha
        Then the user's Loved page lists only charlie, with a total of 1
        And their History page lists charlie, beta, with a total of 2
        """
        ids = await discover_videos(execute_gql, RESOURCE_DIR, DRAMA_DIR)
        await act_as(USER_ID, Role.USER)
        for name in ("charlie", "alpha"):
            await _step(execute_gql, SET_VIDEO_LOVED, videoId=ids[name], loved=True)
        for name in ("alpha", "beta", "charlie", "alpha"):
            await _step(execute_gql, RECORD_VIDEO_VIEW, videoId=ids[name])

        assert await _page(execute_gql, MY_LOVED_VIDEOS, "myLovedVideos") == (
            [("alpha", True), ("charlie", True)], 2,
        )
        assert await _page(execute_gql, MY_VIEW_HISTORY, "myViewHistory") == (
            [("alpha", True), ("charlie", True), ("beta", False)], 3,
        )

        await act_as(INTEGRATION_ADMIN_ID, Role.ADMIN)
        assert_no_errors(await execute_gql(DELETE_VIDEO, {"videoId": ids["alpha"]}))
        await act_as(USER_ID, Role.USER)

        assert await _page(execute_gql, MY_LOVED_VIDEOS, "myLovedVideos") == ([("charlie", True)], 1)
        assert await _page(execute_gql, MY_VIEW_HISTORY, "myViewHistory") == (
            [("charlie", True), ("beta", False)], 2,
        )
