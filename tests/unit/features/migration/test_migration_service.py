"""A migration: N ordinary migration tasks sharing a ``migration_id``.

Tasks are plain ``MigrationTaskModel`` documents carrying a ``migration_id``, so path locks,
duplicate prevention and per-file retry all keep working unchanged. Nothing about the migration
is stored apart from its tasks: it exists while at least one task carries its id, and
its state is counted from them.

Fake tree (``local_resource_dir``)::

    movie_a.mp4         # 100 bytes
    movie_b.mp4         # 200 bytes
    subdir/movie_c.mp4  # 300 bytes
"""

import pytest
from beanie import PydanticObjectId

from src.errors import InputValidationError
from src.features.migration.services.migration_window import MigrationWindow
from src.features.migration.models.migration_task_model import MigrationTaskModel
from src.platform.jobs.task_model import TaskStatus
from src.platform.storage.absolute_path import AbsolutePath
from tests.unit.features.migration.migration_helpers import (
    SOURCE_ROOT,
    TARGET_ROOT,
    add_task,
    make_migration,
)

pytestmark = pytest.mark.unit


@pytest.fixture
def announcements(migration_svc):
    """What the migration service announces and refreshes, in the order it happens:
    progress frames as ``(task_id, status)``, a migration's end as ``("end", id)`` and a
    directory refresh as ``("refresh", path)``. Every call still goes through for real."""
    received: list[tuple[str, str]] = []
    publisher = migration_svc._publisher
    publish, publish_end = publisher.publish, publisher.publish_group_end
    dir_meta = migration_svc._tasks.dirMetadataService
    refresh = dir_meta.update_directory_metadata_forward

    async def recording_publish(frame, group_id):
        received.append((frame.task_id, frame.status))
        await publish(frame, group_id)

    async def recording_end(group_id):
        received.append(("end", group_id))
        await publish_end(group_id)

    async def recording_refresh(directory_path):
        received.append(("refresh", directory_path.DB_format_path()))
        await refresh(directory_path)

    publisher.publish = recording_publish
    publisher.publish_group_end = recording_end
    dir_meta.update_directory_metadata_forward = recording_refresh
    return received

UNKNOWN_MIGRATION = "507f1f77bcf86cd799439011"
#: An id nothing can carry, and an id no task carries.
MISSING_MIGRATIONS = ["not-an-object-id", UNKNOWN_MIGRATION]


async def _stored_legacy_batch_documents() -> int:
    """Documents in the collection batches used to be stored in."""
    database = MigrationTaskModel.get_pymongo_collection().database
    return await database["migration_batches"].count_documents({})


def _source(handler_service, relative: str) -> AbsolutePath:
    handler = handler_service.get_handler("Test-category")
    return AbsolutePath.from_existing_path(
        f"{SOURCE_ROOT}/{relative}", category="Test-category", handler=handler
    )


def _target_dir(handler_service) -> AbsolutePath:
    handler = handler_service.get_handler("Target-category")
    return AbsolutePath.from_existing_path(TARGET_ROOT, category="Target-category", handler=handler)


def _three_sources(handler_service) -> list[AbsolutePath]:
    return [
        _source(handler_service, "movie_a.mp4"),
        _source(handler_service, "movie_b.mp4"),
        _source(handler_service, "subdir/movie_c.mp4"),
    ]


async def _drain(gen) -> None:
    async for _ in gen:
        pass


