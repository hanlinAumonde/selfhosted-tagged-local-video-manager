"""Unit tests for MigrationTaskService — preflight, create, cancel, execute, retry, is_file_locked."""

from beanie import PydanticObjectId

from pathlib import Path

import pytest

from src.features.migration.models.migration_task_model import MigrationTaskModel
from src.platform.jobs.task_model import TaskStatus
from src.features.catalog.models.video_model import VideoModel
from src.errors import InputValidationError
from src.platform.storage.absolute_path import AbsolutePath

pytestmark = pytest.mark.unit


# -----------------------------------------------------------------------
# helpers
# -----------------------------------------------------------------------

def _abs(handler_svc, category, pseudo, sub=None):
    handler = handler_svc.get_handler(category)
    return AbsolutePath.from_existing_path(
        path=handler.resolve_path(category, pseudo, sub),
        category=category,
        handler=handler,
    )


async def _collect(gen) -> list:
    result = []
    async for item in gen:
        result.append(item)
    return result


# =======================================================================
# preflight
# =======================================================================

class TestPreflight:
    async def test_valid_preflight(
        self, two_cat_task_svc, init_db, two_cat_handler_service, local_resource_dir,
    ):
        svc = two_cat_task_svc
        hs = two_cat_handler_service

        source = _abs(hs, "Test-category", "Test-resource", "/movie_a.mp4")
        target_dir = _abs(hs, "Target-category", "Target-resource", None)

        result = await svc.preflight(source, target_dir)
        assert result.valid is True
        assert result.source_file_size == 100
        assert result.conflict_exists is False
        assert result.same_location is False
        assert result.already_migrating is False
        assert result.error_message is None

    async def test_preflight_source_not_exist(
        self, two_cat_task_svc, init_db, two_cat_handler_service,
    ):
        svc = two_cat_task_svc
        hs = two_cat_handler_service

        source = _abs(hs, "Test-category", "Test-resource", "/nonexistent.mp4")
        target_dir = _abs(hs, "Target-category", "Target-resource", None)

        result = await svc.preflight(source, target_dir)
        assert result.valid is False
        assert "source file does not exist" in result.error_message

    async def test_preflight_same_location(
        self, two_cat_task_svc, init_db, two_cat_handler_service, local_resource_dir,
    ):
        svc = two_cat_task_svc
        hs = two_cat_handler_service

        source = _abs(hs, "Test-category", "Test-resource", "/movie_a.mp4")
        target_dir = _abs(hs, "Test-category", "Test-resource", None)

        result = await svc.preflight(source, target_dir)
        assert result.valid is False
        assert result.same_location is True
        assert "same" in result.error_message

    async def test_preflight_conflict_exists(
        self, two_cat_task_svc, init_db, two_cat_handler_service,
        local_resource_dir, target_dir,
    ):
        (target_dir / "movie_a.mp4").write_bytes(b"x" * 50)

        svc = two_cat_task_svc
        hs = two_cat_handler_service

        source = _abs(hs, "Test-category", "Test-resource", "/movie_a.mp4")
        target = _abs(hs, "Target-category", "Target-resource", None)

        result = await svc.preflight(source, target)
        assert result.valid is True
        assert result.conflict_exists is True

    async def test_preflight_already_migrating(
        self, two_cat_task_svc, init_db, two_cat_handler_service,
        task_factory, local_resource_dir,
    ):
        await task_factory(
            source_path="Test-category/Test-resource/movie_a.mp4",
            status=TaskStatus.PROCESSING,
        )

        svc = two_cat_task_svc
        hs = two_cat_handler_service

        source = _abs(hs, "Test-category", "Test-resource", "/movie_a.mp4")
        target_dir = _abs(hs, "Target-category", "Target-resource", None)

        result = await svc.preflight(source, target_dir)
        assert result.valid is False
        assert result.already_migrating is True

    async def test_preflight_space_available(
        self, two_cat_task_svc, init_db, two_cat_handler_service, local_resource_dir,
    ):
        svc = two_cat_task_svc
        hs = two_cat_handler_service

        source = _abs(hs, "Test-category", "Test-resource", "/movie_a.mp4")
        target_dir = _abs(hs, "Target-category", "Target-resource", None)

        result = await svc.preflight(source, target_dir)
        assert result.space_available is not None
        assert result.space_available > 0
        assert result.space_sufficient is True


# =======================================================================
# create_task
# =======================================================================

