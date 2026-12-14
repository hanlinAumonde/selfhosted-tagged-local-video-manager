"""Deleting one video: the file, the record, its directory row, its tags and its place in
a series all have to go together.
"""

from tests.integration.graphql_documents import DELETE_VIDEO, GET_SERIES_VIDEOS
from src.features.accounts.models.user_model import Role
from tests.integration.conftest import INTEGRATION_ADMIN_ID
from tests.integration.graphql_documents import RECORD_VIDEO_VIEW, SET_VIDEO_LOVED
from tests.integration.helpers import (
    RESOURCE_DIR,
    assert_no_errors,
    history_rows,
    loved_rows,
    browse_nodes,
    discover_videos,
    searched_names,
    top_tags,
    update_video,
)


USER_ID = "e1e1e1e1e1e1e1e1e1e1e1e1"


async def _delete(execute_gql, video_id: str) -> None:
    result = await execute_gql(DELETE_VIDEO, {"videoId": video_id})
    assert_no_errors(result)
    assert result.data["deleteVideo"]["success"] is True


class TestDeleteVideo:
    async def test_deleted_video_is_gone_from_disk_listing_search_and_tags(
        self, execute_gql, init_db, integration_resource_dir,
    ):
        """
        Given alpha and beta discovered by browsing
        And beta tagged "to-remove" and alpha tagged "keep"
        When beta is deleted through GraphQL
        Then beta.mp4 is gone from disk and alpha.mp4 remains
        And Test-resource no longer lists beta
        And searching all videos returns exactly alpha
        And the top tags list "keep" with count 1 and no "to-remove"
        """
        ids = await discover_videos(execute_gql, RESOURCE_DIR)
        await update_video(execute_gql, ids["beta"], tags=["to-remove"])
        await update_video(execute_gql, ids["alpha"], tags=["keep"])

        await _delete(execute_gql, ids["beta"])

        assert not (integration_resource_dir / "beta.mp4").exists()
        assert (integration_resource_dir / "alpha.mp4").exists()
        assert "beta" not in await browse_nodes(execute_gql, RESOURCE_DIR)
        assert await searched_names(execute_gql) == (["alpha"], 1)
        assert await top_tags(execute_gql) == {"keep": 1}

    async def test_deleting_a_series_member_closes_the_gap(self, execute_gql, init_db):
        """
        Given alpha, beta discovered by browsing and assigned to the series "Saga" as alpha, beta
        When alpha is deleted through GraphQL
        Then the series "Saga" lists exactly beta, at order 1
        """
        ids = await discover_videos(execute_gql, RESOURCE_DIR)
        await update_video(execute_gql, ids["alpha"], series={
            "name": "Saga", "clear": False, "orders": [{"videoId": ids["alpha"], "order": 1}],
        })
        await update_video(execute_gql, ids["beta"], series={
            "name": "Saga", "clear": False, "orders": [
                {"videoId": ids["alpha"], "order": 1}, {"videoId": ids["beta"], "order": 2},
            ],
        })

        await _delete(execute_gql, ids["alpha"])

        saga = await execute_gql(GET_SERIES_VIDEOS, {"name": "Saga"})
        assert_no_errors(saga)
        assert [(v["name"], v["seriesOrder"]) for v in saga.data["getSeriesVideos"]] == [("beta", 1)]

    async def test_deleting_a_video_clears_its_loved_marks_and_history(self, execute_gql, act_as, init_db):
        """
        Given alpha loved by two users and in both users' histories, and beta, kept, loved and watched
        When the admin deletes alpha
        Then no loved or history row refers to alpha
        And beta's rows remain
        """
        ids = await discover_videos(execute_gql, RESOURCE_DIR)
        alpha, beta = ids["alpha"], ids["beta"]
        for user_id, role in ((USER_ID, Role.USER), (INTEGRATION_ADMIN_ID, Role.ADMIN)):
            await act_as(user_id, role)
            for video_id in (alpha, beta):
                assert_no_errors(await execute_gql(SET_VIDEO_LOVED, {"videoId": video_id, "loved": True}))
                assert_no_errors(await execute_gql(RECORD_VIDEO_VIEW, {"videoId": video_id}))

        await _delete(execute_gql, alpha)

        kept = {(USER_ID, beta), (INTEGRATION_ADMIN_ID, beta)}
        assert await loved_rows() == kept
        assert await history_rows() == kept
        assert await searched_names(execute_gql) == (["beta"], 1)
