"""Several videos moved in one migration: the web process creates its tasks, the worker
works through them in its window, and the directories are refreshed once the migration ends.
"""

import asyncio

from tests.integration.graphql_documents import (
    CANCEL_MIGRATION,
    GET_MIGRATION_TASKS,
    MIGRATION_PROGRESS,
)
from tests.integration.helpers import (
    assert_no_errors,
    browse_nodes,
    collect_stream,
    discover_videos,
)
from tests.integration.migration.conftest import SOURCE_DIR, SUBSCRIPTION_TIMEOUT, TARGET_DIR


async def _task_statuses(execute_gql, migration_id: str) -> list[tuple[str, str]]:
    result = await execute_gql(GET_MIGRATION_TASKS, {"input": {"migrationId": migration_id}})
    assert_no_errors(result)
    return sorted((t["fileName"], t["status"]) for t in result.data["getMigrationTasks"]["tasks"])


class TestMigrationMovesEveryFile:
    async def test_every_file_reaches_the_target_and_both_directories_are_refreshed(
        self, execute_gql, create_migration, drain_queue, integration_resource_dir, target_resource_dir,
    ):
        """
        Given alpha.mp4 (1000 B) and beta.mp4 (2000 B) in Test-resource and
              drama/charlie.mp4 (3000 B), all discovered by browsing
        And browsing Test-category lists Test-resource at 10000 bytes
        When a migration moving the three to Target-category/Target-resource is created through GraphQL
        And the worker runs every task id the queue receives until the queue is empty
        Then the three files exist in the target directory and not in their source directories
        And browsing the target lists alpha, beta and charlie
        And browsing Target-category lists Target-resource at 6000 bytes
        And browsing Test-category lists Test-resource at 4000 bytes
        And the task list filtered by the migration reports three COMPLETED tasks
        """
        ids = await discover_videos(execute_gql, SOURCE_DIR, f"{SOURCE_DIR}/drama")
        assert (await browse_nodes(execute_gql, "Test-category"))["Test-resource"]["size"] == 10000

        migration_id, _ = await create_migration(ids["alpha"], ids["beta"], ids["charlie"])
        await drain_queue()

        assert sorted(p.name for p in target_resource_dir.iterdir()) == [
            "alpha.mp4", "beta.mp4", "charlie.mp4",
        ]
        assert not (integration_resource_dir / "alpha.mp4").exists()
        assert not (integration_resource_dir / "beta.mp4").exists()
        assert not (integration_resource_dir / "drama" / "charlie.mp4").exists()
        target = await browse_nodes(execute_gql, TARGET_DIR)
        assert {name: node["id"] for name, node in target.items()} == {
            "alpha": ids["alpha"], "beta": ids["beta"], "charlie": ids["charlie"],
        }
        assert (await browse_nodes(execute_gql, "Target-category"))["Target-resource"]["size"] == 6000
        assert (await browse_nodes(execute_gql, "Test-category"))["Test-resource"]["size"] == 4000
        assert await _task_statuses(execute_gql, migration_id) == [
            ("alpha", "COMPLETED"), ("beta", "COMPLETED"), ("charlie", "COMPLETED"),
        ]

    async def test_progress_subscription_ends_with_the_final_summary(
        self, execute_gql, stream_gql, create_migration, drain_queue,
    ):
        """
        Given a migration moving alpha.mp4 and beta.mp4 created through GraphQL
        When the web side subscribes to the migration's progress while the worker drains the queue
        Then the subscription opens with 2 tasks, 2 active
        And it relays a COMPLETED frame for each task
        And its last event is a summary with total 2, completed 2 and active 0, and no task
        """
        ids = await discover_videos(execute_gql, SOURCE_DIR, f"{SOURCE_DIR}/drama")
        migration_id, task_ids = await create_migration(ids["alpha"], ids["beta"])

        stream = await stream_gql(MIGRATION_PROGRESS, {"input": {"migrationId": migration_id}})
        # Opened on a migration with nothing run yet, so everything after the opening has
        # to travel from the worker.
        opening = (await anext(stream)).data["migrationProgress"]["summary"]
        assert (opening["total"], opening["active"]) == (2, 2)
        await drain_queue()
        events = await asyncio.wait_for(collect_stream(stream), timeout=SUBSCRIPTION_TIMEOUT)

        for event in events:
            assert_no_errors(event)
        payloads = [e.data["migrationProgress"] for e in events]
        completed = {p["task"]["taskId"] for p in payloads if p["task"] and p["task"]["status"] == "COMPLETED"}
        assert completed == set(task_ids)
        last = payloads[-1]
        assert last["task"] is None
        assert (last["summary"]["total"], last["summary"]["completed"], last["summary"]["active"]) == (2, 2, 0)


class TestCancelledMigration:
    async def test_cancelled_migration_leaves_every_queued_file_in_place(
        self, execute_gql, create_migration, drain_queue, integration_resource_dir, target_resource_dir,
    ):
        """
        Given a migration moving alpha.mp4, beta.mp4 and drama/charlie.mp4 created through GraphQL
        When the migration is cancelled through GraphQL before the worker runs anything
        And the worker then runs every task id the queue already holds
        Then all three files are still in their source directories and none is in the target
        And the cancel response reports 3 cancelled and 0 active
        And the task list filtered by the migration reports three CANCELLED tasks
        """
        ids = await discover_videos(execute_gql, SOURCE_DIR, f"{SOURCE_DIR}/drama")
        migration_id, _ = await create_migration(ids["alpha"], ids["beta"], ids["charlie"])

        cancel = await execute_gql(CANCEL_MIGRATION, {"input": {"migrationId": migration_id}})
        assert_no_errors(cancel)
        await drain_queue()

        assert (integration_resource_dir / "alpha.mp4").exists()
        assert (integration_resource_dir / "beta.mp4").exists()
        assert (integration_resource_dir / "drama" / "charlie.mp4").exists()
        assert list(target_resource_dir.iterdir()) == []
        summary = cancel.data["cancelMigration"]
        assert (summary["cancelled"], summary["active"]) == (3, 0)
        assert await _task_statuses(execute_gql, migration_id) == [
            ("alpha", "CANCELLED"), ("beta", "CANCELLED"), ("charlie", "CANCELLED"),
        ]
