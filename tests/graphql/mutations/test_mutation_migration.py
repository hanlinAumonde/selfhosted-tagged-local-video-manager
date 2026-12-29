"""The migration mutations: preflight, create, cancel and retry, for a whole migration and
for one of its tasks.

The services are spec'd mocks here; what these tests own is the resolver's part —
resolving video ids, handing every created or requeued task to the queue, and publishing
the contract's shape. Announcing what a cancel settled is the migration service's job.
"""

import time
from unittest.mock import AsyncMock, call

import pytest
from beanie import PydanticObjectId

from src.errors import InputValidationError
from src.features.migration.services.migration_service import (
    MigrationCreation,
    MigrationPreflightReport,
    MigrationSummary,
    SkippedSource,
)
from src.features.migration.models.migration_task_model import MigrationTaskModel
from src.features.migration.services.migration_task_service import MigrationPreflightResult
from src.platform.jobs.task_model import TaskStatus
from tests.graphql.helpers import (
    CANCEL_MIGRATION,
    CANCEL_MIGRATION_TASK,
    CREATE_MIGRATION,
    MIGRATION_PREFLIGHT,
    RETRY_MIGRATION,
    RETRY_MIGRATION_TASK,
    ROOT_FIELD_NAMES,
    assert_error_contains,
    assert_no_errors,
    make_migration_path_input,
)

pytestmark = pytest.mark.mutation

MIGRATION_ID = "65f000000000000000000b01"
TASK_ID = "507f1f77bcf86cd799439011"
TARGET = make_migration_path_input("Test-category/Test-resource")


def _file_preflight(size: int, **overrides) -> MigrationPreflightResult:
    fields = dict(
        valid=True,
        source_file_size=size,
        conflict_exists=False,
        space_available=1000,
        space_sufficient=True,
        already_migrating=False,
        same_location=False,
    )
    fields.update(overrides)
    return MigrationPreflightResult(**fields)


def _task(name: str, status: TaskStatus = TaskStatus.PENDING) -> MigrationTaskModel:
    now = time.time()
    return MigrationTaskModel(
        id=PydanticObjectId(),
        source_path=f"Test-category/Test-resource/{name}.mp4",
        source_category="Test-category",
        target_path=f"Target-category/Target-resource/{name}.mp4",
        target_category="Target-category",
        file_name=name,
        file_size=100,
        status=status,
        cancel_requested=status == TaskStatus.PROCESSING,
        migration_id=PydanticObjectId(MIGRATION_ID),
        created_at=now,
        updated_at=now,
    )


def _summary(**counts) -> MigrationSummary:
    fields = {"total": 2, "active": 0, "completed": 0, "failed": 0, "cancelled": 0}
    fields.update(counts)
    return MigrationSummary(migration_id=MIGRATION_ID, **fields)


class TestTargetIsACategory:
    @pytest.mark.parametrize("document", [MIGRATION_PREFLIGHT, CREATE_MIGRATION])
    async def test_a_category_is_refused_before_anything_is_checked_or_queued(
        self, execute_gql, mock_migration_service, mock_migration_dispatcher, video_factory, document,
    ):
        """
        Scenario: a category is configuration, not a place on the storage
          Given videos "movie_a" and "movie_b"
          When migrationPreflight or createMigration names "Test-category" as their target
          Then it fails naming the target directory
          And the migration service is never asked, and nothing is queued
        """
        movies = [await video_factory(name="movie_a"), await video_factory(name="movie_b")]

        result = await execute_gql(document, {"input": {
            "sourceVideoIds": [str(movie.id) for movie in movies],
            "targetDirRelativePath": make_migration_path_input("Test-category"),
        }})

        assert_error_contains(result, "target directory")
        mock_migration_service.preflight.assert_not_called()
        mock_migration_service.create.assert_not_called()
        mock_migration_dispatcher.submit.assert_not_awaited()


