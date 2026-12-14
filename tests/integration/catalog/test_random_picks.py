"""Random Picks: what the admin tags, migrates and deletes is what a plain user's random
draw finds, marks as locked, and stops finding.
"""

from src.features.accounts.models.user_model import Role
from tests.integration.conftest import INTEGRATION_ADMIN_ID
from tests.integration.graphql_documents import CANCEL_MIGRATION_TASK, DELETE_VIDEO, RANDOM_VIDEOS
from tests.integration.helpers import (
    DRAMA_DIR,
    RESOURCE_DIR,
    assert_no_errors,
    discover_videos,
    update_video,
)
# Locking a video takes a real migration, which needs the second category to move into.
# Imported into this module only, so the other catalog journeys keep one category.
from tests.integration.migration.conftest import (  # noqa: F401
    create_migration,
    integration_settings,
    target_resource_dir,
)

USER_ID = "e2e2e2e2e2e2e2e2e2e2e2e2"


async def _draw(execute_gql, tags: list[str]) -> list[tuple[str, bool]]:
    """A random draw, as sorted (name, isLocked) pairs."""
    result = await execute_gql(RANDOM_VIDEOS, {"input": {"tags": tags}})
    assert_no_errors(result)
    return sorted((v["name"], v["isLocked"]) for v in result.data["randomVideos"])


class TestRandomPicks:
    async def test_a_pick_tag_finds_what_the_admin_tagged_until_it_is_deleted(
        self, execute_gql, act_as, create_migration, init_db, integration_resource_dir,
    ):
        """
        Scenario: I1 — tag, draw, lock, delete
        Given alpha, beta, charlie and delta discovered by browsing
        And the admin tags beta "picked", charlie "picked" + "noir", alpha "other", delta nothing
        When a plain user draws with pick tag "picked"
        Then they get exactly beta and charlie, neither locked
        When the admin starts migrating beta
        Then the plain user's draw marks beta locked and charlie not
        When the admin cancels that migration and deletes beta
        Then beta.mp4 is gone from disk
        And the plain user's "picked" draw is exactly charlie
        And their untagged draw is exactly alpha, charlie and delta
        """
        ids = await discover_videos(execute_gql, RESOURCE_DIR, DRAMA_DIR)
        await update_video(execute_gql, ids["beta"], tags=["picked"])
        await update_video(execute_gql, ids["charlie"], tags=["picked", "noir"])
        await update_video(execute_gql, ids["alpha"], tags=["other"])

        await act_as(USER_ID, Role.USER)
        assert await _draw(execute_gql, ["picked"]) == [("beta", False), ("charlie", False)]

        await act_as(INTEGRATION_ADMIN_ID, Role.ADMIN)
        [task_id] = (await create_migration(ids["beta"])).task_ids

        await act_as(USER_ID, Role.USER)
        assert await _draw(execute_gql, ["picked"]) == [("beta", True), ("charlie", False)]

        await act_as(INTEGRATION_ADMIN_ID, Role.ADMIN)
        assert_no_errors(await execute_gql(CANCEL_MIGRATION_TASK, {"input": {"taskId": task_id}}))
        deleted = await execute_gql(DELETE_VIDEO, {"videoId": ids["beta"]})
        assert_no_errors(deleted)
        assert deleted.data["deleteVideo"]["success"] is True

        assert not (integration_resource_dir / "beta.mp4").exists()
        await act_as(USER_ID, Role.USER)
        assert await _draw(execute_gql, ["picked"]) == [("charlie", False)]
        assert await _draw(execute_gql, []) == [
            ("alpha", False), ("charlie", False), ("delta", False),
        ]
