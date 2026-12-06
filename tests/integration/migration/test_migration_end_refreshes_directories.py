"""The end of a migration is the moment a viewer may trust the directories it touched: the
progress subscription ends only once the worker has refreshed the source and target
directories, so a browser that reloads them as soon as the stream ends sees them fresh.
"""

import asyncio

from tests.integration.graphql_documents import MIGRATION_PROGRESS
from tests.integration.helpers import assert_no_errors, browse_nodes, collect_stream, discover_videos
from tests.integration.migration.conftest import SOURCE_DIR, SUBSCRIPTION_TIMEOUT


async def _sizes_when_the_stream_ends(execute_gql, stream_gql, drain_queue, migration_id: str) -> dict:
    """Follow the migration while the worker runs it, and read both directory sizes the
    moment the subscription ends — before the worker is waited for."""
    stream = await stream_gql(MIGRATION_PROGRESS, {"input": {"migrationId": migration_id}})
    await anext(stream)
    worker = asyncio.create_task(drain_queue())
    try:
        events = await asyncio.wait_for(collect_stream(stream), timeout=SUBSCRIPTION_TIMEOUT)
        sizes = {
            "source": (await browse_nodes(execute_gql, "Test-category"))["Test-resource"]["size"],
            "target": (await browse_nodes(execute_gql, "Target-category"))["Target-resource"]["size"],
        }
    finally:
        await worker
    for event in events:
        assert_no_errors(event)
    assert events[-1].data["migrationProgress"]["summary"]["active"] == 0
    return sizes


class TestTheEndComesAfterTheRefresh:
    async def test_a_migration_of_one_file_ends_with_both_directories_fresh(
        self, execute_gql, stream_gql, create_migration, drain_queue,
    ):
        """
        Given alpha.mp4 (1000 B) in Test-resource, discovered by browsing, which totals 10000 bytes
        And a migration of alpha alone to Target-category/Target-resource created through GraphQL
        When the web side follows the migration while the worker runs it
        And reads both directories the moment the subscription ends
        Then Test-resource is listed at 9000 bytes and Target-resource at 1000 bytes
        """
        ids = await discover_videos(execute_gql, SOURCE_DIR, f"{SOURCE_DIR}/drama")
        assert (await browse_nodes(execute_gql, "Test-category"))["Test-resource"]["size"] == 10000
        migration_id, _ = await create_migration(ids["alpha"])

        sizes = await _sizes_when_the_stream_ends(execute_gql, stream_gql, drain_queue, migration_id)

        assert sizes == {"source": 9000, "target": 1000}

    async def test_a_migration_of_several_files_ends_with_both_directories_fresh(
        self, execute_gql, stream_gql, create_migration, drain_queue,
    ):
        """
        Given alpha.mp4 (1000 B), beta.mp4 (2000 B) and drama/charlie.mp4 (3000 B), discovered
          by browsing, in a Test-resource that totals 10000 bytes
        And a migration of the three to Target-category/Target-resource created through GraphQL
        When the web side follows the migration while the worker runs it
        And reads both directories the moment the subscription ends
        Then Test-resource is listed at 4000 bytes and Target-resource at 6000 bytes
        """
        ids = await discover_videos(execute_gql, SOURCE_DIR, f"{SOURCE_DIR}/drama")
        assert (await browse_nodes(execute_gql, "Test-category"))["Test-resource"]["size"] == 10000
        migration_id, _ = await create_migration(ids["alpha"], ids["beta"], ids["charlie"])

        sizes = await _sizes_when_the_stream_ends(execute_gql, stream_gql, drain_queue, migration_id)

        assert sizes == {"source": 4000, "target": 6000}