class TestMigrationPreflight:
    async def test_preflight_reports_each_file_and_their_total_size(
        self, migration_svc, init_db, two_cat_handler_service,
    ):
        """
        Scenario: every file is checked and the sizes are added up
          Given videos "movie_a.mp4" (100 bytes), "movie_b.mp4" (200 bytes)
            and "subdir/movie_c.mp4" (300 bytes) in Test-category
          And an empty target directory in Target-category
          When the migration preflight runs for the three files into that directory
          Then it reports one result per file, each valid
          And the total size is 600 bytes
          And the migration is valid
        """
        result = await migration_svc.preflight(
            _three_sources(two_cat_handler_service), _target_dir(two_cat_handler_service)
        )

        assert [item.source_file_size for item in result.items] == [100, 200, 300]
        assert all(item.valid for item in result.items)
        assert result.total_size == 600
        assert result.valid is True

    async def test_files_that_fit_one_by_one_but_not_together_are_insufficient(
        self, migration_svc, init_db, two_cat_handler_service, monkeypatch,
    ):
        """
        Scenario: the target has room for each file but not for all of them
          Given videos "movie_a.mp4" (100 bytes), "movie_b.mp4" (200 bytes)
            and "subdir/movie_c.mp4" (300 bytes)
          And the target directory reports 400 bytes available
          When the migration preflight runs for the three files into that directory
          Then each file's own result is valid
          But the migration's space is reported insufficient
          And the migration is not valid
        """
        target_handler = two_cat_handler_service.get_handler("Target-category")

        async def four_hundred_bytes(path):
            return 400

        monkeypatch.setattr(target_handler, "get_available_space", four_hundred_bytes)

        result = await migration_svc.preflight(
            _three_sources(two_cat_handler_service), _target_dir(two_cat_handler_service)
        )

        assert all(item.valid for item in result.items)
        assert result.space_available == 400
        assert result.space_sufficient is False
        assert result.valid is False

    async def test_a_file_already_migrating_makes_the_migration_invalid(
        self, migration_svc, init_db, two_cat_handler_service, task_factory,
    ):
        """
        Scenario: one file of the migration is already on its way out
          Given videos "movie_a.mp4" and "movie_b.mp4"
          And "movie_b.mp4" is the source of a PROCESSING migration task
          When the migration preflight runs for both files
          Then the result for "movie_a.mp4" is valid
          And the result for "movie_b.mp4" reports already_migrating
          And the migration is not valid
        """
        await task_factory(
            source_path=f"{SOURCE_ROOT}/movie_b.mp4",
            target_path=f"{TARGET_ROOT}/elsewhere/movie_b.mp4",
            status=TaskStatus.PROCESSING,
        )
        sources = [
            _source(two_cat_handler_service, "movie_a.mp4"),
            _source(two_cat_handler_service, "movie_b.mp4"),
        ]

        result = await migration_svc.preflight(sources, _target_dir(two_cat_handler_service))

        movie_a, movie_b = result.items
        assert movie_a.valid is True
        assert movie_b.already_migrating is True
        assert result.valid is False