class TestCreateTask:
    async def test_create_task_basic(
        self, two_cat_task_svc, init_db, two_cat_handler_service, local_resource_dir,
    ):
        svc = two_cat_task_svc
        hs = two_cat_handler_service

        source = _abs(hs, "Test-category", "Test-resource", "/movie_a.mp4")
        target_dir = _abs(hs, "Target-category", "Target-resource", None)

        task = await svc.create_task(source, target_dir, conflict_strategy=None, migration_id=PydanticObjectId())
        assert task.status == TaskStatus.PENDING
        assert task.file_name == "movie_a"
        assert task.file_size == 100
        assert task.source_category == "Test-category"
        assert task.target_category == "Target-category"

    async def test_create_task_source_not_exist_raises(
        self, two_cat_task_svc, init_db, two_cat_handler_service,
    ):
        svc = two_cat_task_svc
        hs = two_cat_handler_service

        source = _abs(hs, "Test-category", "Test-resource", "/nonexistent.mp4")
        target_dir = _abs(hs, "Target-category", "Target-resource", None)

        with pytest.raises(InputValidationError, match="source file does not exist"):
            await svc.create_task(source, target_dir, conflict_strategy=None, migration_id=PydanticObjectId())

    async def test_create_task_conflict_overwrite(
        self, two_cat_task_svc, init_db, two_cat_handler_service,
        local_resource_dir, target_dir,
    ):
        (target_dir / "movie_a.mp4").write_bytes(b"old" * 10)

        svc = two_cat_task_svc
        hs = two_cat_handler_service

        source = _abs(hs, "Test-category", "Test-resource", "/movie_a.mp4")
        target = _abs(hs, "Target-category", "Target-resource", None)

        task = await svc.create_task(source, target, conflict_strategy="overwrite", migration_id=PydanticObjectId())
        assert task.conflict_strategy == "overwrite"
        assert task.renamed_target_path is None

    async def test_create_task_conflict_rename(
        self, two_cat_task_svc, init_db, two_cat_handler_service,
        local_resource_dir, target_dir,
    ):
        (target_dir / "movie_a.mp4").write_bytes(b"old" * 10)

        svc = two_cat_task_svc
        hs = two_cat_handler_service

        source = _abs(hs, "Test-category", "Test-resource", "/movie_a.mp4")
        target = _abs(hs, "Target-category", "Target-resource", None)

        task = await svc.create_task(source, target, conflict_strategy="rename", migration_id=PydanticObjectId())
        assert task.conflict_strategy == "rename"
        assert task.renamed_target_path is not None
        assert "(1)" in task.renamed_target_path

    async def test_create_task_conflict_skip_raises(
        self, two_cat_task_svc, init_db, two_cat_handler_service,
        local_resource_dir, target_dir,
    ):
        (target_dir / "movie_a.mp4").write_bytes(b"old" * 10)

        svc = two_cat_task_svc
        hs = two_cat_handler_service

        source = _abs(hs, "Test-category", "Test-resource", "/movie_a.mp4")
        target = _abs(hs, "Target-category", "Target-resource", None)

        with pytest.raises(InputValidationError, match="skip"):
            await svc.create_task(source, target, conflict_strategy="skip", migration_id=PydanticObjectId())

    async def test_create_task_conflict_no_strategy_raises(
        self, two_cat_task_svc, init_db, two_cat_handler_service,
        local_resource_dir, target_dir,
    ):
        (target_dir / "movie_a.mp4").write_bytes(b"old" * 10)

        svc = two_cat_task_svc
        hs = two_cat_handler_service

        source = _abs(hs, "Test-category", "Test-resource", "/movie_a.mp4")
        target = _abs(hs, "Target-category", "Target-resource", None)

        with pytest.raises(InputValidationError, match="no conflict strategy"):
            await svc.create_task(source, target, conflict_strategy=None, migration_id=PydanticObjectId())

    async def test_create_task_duplicate_raises(
        self, two_cat_task_svc, init_db, two_cat_handler_service,
        local_resource_dir,
    ):
        svc = two_cat_task_svc
        hs = two_cat_handler_service

        source = _abs(hs, "Test-category", "Test-resource", "/movie_a.mp4")
        target_dir = _abs(hs, "Target-category", "Target-resource", None)

        await svc.create_task(source, target_dir, conflict_strategy=None, migration_id=PydanticObjectId())
        with pytest.raises(InputValidationError, match="duplicate"):
            await svc.create_task(source, target_dir, conflict_strategy=None, migration_id=PydanticObjectId())


