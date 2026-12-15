"""The migration progress subscription: a pure observer of a migration's tasks.

Progress must be read from the bus, and opening a subscription must never kick off
execution itself.
"""

import pytest

from src.features.migration.services.migration_service import MigrationSummary
from src.platform.jobs.progress.data_objects import ProgressFrame
from src.platform.jobs.progress.progress_bus import GroupEvent
from src.schema.types.migration_type import MigrationProgressStatus
from tests.graphql.helpers import MIGRATION_PROGRESS, assert_no_errors

pytestmark = pytest.mark.subscription

MIGRATION_ID = "65f000000000000000000b01"


def _summary(active: int, completed: int) -> MigrationSummary:
    return MigrationSummary(
        migration_id=MIGRATION_ID, total=2, active=active, completed=completed, failed=0, cancelled=0
    )


class TestMigrationProgress:
    async def test_relays_the_counts_and_the_task_frames(
        self, subscribe_gql, mock_progress_bus, mock_migration_service,
    ):
        """
        Scenario: the subscription republishes what the bus observes for the migration
          Given a progress bus that, for migration "M", yields an opening summary of 2 active
            tasks, then a PROCESSING frame for "t1" at 50 of 100 bytes, then a COMPLETED
            frame for "t1" with a summary of 1 completed and 1 active, then a final summary
            of 2 completed
          When migrationProgress is subscribed for "M"
          Then the bus was asked to observe exactly "M"
          And four events are received
          And the first carries the summary and a null task
          And the second carries task "t1" with bytesTransferred "50" and a null summary
          And the third carries task "t1" COMPLETED and the fresh summary
          And the last carries the final summary and a null task
        """
        observed: list[str] = []

        async def observe(group_id, summarize, is_settled):
            observed.append(group_id)
            yield GroupEvent(summary=_summary(active=2, completed=0))
            yield GroupEvent(frame=ProgressFrame(task_id="t1", status="PROCESSING", current=50, total=100))
            yield GroupEvent(
                summary=_summary(active=1, completed=1),
                frame=ProgressFrame(task_id="t1", status="COMPLETED", current=100, total=100),
            )
            yield GroupEvent(summary=_summary(active=0, completed=2))

        mock_progress_bus.observe.side_effect = observe

        events = await subscribe_gql(MIGRATION_PROGRESS, {"input": {"migrationId": MIGRATION_ID}})

        for event in events:
            assert_no_errors(event)
        payloads = [e.data["migrationProgress"] for e in events]
        assert observed == [MIGRATION_ID]
        assert len(payloads) == 4
        assert (payloads[0]["summary"]["active"], payloads[0]["task"]) == (2, None)
        assert payloads[1]["summary"] is None
        assert (payloads[1]["task"]["taskId"], payloads[1]["task"]["bytesTransferred"]) == ("t1", "50")
        assert payloads[2]["task"]["status"] == "COMPLETED"
        assert (payloads[2]["summary"]["completed"], payloads[2]["summary"]["active"]) == (1, 1)
        assert (payloads[3]["summary"]["migrationId"], payloads[3]["summary"]["completed"]) == (
            MIGRATION_ID, 2,
        )
        assert payloads[3]["task"] is None

    async def test_observing_never_submits(
        self, subscribe_gql, mock_progress_bus, mock_migration_dispatcher,
    ):
        """
        Scenario: a page refresh must not spawn a second run of anything
          Given a progress bus that yields one opening summary for migration "M"
          When migrationProgress is subscribed for "M"
          Then nothing is submitted to the migration queue
        """
        async def observe(group_id, summarize, is_settled):
            yield GroupEvent(summary=_summary(active=2, completed=0))

        mock_progress_bus.observe.side_effect = observe

        await subscribe_gql(MIGRATION_PROGRESS, {"input": {"migrationId": MIGRATION_ID}})

        mock_migration_dispatcher.submit.assert_not_awaited()

    async def test_an_unknown_migration_yields_nothing(
        self, subscribe_gql, mock_migration_dispatcher,
    ):
        """
        Scenario: a migration the bus knows nothing about simply ends the stream
          Given a progress bus that yields nothing for migration "M"
          When migrationProgress is subscribed for "M"
          Then no event is received, and nothing is submitted
        """
        results = await subscribe_gql(MIGRATION_PROGRESS, {"input": {"migrationId": MIGRATION_ID}})

        assert results == []
        mock_migration_dispatcher.submit.assert_not_awaited()


class TestProgressFrameMapping:
    """The GraphQL layer keeps the byte-named fields the frontend already queries, even
    though the task template reports progress in generic units."""

    def test_generic_frame_maps_onto_the_published_byte_fields(self):
        frame = ProgressFrame(
            task_id="tid", status="PROCESSING", current=50, total=100, message="Copying",
        )

        published = MigrationProgressStatus.from_service(frame)

        assert published.bytes_transferred == 50
        assert published.total_bytes == 100
        assert published.progress_percentage == 50.0
        assert published.message == "Copying"

    def test_mapping_uses_the_frames_derived_percentage(self):
        """Percentage is computed once, on the frame, not recomputed per transport."""
        frame = ProgressFrame(task_id="tid", status="PROCESSING", current=1, total=3)

        assert MigrationProgressStatus.from_service(frame).progress_percentage == 33.3