class TestCreateMigration:
    async def test_creates_tasks_sharing_one_migration_id_and_stores_no_migration_document(
        self, migration_svc, init_db, two_cat_handler_service, task_factory,
    ):
        """
        Scenario: a migration over videos in different states is only its tasks
          Given videos "movie_a.mp4", "movie_b.mp4" and "subdir/movie_c.mp4"
          And "movie_b.mp4" is already the source of a PROCESSING migration outside any migration
          When a migration is created for the three files into the Target-category directory
          Then PENDING tasks are stored for "movie_a.mp4" and "movie_c.mp4"
          And both carry the migration id returned, and their targets are in that directory
          And "movie_b.mp4" is reported as skipped with a reason
          And no migration document is stored
        """
        await task_factory(
            source_path=f"{SOURCE_ROOT}/movie_b.mp4",
            target_path=f"{TARGET_ROOT}/elsewhere/movie_b.mp4",
            status=TaskStatus.PROCESSING,
        )

        creation = await migration_svc.create(
            _three_sources(two_cat_handler_service), _target_dir(two_cat_handler_service), None
        )

        assert creation.migration_id is not None
        tasks = await MigrationTaskModel.find(
            MigrationTaskModel.migration_id == PydanticObjectId(creation.migration_id)
        ).to_list()
        assert sorted(c.target_path for c in tasks) == [
            f"{TARGET_ROOT}/movie_a.mp4",
            f"{TARGET_ROOT}/movie_c.mp4",
        ]
        assert {c.status for c in tasks} == {TaskStatus.PENDING}
        assert sorted(str(t.id) for t in creation.tasks) == sorted(str(c.id) for c in tasks)
        assert [s.source_path for s in creation.skipped] == [f"{SOURCE_ROOT}/movie_b.mp4"]
        assert creation.skipped[0].reason
        assert await _stored_legacy_batch_documents() == 0

    async def test_file_already_migrating_is_skipped_and_the_rest_are_created(
        self, migration_svc, init_db, two_cat_handler_service, task_factory,
    ):
        """
        Scenario: a file that already has an active task is skipped, not fatal
          Given videos "movie_a.mp4", "movie_b.mp4" and "subdir/movie_c.mp4"
          And "movie_b.mp4" is the source of a PENDING migration task outside any migration
          When a migration is created for the three files
          Then the migration has tasks for "movie_a.mp4" and "movie_c.mp4"
          And "movie_b.mp4" is reported as skipped with a reason
          And the existing task for "movie_b.mp4" is left untouched, in its own migration
        """
        existing = await task_factory(
            source_path=f"{SOURCE_ROOT}/movie_b.mp4",
            target_path=f"{TARGET_ROOT}/elsewhere/movie_b.mp4",
        )

        creation = await migration_svc.create(
            _three_sources(two_cat_handler_service), _target_dir(two_cat_handler_service), None
        )

        assert sorted(t.source_path for t in creation.tasks) == [
            f"{SOURCE_ROOT}/movie_a.mp4",
            f"{SOURCE_ROOT}/subdir/movie_c.mp4",
        ]
        assert [s.source_path for s in creation.skipped] == [f"{SOURCE_ROOT}/movie_b.mp4"]
        assert creation.skipped[0].reason
        untouched = await MigrationTaskModel.get(existing.id)
        assert untouched.migration_id == existing.migration_id
        assert untouched.target_path == f"{TARGET_ROOT}/elsewhere/movie_b.mp4"

    async def test_conflict_with_skip_strategy_skips_only_that_file(
        self, migration_svc, init_db, two_cat_handler_service, target_dir,
    ):
        """
        Scenario: under the skip strategy only the conflicting file is left out
          Given videos "movie_a.mp4" and "movie_b.mp4"
          And the target directory already holds a file named "movie_a.mp4"
          When a migration is created for both files with conflict strategy "skip"
          Then the migration has one task, for "movie_b.mp4"
          And "movie_a.mp4" is reported as skipped
        """
        (target_dir / "movie_a.mp4").write_bytes(b"older")
        sources = [
            _source(two_cat_handler_service, "movie_a.mp4"),
            _source(two_cat_handler_service, "movie_b.mp4"),
        ]

        creation = await migration_svc.create(sources, _target_dir(two_cat_handler_service), "skip")

        assert [t.source_path for t in creation.tasks] == [f"{SOURCE_ROOT}/movie_b.mp4"]
        assert [s.source_path for s in creation.skipped] == [f"{SOURCE_ROOT}/movie_a.mp4"]

    async def test_rename_strategy_renames_only_the_conflicting_file(
        self, migration_svc, init_db, two_cat_handler_service, target_dir,
    ):
        """
        Scenario: under the rename strategy each conflicting file gets a free name
          Given videos "movie_a.mp4" and "movie_b.mp4"
          And the target directory already holds a file named "movie_a.mp4"
          When a migration is created for both files with conflict strategy "rename"
          Then the task for "movie_a.mp4" targets "movie_a(1).mp4"
          And the task for "movie_b.mp4" targets "movie_b.mp4"
        """
        (target_dir / "movie_a.mp4").write_bytes(b"older")
        sources = [
            _source(two_cat_handler_service, "movie_a.mp4"),
            _source(two_cat_handler_service, "movie_b.mp4"),
        ]

        creation = await migration_svc.create(sources, _target_dir(two_cat_handler_service), "rename")

        targets = {t.source_path: t.target_path for t in creation.tasks}
        assert targets == {
            f"{SOURCE_ROOT}/movie_a.mp4": f"{TARGET_ROOT}/movie_a(1).mp4",
            f"{SOURCE_ROOT}/movie_b.mp4": f"{TARGET_ROOT}/movie_b.mp4",
        }

    async def test_no_creatable_file_leaves_no_migration_behind(
        self, migration_svc, init_db, two_cat_handler_service, task_factory,
    ):
        """
        Scenario: when every file is skipped there is no migration
          Given videos "movie_a.mp4" and "movie_b.mp4"
          And both are sources of active migration tasks outside any migration
          When a migration is created for both files
          Then no migration id is returned
          And no task beyond the two existing ones is stored, and no migration document either
          And both files are reported as skipped
        """
        for name, status in (("movie_a", TaskStatus.PENDING), ("movie_b", TaskStatus.PROCESSING)):
            await task_factory(
                source_path=f"{SOURCE_ROOT}/{name}.mp4",
                target_path=f"{TARGET_ROOT}/elsewhere/{name}.mp4",
                status=status,
            )
        sources = [
            _source(two_cat_handler_service, "movie_a.mp4"),
            _source(two_cat_handler_service, "movie_b.mp4"),
        ]

        creation = await migration_svc.create(sources, _target_dir(two_cat_handler_service), None)

        assert creation.migration_id is None
        assert await MigrationTaskModel.count() == 2
        assert await _stored_legacy_batch_documents() == 0
        assert len(creation.skipped) == 2