# =======================================================================
# cancel_task
# =======================================================================

class TestCancelTask:
    async def test_cancel_pending_task(
        self, two_cat_task_svc, init_db, task_factory,
    ):
        task = await task_factory(status=TaskStatus.PENDING)

        result = await two_cat_task_svc.cancel_task(str(task.id))
        refreshed = await MigrationTaskModel.get(task.id)
        assert refreshed.status == TaskStatus.CANCELLED

    async def test_cancel_nonexistent_raises(self, two_cat_task_svc, init_db):
        from bson import ObjectId
        with pytest.raises(InputValidationError, match="does not exist"):
            await two_cat_task_svc.cancel_task(str(ObjectId()))

    async def test_cancel_completed_raises(
        self, two_cat_task_svc, init_db, task_factory,
    ):
        task = await task_factory(status=TaskStatus.COMPLETED)

        with pytest.raises(InputValidationError, match="does not allow cancellation"):
            await two_cat_task_svc.cancel_task(str(task.id))


# =======================================================================
# run_task — full integration through all phases
# =======================================================================

class TestRunTask:
    # Scenario: each stage hands the task straight to the next
    #   Given a PENDING migration of "movie_a.mp4" from Test-category to Target-category
    #   When the worker runs it to the end
    #   Then the commit stage starts on a task stored as COMMITTING
    #   And the cleanup stage starts on a task stored as CLEANING_UP
    #   And the stored status ends COMPLETED
    async def test_each_stage_hands_the_task_straight_to_the_next(
        self, two_cat_machine, init_db, video_factory, task_factory, monkeypatch,
    ):
        machine = two_cat_machine
        await video_factory(name="movie_a", path="Test-category/Test-resource/movie_a.mp4")
        task = await task_factory(
            source_path="Test-category/Test-resource/movie_a.mp4",
            target_path="Target-category/Target-resource/movie_a.mp4",
        )
        stored_on_entry: dict[str, TaskStatus] = {}

        def record_entry(phase: str, run):
            async def wrapped(running):
                stored_on_entry[phase] = (await MigrationTaskModel.get(running.id)).status
                return await run(running)
            return wrapped

        monkeypatch.setattr(machine, "_execute_commit", record_entry("commit", machine._execute_commit))
        monkeypatch.setattr(machine, "_execute_cleanup", record_entry("cleanup", machine._execute_cleanup))

        await _collect(machine.run_task(str(task.id)))

        assert stored_on_entry == {
            "commit": TaskStatus.COMMITTING, "cleanup": TaskStatus.CLEANING_UP,
        }
        assert (await MigrationTaskModel.get(task.id)).status == TaskStatus.COMPLETED

    async def test_full_migration_flow(
        self, two_cat_task_svc, init_db, two_cat_handler_service,
        video_factory, local_resource_dir, target_dir,
    ):
        svc = two_cat_task_svc
        hs = two_cat_handler_service

        source_handler = hs.get_handler("Test-category")
        source_fs = str(local_resource_dir / "movie_a.mp4").replace("\\", "/")
        source_db = source_handler.convert_to_DB_format_path(source_fs)
        await video_factory(name="movie_a", path=source_db)

        source = _abs(hs, "Test-category", "Test-resource", "/movie_a.mp4")
        target = _abs(hs, "Target-category", "Target-resource", None)

        task = await svc.create_task(source, target, conflict_strategy=None, migration_id=PydanticObjectId())
        events = await _collect(svc.run_task(str(task.id)))

        assert len(events) >= 3

        refreshed = await MigrationTaskModel.get(task.id)
        assert refreshed.status == TaskStatus.COMPLETED

        assert not (local_resource_dir / "movie_a.mp4").exists()
        assert (target_dir / "movie_a.mp4").exists()
        assert (target_dir / "movie_a.mp4").read_bytes() == b"a" * 100

        target_handler = hs.get_handler("Target-category")
        target_fs = str(target_dir / "movie_a.mp4").replace("\\", "/")
        target_db = target_handler.convert_to_DB_format_path(target_fs)
        video = await VideoModel.find_one({"path": target_db})
        assert video is not None
        assert video.category == "Target-category"

    async def test_execute_nonexistent_task_is_a_noop(
        self, two_cat_task_svc, init_db,
    ):
        """A worker must not crash on a task that vanished; it just produces nothing."""
        from bson import ObjectId
        assert await _collect(two_cat_task_svc.run_task(str(ObjectId()))) == []

    async def test_execute_terminal_task_is_a_noop(
        self, two_cat_task_svc, init_db, task_factory,
    ):
        """Re-submitting a settled task must never re-run it."""
        task = await task_factory(status=TaskStatus.COMPLETED)
        assert await _collect(two_cat_task_svc.run_task(str(task.id))) == []

        refreshed = await MigrationTaskModel.get(task.id)
        assert refreshed.status == TaskStatus.COMPLETED

    async def test_cancelled_while_queued_settles_without_copying(
        self, two_cat_task_svc, init_db, task_factory,
    ):
        """A task cancelled before a worker picks it up must not start the copy."""
        svc = two_cat_task_svc
        task = await task_factory(status=TaskStatus.PENDING)
        await svc.cancel_task(str(task.id))

        events = await _collect(svc.run_task(str(task.id)))

        assert events == []
        refreshed = await MigrationTaskModel.get(task.id)
        assert refreshed.status == TaskStatus.CANCELLED

    async def test_resume_point_skips_earlier_phases(
        self, two_cat_task_svc, init_db, two_cat_handler_service,
        video_factory, local_resource_dir, target_dir, task_factory,
    ):
        """Resuming from CLEANING_UP must not re-copy nor re-touch the DB record."""
        svc = two_cat_task_svc
        hs = two_cat_handler_service

        source_handler = hs.get_handler("Test-category")
        source_fs = str(local_resource_dir / "movie_a.mp4").replace("\\", "/")
        source_db = source_handler.convert_to_DB_format_path(source_fs)

        target_handler = hs.get_handler("Target-category")
        target_fs = str(target_dir / "movie_a.mp4").replace("\\", "/")
        target_db = target_handler.convert_to_DB_format_path(target_fs)

        # Simulate a crash right after the commit: target file present, record moved.
        (target_dir / "movie_a.mp4").write_bytes(b"a" * 100)
        await video_factory(name="movie_a", path=target_db, category="Target-category")

        task = await task_factory(
            source_path=source_db,
            target_path=target_db,
            target_category="Target-category",
            resume_from=TaskStatus.CLEANING_UP,
            file_size=100,
        )

        await _collect(svc.run_task(str(task.id)))

        refreshed = await MigrationTaskModel.get(task.id)
        assert refreshed.status == TaskStatus.COMPLETED
        assert not (local_resource_dir / "movie_a.mp4").exists()
        assert (target_dir / "movie_a.mp4").read_bytes() == b"a" * 100

    async def test_migration_with_overwrite(
        self, two_cat_task_svc, init_db, two_cat_handler_service,
        video_factory, local_resource_dir, target_dir,
    ):
        svc = two_cat_task_svc
        hs = two_cat_handler_service

        source_handler = hs.get_handler("Test-category")
        source_fs = str(local_resource_dir / "movie_b.mp4").replace("\\", "/")
        source_db = source_handler.convert_to_DB_format_path(source_fs)
        await video_factory(name="movie_b", path=source_db)

        (target_dir / "movie_b.mp4").write_bytes(b"old" * 50)
        target_handler = hs.get_handler("Target-category")
        target_fs = str(target_dir / "movie_b.mp4").replace("\\", "/")
        target_db = target_handler.convert_to_DB_format_path(target_fs)
        await video_factory(
            name="movie_b_old", path=target_db, category="Target-category",
        )

        source = _abs(hs, "Test-category", "Test-resource", "/movie_b.mp4")
        target = _abs(hs, "Target-category", "Target-resource", None)

        task = await svc.create_task(source, target, conflict_strategy="overwrite", migration_id=PydanticObjectId())
        await _collect(svc.run_task(str(task.id)))

        refreshed = await MigrationTaskModel.get(task.id)
        assert refreshed.status == TaskStatus.COMPLETED

        assert (target_dir / "movie_b.mp4").read_bytes() == b"b" * 200

        videos = await VideoModel.find({"path": target_db}).to_list()
        assert len(videos) == 1
        assert videos[0].category == "Target-category"

    async def test_migration_with_rename(
        self, two_cat_task_svc, init_db, two_cat_handler_service,
        video_factory, local_resource_dir, target_dir,
    ):
        svc = two_cat_task_svc
        hs = two_cat_handler_service

        source_handler = hs.get_handler("Test-category")
        source_fs = str(local_resource_dir / "movie_a.mp4").replace("\\", "/")
        source_db = source_handler.convert_to_DB_format_path(source_fs)
        await video_factory(name="movie_a", path=source_db)

        (target_dir / "movie_a.mp4").write_bytes(b"existing")

        source = _abs(hs, "Test-category", "Test-resource", "/movie_a.mp4")
        target = _abs(hs, "Target-category", "Target-resource", None)

        task = await svc.create_task(source, target, conflict_strategy="rename", migration_id=PydanticObjectId())
        await _collect(svc.run_task(str(task.id)))

        assert (target_dir / "movie_a(1).mp4").exists()
        assert (target_dir / "movie_a(1).mp4").read_bytes() == b"a" * 100
        assert (target_dir / "movie_a.mp4").read_bytes() == b"existing"


