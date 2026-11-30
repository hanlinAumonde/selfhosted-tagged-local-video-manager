"""A migration that overwrites a same-named video at the target: the replaced video's record
is deleted by the worker, and everything users kept about it has to go with it.
"""

from src.features.accounts.user_model import Role
from tests.integration.conftest import INTEGRATION_ADMIN_ID
from tests.integration.graphql_documents import CREATE_MIGRATION_TASK, RECORD_VIDEO_VIEW, SET_VIDEO_LOVED
from tests.integration.helpers import assert_no_errors, browse_nodes, history_rows, loved_rows
from tests.integration.migration.conftest import SOURCE_DIR, TARGET_DIR

USER_ID = "e1e1e1e1e1e1e1e1e1e1e1e1"


class TestOverwriteMigration:
    async def test_an_overwriting_migration_clears_the_replaced_videos_marks(
        self, execute_gql, act_as, drain_queue, target_resource_dir,
    ):
        """
        Given video S (alpha) at the source and video T (alpha) at the target,
          T loved and watched by a user, S loved by the admin
        When S is migrated onto T with the overwrite strategy
        Then no loved or history row refers to T
        And S keeps its loved row, under the same id at its new path
        """
        (target_resource_dir / "alpha.mp4").write_bytes(b"t" * 500)
        source_id = (await browse_nodes(execute_gql, SOURCE_DIR))["alpha"]["id"]
        replaced_id = (await browse_nodes(execute_gql, TARGET_DIR))["alpha"]["id"]
        assert_no_errors(await execute_gql(SET_VIDEO_LOVED, {"videoId": source_id, "loved": True}))
        await act_as(USER_ID, Role.USER)
        assert_no_errors(await execute_gql(SET_VIDEO_LOVED, {"videoId": replaced_id, "loved": True}))
        assert_no_errors(await execute_gql(RECORD_VIDEO_VIEW, {"videoId": replaced_id}))
        await act_as(INTEGRATION_ADMIN_ID, Role.ADMIN)

        created = await execute_gql(CREATE_MIGRATION_TASK, {"input": {
            "sourceVideoId": source_id,
            "targetDirRelativePath": {"relativePath": TARGET_DIR},
            "conflictStrategy": "overwrite",
        }})
        assert_no_errors(created)
        await drain_queue()

        assert (target_resource_dir / "alpha.mp4").read_bytes() == b"a" * 1000
        assert (await browse_nodes(execute_gql, TARGET_DIR))["alpha"]["id"] == source_id
        assert await loved_rows() == {(INTEGRATION_ADMIN_ID, source_id)}
        assert await history_rows() == set()