class TestMigrationSummary:
    async def test_summary_counts_tasks_by_outcome(self, migration_svc, task_factory):
        """
        Scenario: the migration's state is counted from its tasks
          Given a migration whose tasks are one PENDING, one PROCESSING, one COMPLETED,
            one FAILED and one CANCELLED
          And a migration task outside the migration that is COMPLETED
          When the migration is summarized
          Then the summary reports total 5, active 2, completed 1, failed 1, cancelled 1
          And the summary is not settled
        """
        migration = make_migration()
        for name, status in (
            ("a", TaskStatus.PENDING),
            ("b", TaskStatus.PROCESSING),
            ("c", TaskStatus.COMPLETED),
            ("d", TaskStatus.FAILED),
            ("e", TaskStatus.CANCELLED),
        ):
            await add_task(task_factory, migration, name, status)
        await task_factory(
            source_path=f"{SOURCE_ROOT}/outsider.mp4",
            target_path=f"{TARGET_ROOT}/outsider.mp4",
            status=TaskStatus.COMPLETED,
        )

        summary = await migration_svc.summarize(str(migration.id))

        assert (summary.total, summary.active, summary.completed, summary.failed, summary.cancelled) == (5, 2, 1, 1, 1)
        assert summary.settled is False

    async def test_summary_of_a_migration_whose_tasks_all_ended_is_settled(self, migration_svc, task_factory):
        """
        Scenario: a migration is settled once no task is still active
          Given a migration whose tasks are one COMPLETED, one FAILED and one CANCELLED
          When the migration is summarized
          Then the summary reports active 0
          And the summary is settled
        """
        migration = make_migration()
        for name, status in (("a", TaskStatus.COMPLETED), ("b", TaskStatus.FAILED), ("c", TaskStatus.CANCELLED)):
            await add_task(task_factory, migration, name, status)

        summary = await migration_svc.summarize(str(migration.id))

        assert summary.active == 0
        assert summary.settled is True

    @pytest.mark.parametrize("migration_id", MISSING_MIGRATIONS)
    async def test_summary_of_a_migration_no_task_carries_is_none(
        self, migration_svc, init_db, task_factory, migration_id,
    ):
        """
        Scenario: a migration id no task carries is no migration
          Given a migration task outside any migration
          And a migration id that is malformed, or that no task carries
          When that migration is summarized
          Then the summary is None
        """
        await task_factory()

        assert await migration_svc.summarize(migration_id) is None