# =======================================================================
# prepare_retry
# =======================================================================

class TestPrepareRetry:
    async def test_retry_failed_task(
        self, two_cat_task_svc, init_db, two_cat_handler_service,
        video_factory, local_resource_dir, target_dir, task_factory,
    ):
        svc = two_cat_task_svc
        hs = two_cat_handler_service

        source_handler = hs.get_handler("Test-category")
        source_fs = str(local_resource_dir / "movie_a.mp4").replace("\\", "/")
        source_db = source_handler.convert_to_DB_format_path(source_fs)
        await video_factory(name="movie_a", path=source_db)

        target_handler = hs.get_handler("Target-category")
        target_fs = str(target_dir / "movie_a.mp4").replace("\\", "/")
        target_db = target_handler.convert_to_DB_format_path(target_fs)

        task = await task_factory(
            source_path=source_db,
            target_path=target_db,
            target_category="Target-category",
            status=TaskStatus.FAILED,
            file_size=100,
            failed_step=TaskStatus.PROCESSING,
            error_message="previous failure",
        )

        returned = await svc.prepare_retry(str(task.id))
        assert returned.status == TaskStatus.PENDING
        assert returned.resume_from == TaskStatus.PROCESSING

        reset = await MigrationTaskModel.get(task.id)
        assert reset.status == TaskStatus.PENDING
        assert reset.error_message is None
        assert reset.failed_step is None

        events = await _collect(svc.run_task(str(task.id)))
        assert len(events) >= 1

        refreshed = await MigrationTaskModel.get(task.id)
        assert refreshed.status == TaskStatus.COMPLETED

    # Scenario: a task that failed in a stage is retried from that stage
    #   Given a FAILED migration task whose failed_step is <stage>
    #   When prepare_retry is called
    #   Then the reset task resumes from <stage>
    @pytest.mark.parametrize("stage", [TaskStatus.COMMITTING, TaskStatus.CLEANING_UP])
    async def test_retry_resumes_from_the_stage_that_failed(
        self, two_cat_task_svc, init_db, task_factory, stage,
    ):
        task = await task_factory(status=TaskStatus.FAILED, failed_step=stage.value)

        reset = await two_cat_task_svc.prepare_retry(str(task.id))

        assert reset.resume_from == stage

    async def test_retry_tolerates_unparsable_failed_step(
        self, two_cat_task_svc, init_db, task_factory,
    ):
        task = await task_factory(status=TaskStatus.FAILED, failed_step="garbage")
        reset = await two_cat_task_svc.prepare_retry(str(task.id))
        assert reset.resume_from == TaskStatus.PROCESSING

    async def test_retry_nonexistent_raises(self, two_cat_task_svc, init_db):
        from bson import ObjectId
        with pytest.raises(InputValidationError, match="does not exist"):
            await two_cat_task_svc.prepare_retry(str(ObjectId()))

    async def test_retry_non_failed_raises(
        self, two_cat_task_svc, init_db, task_factory,
    ):
        task = await task_factory(status=TaskStatus.PENDING)
        with pytest.raises(InputValidationError, match="only failed tasks"):
            await two_cat_task_svc.prepare_retry(str(task.id))