class TestMigrationPreflight:
    async def test_one_video_is_checked_as_a_list_of_one(
        self, execute_gql, mock_migration_service, video_factory,
    ):
        """
        Scenario: a migration of one file is preflighted like any other
          Given video "movie_a"
          And a migration service whose preflight reports it valid but in conflict,
            300 bytes, with 1000 bytes available
          When migrationPreflight is called for "movie_a" alone
          Then the result is valid with totalSize "300" and spaceSufficient true
          And it lists one item carrying "movie_a"'s id, size "300" and conflictExists true
          And the service was asked about exactly "movie_a"'s file
        """
        movie_a = await video_factory(name="movie_a")
        mock_migration_service.preflight = AsyncMock(return_value=MigrationPreflightReport(
            valid=True,
            items=[_file_preflight(300, conflict_exists=True)],
            total_size=300,
            space_available=1000,
            space_sufficient=True,
        ))

        result = await execute_gql(MIGRATION_PREFLIGHT, {"input": {
            "sourceVideoIds": [str(movie_a.id)],
            "targetDirRelativePath": TARGET,
        }})

        assert_no_errors(result)
        data = result.data["migrationPreflight"]
        assert (data["valid"], data["totalSize"], data["spaceSufficient"]) == (True, "300", True)
        assert [
            (i["sourceVideoId"], i["result"]["sourceFileSize"], i["result"]["conflictExists"])
            for i in data["items"]
        ] == [(str(movie_a.id), "300", True)]
        sources = mock_migration_service.preflight.await_args.args[0]
        assert [s.DB_format_path() for s in sources] == [movie_a.path]

    async def test_several_videos_are_listed_in_order_with_their_total(
        self, execute_gql, mock_migration_service, video_factory,
    ):
        """
        Scenario: each file's findings, plus the total
          Given videos "movie_a" and "movie_b"
          And a migration service whose preflight reports both valid, total size 300
          When migrationPreflight is called for both videos
          Then the result has totalSize "300"
          And it lists one item per video, in the order given, with that video's size
        """
        movie_a = await video_factory(name="movie_a")
        movie_b = await video_factory(name="movie_b")
        mock_migration_service.preflight = AsyncMock(return_value=MigrationPreflightReport(
            valid=True,
            items=[_file_preflight(100), _file_preflight(200)],
            total_size=300,
            space_available=1000,
            space_sufficient=True,
        ))

        result = await execute_gql(MIGRATION_PREFLIGHT, {"input": {
            "sourceVideoIds": [str(movie_a.id), str(movie_b.id)],
            "targetDirRelativePath": TARGET,
        }})

        assert_no_errors(result)
        data = result.data["migrationPreflight"]
        assert data["totalSize"] == "300"
        assert [(i["sourceVideoId"], i["result"]["sourceFileSize"]) for i in data["items"]] == [
            (str(movie_a.id), "100"),
            (str(movie_b.id), "200"),
        ]

    async def test_an_unknown_video_id_is_rejected(
        self, execute_gql, mock_migration_service, video_factory,
    ):
        """
        Scenario: every source must be an existing video
          Given video "movie_a" exists and "507f1f77bcf86cd799439011" matches no video
          When migrationPreflight is called for both ids
          Then the response carries an error naming the missing video
        """
        movie_a = await video_factory(name="movie_a")
        missing = "507f1f77bcf86cd799439011"

        result = await execute_gql(MIGRATION_PREFLIGHT, {"input": {
            "sourceVideoIds": [str(movie_a.id), missing],
            "targetDirRelativePath": TARGET,
        }})

        assert_error_contains(result, f"Video with ID {missing} not found")