class TestCancelMigration:
    async def test_cancel_settles_queued_tasks_and_flags_running_ones(self, migration_svc, task_factory):
        """
        Scenario: cancelling a migration cancels each unfinished task its own way
          Given a migration with tasks "movie_a.mp4" PENDING, "movie_b.mp4" PROCESSING
            and "movie_c.mp4" COMPLETED
          When the migration is cancelled
          Then "movie_a.mp4" is stored as CANCELLED
          And "movie_b.mp4" is still PROCESSING with cancel_requested True
          And "movie_c.mp4" is still COMPLETED
          And the ids of the settled tasks are reported as ["movie_a.mp4"'s id]
        """
        migration = make_migration()
        queued = await add_task(task_factory, migration, "movie_a", TaskStatus.PENDING)
        running = await add_task(task_factory, migration, "movie_b", TaskStatus.PROCESSING)
        done = await add_task(task_factory, migration, "movie_c", TaskStatus.COMPLETED, sub_dir="subdir/")

        settled = await migration_svc.cancel(str(migration.id))

        assert (await MigrationTaskModel.get(queued.id)).status == TaskStatus.CANCELLED
        stored_running = await MigrationTaskModel.get(running.id)
        assert stored_running.status == TaskStatus.PROCESSING
        assert stored_running.cancel_requested is True
        assert (await MigrationTaskModel.get(done.id)).status == TaskStatus.COMPLETED
        assert settled == [str(queued.id)]

    async def test_tasks_past_the_copy_are_left_to_finish(self, migration_svc, task_factory):
        """
        Scenario: a task that can no longer be cancelled does not stop the others
          Given a migration with tasks "movie_a.mp4" COMMITTING and "movie_b.mp4" PENDING
          When the migration is cancelled
          Then "movie_a.mp4" is still COMMITTING with cancel_requested False
          And "movie_b.mp4" is stored as CANCELLED
        """
        migration = make_migration()
        committing = await add_task(task_factory, migration, "movie_a", TaskStatus.COMMITTING)
        queued = await add_task(task_factory, migration, "movie_b", TaskStatus.PENDING)

        await migration_svc.cancel(str(migration.id))

        stored = await MigrationTaskModel.get(committing.id)
        assert stored.status == TaskStatus.COMMITTING
        assert stored.cancel_requested is False
        assert (await MigrationTaskModel.get(queued.id)).status == TaskStatus.CANCELLED

    @pytest.mark.parametrize("migration_id", MISSING_MIGRATIONS)
    async def test_cancelling_a_migration_no_task_carries_is_rejected(
        self, migration_svc, init_db, task_factory, migration_id,
    ):
        """
        Scenario: cancelling a migration id no task carries
          Given a migration task outside any migration
          And a migration id that is malformed, or that no task carries
          When that migration is cancelled
          Then InputValidationError says the migration does not exist
        """
        await task_factory()

        with pytest.raises(InputValidationError, match="migration does not exist"):
            await migration_svc.cancel(migration_id)


class TestRetryMigration:
    async def test_retry_requeues_only_failed_tasks(self, migration_svc, task_factory):
        """
        Scenario: retrying a migration retries its failed tasks and nothing else
          Given a migration with tasks "movie_a.mp4" FAILED at COMMITTING,
            "movie_b.mp4" FAILED at PROCESSING and "movie_c.mp4" COMPLETED
          When the migration is retried
          Then "movie_a.mp4" is stored as PENDING with resume_from COMMITTING
          And "movie_b.mp4" is stored as PENDING with resume_from PROCESSING
          And "movie_c.mp4" is still COMPLETED
          And the ids of "movie_a.mp4" and "movie_b.mp4" are reported as requeued
        """
        migration = make_migration()
        failed_commit = await add_task(
            task_factory, migration, "movie_a", TaskStatus.FAILED, failed_step=TaskStatus.COMMITTING.value
        )
        failed_copy = await add_task(
            task_factory, migration, "movie_b", TaskStatus.FAILED, failed_step=TaskStatus.PROCESSING.value
        )
        done = await add_task(task_factory, migration, "movie_c", TaskStatus.COMPLETED, sub_dir="subdir/")

        requeued = await migration_svc.retry(str(migration.id))

        stored_a = await MigrationTaskModel.get(failed_commit.id)
        assert (stored_a.status, stored_a.resume_from) == (TaskStatus.PENDING, TaskStatus.COMMITTING)
        stored_b = await MigrationTaskModel.get(failed_copy.id)
        assert (stored_b.status, stored_b.resume_from) == (TaskStatus.PENDING, TaskStatus.PROCESSING)
        assert (await MigrationTaskModel.get(done.id)).status == TaskStatus.COMPLETED
        assert sorted(requeued) == sorted([str(failed_commit.id), str(failed_copy.id)])

    @pytest.mark.parametrize("migration_id", MISSING_MIGRATIONS)
    async def test_retrying_a_migration_no_task_carries_is_rejected(
        self, migration_svc, init_db, task_factory, migration_id,
    ):
        """
        Scenario: retrying a migration id no task carries
          Given a migration task outside any migration
          And a migration id that is malformed, or that no task carries
          When that migration is retried
          Then InputValidationError says the migration does not exist
        """
        await task_factory()

        with pytest.raises(InputValidationError, match="migration does not exist"):
            await migration_svc.retry(migration_id)