# =======================================================================
# plan_recovery — restart after the process died mid-task
# =======================================================================

class TestPlanRecovery:
    # Scenario: a migration resumes at the stage it stopped in; only a copy is undone
    #   Given a migration task left in <stage> by a dead worker
    #   And a file at its target path
    #   When plan_recovery runs
    #   Then the task is planned, stored as PENDING with resume_from <stage>
    #   And the target file is removed only when <stage> is PROCESSING, since only the
    #       copy can leave something partial behind
    @pytest.mark.parametrize(
        "stage,target_kept",
        [
            (TaskStatus.PROCESSING, False),
            (TaskStatus.COMMITTING, True),
            (TaskStatus.CLEANING_UP, True),
        ],
    )
    async def test_a_migration_resumes_at_the_stage_it_stopped_in(
        self, two_cat_task_svc, init_db, two_cat_handler_service,
        target_dir, task_factory, stage, target_kept,
    ):
        target_handler = two_cat_handler_service.get_handler("Target-category")
        target_fs = str(target_dir / "movie_a.mp4").replace("\\", "/")
        (target_dir / "movie_a.mp4").write_bytes(b"a" * 100)
        task = await task_factory(
            target_path=target_handler.convert_to_DB_format_path(target_fs),
            target_category="Target-category",
            status=stage,
        )

        plan = await two_cat_task_svc.plan_recovery()

        assert str(task.id) in plan
        refreshed = await MigrationTaskModel.get(task.id)
        assert refreshed.status == TaskStatus.PENDING
        assert refreshed.resume_from == stage
        assert (target_dir / "movie_a.mp4").exists() is target_kept

    @pytest.mark.parametrize(
        "status", [TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED]
    )
    async def test_terminal_tasks_are_left_alone(
        self, two_cat_task_svc, init_db, task_factory, status,
    ):
        task = await task_factory(status=status)
        plan = await two_cat_task_svc.plan_recovery()

        assert str(task.id) not in plan
        refreshed = await MigrationTaskModel.get(task.id)
        assert refreshed.status == status

    async def test_partial_target_is_cleaned_up(
        self, two_cat_task_svc, init_db, two_cat_handler_service,
        target_dir, task_factory,
    ):
        """A copy killed mid-flight leaves a truncated file that must not be kept."""
        target_handler = two_cat_handler_service.get_handler("Target-category")
        target_fs = str(target_dir / "partial.mp4").replace("\\", "/")
        target_db = target_handler.convert_to_DB_format_path(target_fs)
        (target_dir / "partial.mp4").write_bytes(b"half")

        task = await task_factory(
            target_path=target_db,
            target_category="Target-category",
            status=TaskStatus.PROCESSING,
            bytes_transferred=4,
        )

        await two_cat_task_svc.plan_recovery()

        assert not (target_dir / "partial.mp4").exists()
        refreshed = await MigrationTaskModel.get(task.id)
        assert refreshed.bytes_transferred == 0