class TestCreateMigration:
    async def test_a_migration_of_one_video_is_handed_to_the_queue_once(
        self, execute_gql, mock_migration_service, mock_migration_dispatcher, video_factory,
    ):
        """
        Scenario: creating a migration of one file
          Given video "movie_a"
          And a migration service that creates a migration with one PENDING task for it
          When createMigration is called for "movie_a" with conflictStrategy "rename"
          Then that task's id is submitted to the migration queue exactly once
          And the result carries the migration id and the one task, which names it too
          And the service received the strategy "rename"
        """
        movie_a = await video_factory(name="movie_a")
        task = _task("movie_a")
        mock_migration_service.create = AsyncMock(
            return_value=MigrationCreation(migration_id=MIGRATION_ID, tasks=[task], skipped=[])
        )

        result = await execute_gql(CREATE_MIGRATION, {"input": {
            "sourceVideoIds": [str(movie_a.id)],
            "targetDirRelativePath": TARGET,
            "conflictStrategy": "rename",
        }})

        assert_no_errors(result)
        assert mock_migration_dispatcher.submit.await_args_list == [call(str(task.id))]
        data = result.data["createMigration"]
        assert data["migrationId"] == MIGRATION_ID
        assert [(t["fileName"], t["migrationId"]) for t in data["tasks"]] == [("movie_a", MIGRATION_ID)]
        assert mock_migration_service.create.await_args.args[2] == "rename"

    async def test_every_created_task_is_handed_to_the_queue(
        self, execute_gql, mock_migration_service, mock_migration_dispatcher, video_factory,
    ):
        """
        Scenario: all tasks are sent; the worker's window decides which run
          Given videos "movie_a", "movie_b" and "movie_c"
          And a migration service that creates a migration with three PENDING tasks
          When createMigration is called for the three videos
          Then each task's id is submitted to the migration queue once, in order
        """
        videos = [await video_factory(name=n) for n in ("movie_a", "movie_b", "movie_c")]
        tasks = [_task(n) for n in ("movie_a", "movie_b", "movie_c")]
        mock_migration_service.create = AsyncMock(
            return_value=MigrationCreation(migration_id=MIGRATION_ID, tasks=tasks, skipped=[])
        )

        result = await execute_gql(CREATE_MIGRATION, {"input": {
            "sourceVideoIds": [str(v.id) for v in videos],
            "targetDirRelativePath": TARGET,
        }})

        assert_no_errors(result)
        assert mock_migration_dispatcher.submit.await_args_list == [call(str(t.id)) for t in tasks]

    async def test_skipped_files_are_reported(
        self, execute_gql, mock_migration_service, video_factory,
    ):
        """
        Scenario: files that could not be added are listed with their reasons
          Given videos "movie_a" and "movie_b"
          And a migration service that creates a task for "movie_a" and skips "movie_b"
            with reason "the file already has an active migration task"
          When createMigration is called for both videos
          Then the result lists one task
          And it lists "movie_b"'s id as skipped with that reason
        """
        movie_a = await video_factory(name="movie_a")
        movie_b = await video_factory(name="movie_b")
        reason = "the file already has an active migration task"
        mock_migration_service.create = AsyncMock(return_value=MigrationCreation(
            migration_id=MIGRATION_ID,
            tasks=[_task("movie_a")],
            skipped=[SkippedSource(source_path=movie_b.path, reason=reason)],
        ))

        result = await execute_gql(CREATE_MIGRATION, {"input": {
            "sourceVideoIds": [str(movie_a.id), str(movie_b.id)],
            "targetDirRelativePath": TARGET,
        }})

        assert_no_errors(result)
        data = result.data["createMigration"]
        assert [t["fileName"] for t in data["tasks"]] == ["movie_a"]
        assert data["skipped"] == [{"sourceVideoId": str(movie_b.id), "reason": reason}]

    async def test_a_video_that_cannot_move_is_skipped_not_an_error(
        self, execute_gql, mock_migration_service, mock_migration_dispatcher, video_factory,
    ):
        """
        Scenario: one video that cannot be migrated is reported, not raised
          Given video "movie_a"
          And a migration service that skips it with reason "already migrating"
          When createMigration is called for "movie_a" alone
          Then the response has no error
          And migrationId is null, no task is listed and "movie_a" is skipped with that reason
          And nothing is submitted to the migration queue
        """
        movie_a = await video_factory(name="movie_a")
        mock_migration_service.create = AsyncMock(return_value=MigrationCreation(
            migration_id=None,
            tasks=[],
            skipped=[SkippedSource(source_path=movie_a.path, reason="already migrating")],
        ))

        result = await execute_gql(CREATE_MIGRATION, {"input": {
            "sourceVideoIds": [str(movie_a.id)],
            "targetDirRelativePath": TARGET,
        }})

        assert_no_errors(result)
        data = result.data["createMigration"]
        assert (data["migrationId"], data["tasks"]) == (None, [])
        assert data["skipped"] == [{"sourceVideoId": str(movie_a.id), "reason": "already migrating"}]
        mock_migration_dispatcher.submit.assert_not_awaited()