class TestNextToDispatch:
    async def test_picks_the_oldest_pending_tasks_that_are_not_held(self, migration_svc, task_factory):
        """
        Scenario: choosing which tasks to send next
          Given a migration with tasks created in order:
            "a" COMPLETED, "b" PENDING, "c" PENDING, "d" PENDING, "e" CANCELLED
          And a PENDING migration task outside the migration
          When the next 2 tasks are requested, excluding "b" which is already held
          Then "c" and "d" are returned, in that order
        """
        migration = make_migration()
        tasks = {}
        for name, status in (
            ("a", TaskStatus.COMPLETED),
            ("b", TaskStatus.PENDING),
            ("c", TaskStatus.PENDING),
            ("d", TaskStatus.PENDING),
            ("e", TaskStatus.CANCELLED),
        ):
            tasks[name] = await add_task(task_factory, migration, name, status)
        await task_factory(
            source_path=f"{SOURCE_ROOT}/outsider.mp4", target_path=f"{TARGET_ROOT}/outsider.mp4"
        )

        picked = await migration_svc.next_to_dispatch(
            str(migration.id), held={str(tasks["b"].id)}, limit=2
        )

        assert picked == [str(tasks["c"].id), str(tasks["d"].id)]


class TestDirectoryMetadataSettledOnce:
    async def test_a_migration_task_does_not_refresh_directory_metadata_itself(
        self, two_cat_task_svc, refreshed_dirs, task_factory, video_factory,
        local_resource_dir, target_dir,
    ):
        """
        Scenario: a task leaves the directory refresh to its migration
          Given a migration with one PENDING task migrating "movie_a.mp4" to Target-category
          When that task runs to COMPLETED
          Then the target file exists and the source file is gone
          And no directory metadata was refreshed
        """
        await video_factory(name="movie_a", path=f"{SOURCE_ROOT}/movie_a.mp4")
        migration = make_migration()
        task = await add_task(task_factory, migration, "movie_a")

        await _drain(two_cat_task_svc.run_task(str(task.id)))

        assert (await MigrationTaskModel.get(task.id)).status == TaskStatus.COMPLETED
        assert (target_dir / "movie_a.mp4").exists()
        assert not (local_resource_dir / "movie_a.mp4").exists()
        assert refreshed_dirs == []

    async def test_a_migration_of_one_file_does_not_refresh_directory_metadata_itself(
        self, two_cat_task_svc, refreshed_dirs, task_factory, video_factory,
    ):
        """
        Scenario: even a migration's only task leaves the directory refresh to settle
          Given a migration of one file, "movie_a.mp4", whose task is PENDING
          When that task runs to COMPLETED
          Then no directory metadata was refreshed
        """
        await video_factory(name="movie_a", path=f"{SOURCE_ROOT}/movie_a.mp4")
        task = await add_task(task_factory, make_migration(), "movie_a")

        await _drain(two_cat_task_svc.run_task(str(task.id)))

        assert (await MigrationTaskModel.get(task.id)).status == TaskStatus.COMPLETED
        assert refreshed_dirs == []

    async def test_settling_a_finished_migration_refreshes_each_directory_once(
        self, migration_svc, refreshed_dirs, task_factory,
    ):
        """
        Scenario: the directories a migration touched are refreshed once each
          Given a migration whose tasks moved "movie_a.mp4" and "movie_b.mp4" from the
            Test-resource root and "subdir/movie_c.mp4" from "subdir", all COMPLETED,
            into one target directory
          When the migration is settled
          Then the Test-resource root, "subdir" and the target directory are each
            refreshed exactly once
        """
        migration = make_migration()
        await add_task(task_factory, migration, "movie_a", TaskStatus.COMPLETED)
        await add_task(task_factory, migration, "movie_b", TaskStatus.COMPLETED)
        await add_task(task_factory, migration, "movie_c", TaskStatus.COMPLETED, sub_dir="subdir/")

        await migration_svc.settle(str(migration.id))

        assert sorted(refreshed_dirs) == sorted([
            ("Test-category", SOURCE_ROOT),
            ("Test-category", f"{SOURCE_ROOT}/subdir"),
            ("Target-category", TARGET_ROOT),
        ])

    async def test_settling_skips_the_source_directories_of_tasks_that_did_not_move(
        self, migration_svc, refreshed_dirs, task_factory,
    ):
        """
        Scenario: only completed tasks moved anything
          Given a migration whose tasks are "movie_a.mp4" from the root COMPLETED
            and "subdir/movie_c.mp4" from "subdir" CANCELLED
          When the migration is settled
          Then the root and the target directory are refreshed
          And "subdir" is not refreshed
        """
        migration = make_migration()
        await add_task(task_factory, migration, "movie_a", TaskStatus.COMPLETED)
        await add_task(task_factory, migration, "movie_c", TaskStatus.CANCELLED, sub_dir="subdir/")

        await migration_svc.settle(str(migration.id))

        assert sorted(refreshed_dirs) == sorted([
            ("Test-category", SOURCE_ROOT),
            ("Target-category", TARGET_ROOT),
        ])

    async def test_settling_an_unfinished_migration_refreshes_nothing(
        self, migration_svc, refreshed_dirs, task_factory,
    ):
        """
        Scenario: a migration with an active task is not settled yet
          Given a migration whose tasks are "movie_a.mp4" COMPLETED and "movie_b.mp4" PROCESSING
          When the migration is settled
          Then no directory metadata is refreshed
        """
        migration = make_migration()
        await add_task(task_factory, migration, "movie_a", TaskStatus.COMPLETED)
        await add_task(task_factory, migration, "movie_b", TaskStatus.PROCESSING)

        await migration_svc.settle(str(migration.id))

        assert refreshed_dirs == []