# These lock lookups now live in test_migration_lock_provider.py, where they exercise
# the provider method the registry calls.


# =======================================================================
# is_file_locked
# =======================================================================

class TestIsFileLocked:
    async def test_no_tasks_not_locked(self, two_cat_task_svc, init_db):
        assert await two_cat_task_svc.is_file_locked("some/path") is False

    async def test_pending_task_locks_source(
        self, two_cat_task_svc, init_db, task_factory,
    ):
        await task_factory(
            source_path="Test-category/Test-resource/locked.mp4",
            status=TaskStatus.PENDING,
        )
        assert await two_cat_task_svc.is_file_locked(
            "Test-category/Test-resource/locked.mp4"
        ) is True

    async def test_completed_task_does_not_lock(
        self, two_cat_task_svc, init_db, task_factory,
    ):
        await task_factory(
            source_path="Test-category/Test-resource/done.mp4",
            status=TaskStatus.COMPLETED,
        )
        assert await two_cat_task_svc.is_file_locked(
            "Test-category/Test-resource/done.mp4"
        ) is False

    async def test_locks_target_path(
        self, two_cat_task_svc, init_db, task_factory,
    ):
        await task_factory(
            target_path="Target-category/Target-resource/target.mp4",
            status=TaskStatus.PROCESSING,
        )
        assert await two_cat_task_svc.is_file_locked(
            "Target-category/Target-resource/target.mp4"
        ) is True

    async def test_locks_renamed_target_path(
        self, two_cat_task_svc, init_db, task_factory,
    ):
        await task_factory(
            renamed_target_path="Target-category/Target-resource/movie_a(1).mp4",
            status=TaskStatus.PROCESSING,
        )
        assert await two_cat_task_svc.is_file_locked(
            "Target-category/Target-resource/movie_a(1).mp4"
        ) is True