class TestCancelMigration:
    async def test_cancelling_a_migration_returns_its_counts(
        self, execute_gql, mock_migration_service, mock_progress_publisher,
    ):
        """
        Scenario: the resolver cancels through the migration service and reports the counts
          Given a migration service whose cancel settles two queued tasks of migration "M"
          And whose summary of "M" then counts 2 tasks, both cancelled
          When cancelMigration is called for "M"
          Then the service was asked to cancel "M"
          And the result is "M"'s summary with 2 cancelled
          And the resolver publishes nothing itself
        """
        mock_migration_service.cancel = AsyncMock(return_value=["t1", "t2"])
        mock_migration_service.summarize = AsyncMock(return_value=_summary(cancelled=2))

        result = await execute_gql(CANCEL_MIGRATION, {"input": {"migrationId": MIGRATION_ID}})

        assert_no_errors(result)
        mock_migration_service.cancel.assert_awaited_once_with(MIGRATION_ID)
        data = result.data["cancelMigration"]
        assert (data["migrationId"], data["total"], data["cancelled"]) == (MIGRATION_ID, 2, 2)
        mock_progress_publisher.publish.assert_not_awaited()

    async def test_cancelling_an_unknown_migration_is_rejected(
        self, execute_gql, mock_migration_service,
    ):
        """
        Scenario: cancelling a migration no task carries
          Given a migration service whose cancel rejects "M" as not existing
          When cancelMigration is called for "M"
          Then the response carries an error saying the migration does not exist
        """
        mock_migration_service.cancel = AsyncMock(side_effect=InputValidationError(
            field="migration_id", issue="migration does not exist",
        ))

        result = await execute_gql(CANCEL_MIGRATION, {"input": {"migrationId": MIGRATION_ID}})

        assert_error_contains(result, "migration does not exist")


class TestRetryMigration:
    async def test_every_requeued_task_is_handed_to_the_queue(
        self, execute_gql, mock_migration_service, mock_migration_dispatcher,
    ):
        """
        Scenario: retrying a migration sends its requeued tasks
          Given a migration service whose retry requeues tasks "t1" and "t2" of migration "M"
          When retryMigration is called for "M"
          Then "t1" and "t2" are each submitted to the migration queue once
          And the result is the migration's summary
        """
        mock_migration_service.retry = AsyncMock(return_value=["t1", "t2"])
        mock_migration_service.summarize = AsyncMock(return_value=_summary(active=2))

        result = await execute_gql(RETRY_MIGRATION, {"input": {"migrationId": MIGRATION_ID}})

        assert_no_errors(result)
        assert mock_migration_dispatcher.submit.await_args_list == [call("t1"), call("t2")]
        assert result.data["retryMigration"]["active"] == 2


class TestCancelMigrationTask:
    async def test_cancelling_a_queued_task_goes_through_the_migration_service(
        self, execute_gql, mock_migration_service, mock_progress_publisher,
    ):
        """
        Scenario: one task is cancelled by the service that can also end its migration
          Given a migration service whose cancel_task settles task "T" as CANCELLED
          When cancelMigrationTask is called for "T"
          Then the service was asked to cancel "T"
          And the result is a success carrying "T" as CANCELLED
          And the resolver publishes nothing itself
        """
        mock_migration_service.cancel_task = AsyncMock(
            return_value=_task("movie", TaskStatus.CANCELLED)
        )

        result = await execute_gql(CANCEL_MIGRATION_TASK, {"input": {"taskId": TASK_ID}})

        assert_no_errors(result)
        mock_migration_service.cancel_task.assert_awaited_once_with(TASK_ID)
        data = result.data["cancelMigrationTask"]
        assert (data["success"], data["task"]["status"]) == (True, "CANCELLED")
        mock_progress_publisher.publish.assert_not_awaited()