class TestAnnouncingTheEnd:
    async def test_settling_a_finished_migration_announces_its_end_after_the_refresh(
        self, migration_svc, announcements, task_factory,
    ):
        """
        Scenario: a migration's end is announced only once its directories are fresh
          Given a migration whose tasks moved "movie_a.mp4" COMPLETED and "movie_c.mp4" CANCELLED
          When the migration is settled
          Then the source root and the target directory are refreshed
          And after both refreshes, the end of that migration is published exactly once
        """
        migration = make_migration()
        await add_task(task_factory, migration, "movie_a", TaskStatus.COMPLETED)
        await add_task(task_factory, migration, "movie_c", TaskStatus.CANCELLED, sub_dir="subdir/")

        await migration_svc.settle(str(migration.id))

        received = announcements
        assert sorted(received[:2]) == sorted([("refresh", SOURCE_ROOT), ("refresh", TARGET_ROOT)])
        assert received[2:] == [("end", str(migration.id))]

    async def test_settling_an_unfinished_migration_announces_nothing(
        self, migration_svc, announcements, task_factory,
    ):
        """
        Scenario: a migration with an active task has not ended
          Given a migration whose tasks are "movie_a.mp4" COMPLETED and "movie_b.mp4" PENDING
          When the migration is settled
          Then nothing is refreshed and nothing is published
        """
        migration = make_migration()
        await add_task(task_factory, migration, "movie_a", TaskStatus.COMPLETED)
        await add_task(task_factory, migration, "movie_b", TaskStatus.PENDING)

        await migration_svc.settle(str(migration.id))

        assert announcements == []

    async def test_cancelling_a_migration_with_only_queued_tasks_ends_it(
        self, migration_svc, announcements, task_factory,
    ):
        """
        Scenario: no worker will end a migration whose remaining tasks were all queued
          Given a migration with "movie_a.mp4" COMPLETED and "movie_b.mp4", "movie_c.mp4" PENDING
          When the migration is cancelled
          Then a CANCELLED frame is published for "movie_b.mp4" and for "movie_c.mp4"
          And after them, the directories of "movie_a.mp4" are refreshed
          And then the end of that migration is published
        """
        migration = make_migration()
        await add_task(task_factory, migration, "movie_a", TaskStatus.COMPLETED)
        b = await add_task(task_factory, migration, "movie_b", TaskStatus.PENDING)
        c = await add_task(task_factory, migration, "movie_c", TaskStatus.PENDING, sub_dir="subdir/")

        await migration_svc.cancel(str(migration.id))

        received = announcements
        assert sorted(received[:2]) == sorted([(str(b.id), "CANCELLED"), (str(c.id), "CANCELLED")])
        assert sorted(received[2:4]) == sorted([("refresh", SOURCE_ROOT), ("refresh", TARGET_ROOT)])
        assert received[4:] == [("end", str(migration.id))]

    async def test_cancelling_a_migration_with_a_running_task_leaves_its_end_to_the_worker(
        self, migration_svc, announcements, task_factory,
    ):
        """
        Scenario: a running task will end the migration from the worker
          Given a migration with "movie_a.mp4" PROCESSING and "movie_b.mp4" PENDING
          When the migration is cancelled
          Then a CANCELLED frame is published for "movie_b.mp4"
          And nothing is refreshed and no end is published
        """
        migration = make_migration()
        await add_task(task_factory, migration, "movie_a", TaskStatus.PROCESSING)
        b = await add_task(task_factory, migration, "movie_b", TaskStatus.PENDING)

        await migration_svc.cancel(str(migration.id))

        assert announcements == [(str(b.id), "CANCELLED")]

    async def test_cancelling_the_queued_task_of_a_one_file_migration_ends_the_migration(
        self, migration_svc, announcements, task_factory,
    ):
        """
        Scenario: cancelling one queued task can be what ends its migration
          Given a migration of one file, "movie_a.mp4", whose task is PENDING
          When that task is cancelled
          Then it is stored as CANCELLED
          And a CANCELLED frame is published for it, followed by the end of its migration
        """
        migration = make_migration()
        task = await add_task(task_factory, migration, "movie_a", TaskStatus.PENDING)

        cancelled = await migration_svc.cancel_task(str(task.id))

        assert cancelled.status == TaskStatus.CANCELLED
        assert announcements == [(str(task.id), "CANCELLED"), ("end", str(migration.id))]

    async def test_cancelling_a_running_task_announces_nothing_yet(
        self, migration_svc, announcements, task_factory,
    ):
        """
        Scenario: a running task only asked to stop is announced by its worker
          Given a migration of one file, "movie_a.mp4", whose task is PROCESSING
          When that task is cancelled
          Then it is still PROCESSING with cancel_requested True
          And nothing is published
        """
        task = await add_task(task_factory, make_migration(), "movie_a", TaskStatus.PROCESSING)

        flagged = await migration_svc.cancel_task(str(task.id))

        assert (flagged.status, flagged.cancel_requested) == (TaskStatus.PROCESSING, True)
        assert announcements == []


class TestMigrationWindow:
    def test_admits_two_tasks_of_a_migration_and_refuses_the_third(self):
        """
        Scenario: at most two tasks of one migration are held at a time
          Given an empty migration window
          When tasks "a", "b" and "c" of migration "B" ask to be admitted in that order
          Then "a" and "b" are admitted
          And "c" is refused
        """
        window = MigrationWindow(2)

        assert [window.admit("B", task) for task in ("a", "b", "c")] == [True, True, False]

    def test_a_redelivery_of_an_admitted_task_is_refused(self):
        """
        Scenario: a second delivery of a held task is not a second holder
          Given a migration window holding task "a" of migration "B"
          When task "a" of migration "B" asks to be admitted again
          Then it is refused
          And the window still holds only "a" for migration "B"
        """
        window = MigrationWindow(2)
        window.admit("B", "a")

        assert window.admit("B", "a") is False
        assert window.held("B") == {"a"}

    def test_releasing_a_task_frees_its_place(self):
        """
        Scenario: a released place goes to the next task
          Given a migration window holding tasks "a" and "b" of migration "B"
          When "a" is released and then "c" asks to be admitted
          Then "c" is admitted
          And the window holds "b" and "c" for migration "B"
        """
        window = MigrationWindow(2)
        window.admit("B", "a")
        window.admit("B", "b")

        window.release("B", "a")

        assert window.admit("B", "c") is True
        assert window.held("B") == {"b", "c"}

    def test_windows_of_different_migrationes_are_independent(self):
        """
        Scenario: one busy migration does not hold up another
          Given a migration window holding tasks "a" and "b" of migration "B1"
          When task "x" of migration "B2" asks to be admitted
          Then "x" is admitted
        """
        window = MigrationWindow(2)
        window.admit("B1", "a")
        window.admit("B1", "b")

        assert window.admit("B2", "x") is True