class TestRetryMigrationTask:
    """Retry is a mutation, not a subscription: a reconnecting WebSocket client re-sends
    the subscriptions still in flight, and a retry sent twice reported a spurious error."""

    async def test_retrying_a_failed_task_returns_it_pending_and_submits_it_once(
        self, execute_gql, mock_migration_task_service, mock_migration_dispatcher,
    ):
        """
        Scenario: retrying a failed task queues it exactly once
          Given a task service whose prepare_retry resets task "T" to PENDING
            with resume_from COMMITTING
          When retryMigrationTask is called for "T"
          Then the result is a success carrying "T" as PENDING with no error message
          And "T" is reset before it is handed to the worker queue, and handed over once
        """
        reset = _task("movie", TaskStatus.PENDING)
        reset.resume_from = TaskStatus.COMMITTING
        calls: list[str] = []

        async def prepare_retry(task_id):
            calls.append("prepare_retry")
            return reset

        async def submit(task_id):
            calls.append("submit")

        mock_migration_task_service.prepare_retry = AsyncMock(side_effect=prepare_retry)
        mock_migration_dispatcher.submit = AsyncMock(side_effect=submit)

        result = await execute_gql(RETRY_MIGRATION_TASK, {"input": {"taskId": TASK_ID}})

        assert_no_errors(result)
        data = result.data["retryMigrationTask"]
        assert (data["success"], data["task"]["status"], data["task"]["errorMessage"]) == (
            True, "PENDING", None,
        )
        mock_migration_task_service.prepare_retry.assert_awaited_once_with(TASK_ID)
        mock_migration_dispatcher.submit.assert_awaited_once_with(TASK_ID)
        # The worker reads the resume point off the document, so it must be stored first.
        assert calls == ["prepare_retry", "submit"]

    async def test_retrying_a_task_that_is_not_failed_is_refused_without_submitting(
        self, execute_gql, mock_migration_task_service, mock_migration_dispatcher,
    ):
        """
        Scenario: retrying a task that is not failed is refused and queues nothing
          Given a task service whose prepare_retry rejects task "T" as not FAILED
          When retryMigrationTask is called for "T"
          Then the error names the rejection
          And nothing is handed to the worker queue
        """
        mock_migration_task_service.prepare_retry = AsyncMock(side_effect=InputValidationError(
            field="task_id", issue="only failed tasks can be retried, current status: PROCESSING",
        ))

        result = await execute_gql(RETRY_MIGRATION_TASK, {"input": {"taskId": TASK_ID}})

        assert_error_contains(result, "only failed tasks can be retried")
        mock_migration_dispatcher.submit.assert_not_awaited()


class TestRetiredFields:
    async def test_the_schema_no_longer_offers_the_single_file_and_batch_fields(self, execute_gql):
        """
        Scenario: every migration goes through one set of fields
          When the root Mutation and Subscription fields are listed
          Then none of createMigrationTask, migrationBatchPreflight, createMigrationBatch,
            cancelMigrationBatch, retryMigrationBatch, migrationProgressSubscription or
            migrationBatchProgress is among them
          And migrationPreflight, createMigration, cancelMigration, retryMigration,
            cancelMigrationTask, retryMigrationTask and migrationProgress are
        """
        result = await execute_gql(ROOT_FIELD_NAMES, {})

        assert_no_errors(result)
        names = {
            field["name"]
            for root in ("mutation", "subscription")
            for field in result.data[root]["fields"]
        }
        assert names.isdisjoint({
            "createMigrationTask", "migrationBatchPreflight", "createMigrationBatch",
            "cancelMigrationBatch", "retryMigrationBatch", "migrationProgressSubscription",
            "migrationBatchProgress",
        })
        assert {
            "migrationPreflight", "createMigration", "cancelMigration", "retryMigration",
            "cancelMigrationTask", "retryMigrationTask", "migrationProgress",
        } <= names
