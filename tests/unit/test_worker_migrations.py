"""The migration worker running migration tasks: the window, the hand-off to the next
task, the migration progress channel and the one directory refresh at the end.

The web process sends every task of a migration at once; the worker only lets two of them
run at a time and leaves the rest PENDING. A dropped delivery costs one document read, so
it never holds up a migration queued behind another.
"""

import asyncio
import json

import pytest

from src.config import Settings
from src.features.migration.models.migration_task_model import MigrationTaskModel
from src.platform.jobs.task_model import TaskStatus
from tests.unit.features.migration.migration_helpers import (
    SOURCE_ROOT,
    TARGET_ROOT,
    add_task,
    make_migration,
    record_directory_refreshes,
)
from tests.broker_helpers import RecordingBroker
from tests.unit.test_worker import redis, redis_service, worker_factory  # noqa: F401  (fixtures)

pytestmark = pytest.mark.unit


@pytest.fixture
def worker_settings(two_category_settings: Settings, redis_url: str, monkeypatch) -> Settings:
    # Enough copy slots per disk that two tasks of a migration really copy side by side;
    # otherwise the second one waits for the disk and the window is never what holds it back.
    payload = two_category_settings.model_dump()
    payload["redis"]["url"] = redis_url
    payload["redis"]["key_prefix"] = "worker-test"
    payload["tasks"]["slots_per_device"] = {"local_fs": 4, "s3": 4}
    settings = Settings.model_validate(payload)
    monkeypatch.setattr("src.config._settings", settings)
    return settings


async def _videos_for(video_factory, *relative_paths: str) -> None:
    for relative in relative_paths:
        name = relative.rsplit("/", 1)[-1].removesuffix(".mp4")
        await video_factory(name=name, path=f"{SOURCE_ROOT}/{relative}")


def _block_copies(worker, blocked_names: set[str]) -> asyncio.Event:
    """Hold the copy of each named file until the returned event is set."""
    release = asyncio.Event()
    target_handler = worker.service.resourceHandlerService.get_handler("Target-category")
    write = target_handler.write_file_streaming

    async def write_when_released(path, chunks):
        if any(name in path for name in blocked_names):
            await release.wait()
        await write(path, chunks)

    target_handler.write_file_streaming = write_when_released
    return release


async def _until_status(task, status: TaskStatus, timeout: float = 3.0) -> None:
    async def _poll():
        while (await MigrationTaskModel.get(task.id)).status != status:
            await asyncio.sleep(0.02)

    await asyncio.wait_for(_poll(), timeout)


class TestMigrationWindowInTheWorker:
    async def test_a_third_task_is_left_pending_while_two_tasks_are_held(
        self, worker_factory, video_factory, task_factory,
    ):
        """
        Scenario: the worker holds at most two tasks of a migration
          Given a migration with PENDING tasks "movie_a.mp4", "movie_b.mp4" and
            "subdir/movie_c.mp4"
          And the copies of "movie_a.mp4" and "movie_b.mp4" are blocked mid-way
          When the worker receives all three tasks
          Then "movie_a.mp4" and "movie_b.mp4" are PROCESSING
          And "movie_c.mp4" is still PENDING
          And the run for "movie_c.mp4" has returned
        """
        await _videos_for(video_factory, "movie_a.mp4", "movie_b.mp4", "subdir/movie_c.mp4")
        migration = make_migration()
        a = await add_task(task_factory, migration, "movie_a")
        b = await add_task(task_factory, migration, "movie_b")
        c = await add_task(task_factory, migration, "movie_c", sub_dir="subdir/")
        worker = worker_factory()
        release = _block_copies(worker, {"movie_a", "movie_b"})

        runs = [asyncio.create_task(worker.run(str(t.id))) for t in (a, b)]
        try:
            await _until_status(a, TaskStatus.PROCESSING)
            await _until_status(b, TaskStatus.PROCESSING)

            await asyncio.wait_for(worker.run(str(c.id)), timeout=2)

            assert (await MigrationTaskModel.get(c.id)).status == TaskStatus.PENDING
        finally:
            release.set()
            await asyncio.gather(*runs)

    async def test_the_window_size_comes_from_the_configuration(
        self, worker_settings, worker_factory, video_factory, task_factory, monkeypatch,
    ):
        """
        Scenario: how many tasks of a migration the worker holds is a setting
          Given tasks.migration_window is 1
          And a migration with PENDING tasks "movie_a.mp4" and "movie_b.mp4"
          And the copy of "movie_a.mp4" is blocked mid-way
          When the worker receives both tasks
          Then "movie_a.mp4" is PROCESSING
          And "movie_b.mp4" is still PENDING
        """
        payload = worker_settings.model_dump()
        payload["tasks"]["migration_window"] = 1
        settings = Settings.model_validate(payload)
        monkeypatch.setattr("src.config._settings", settings)
        await _videos_for(video_factory, "movie_a.mp4", "movie_b.mp4")
        migration = make_migration()
        a = await add_task(task_factory, migration, "movie_a")
        b = await add_task(task_factory, migration, "movie_b")
        worker = worker_factory(settings)
        release = _block_copies(worker, {"movie_a"})

        run_a = asyncio.create_task(worker.run(str(a.id)))
        try:
            await _until_status(a, TaskStatus.PROCESSING)

            await asyncio.wait_for(worker.run(str(b.id)), timeout=2)

            assert (await MigrationTaskModel.get(b.id)).status == TaskStatus.PENDING
        finally:
            release.set()
            await run_a

    async def test_a_migration_of_one_file_is_not_held_back_by_a_busy_migration(
        self, worker_factory, video_factory, task_factory,
    ):
        """
        Scenario: a migration of one file queued behind a busy migration still runs
          Given a migration whose two tasks are held by the worker with blocked copies
          And a migration of one file, "movie_b.mp4", whose task is PENDING
          When the worker receives that task
          Then it runs to COMPLETED
        """
        await _videos_for(video_factory, "movie_a.mp4", "movie_b.mp4", "subdir/movie_c.mp4")
        migration = make_migration()
        a = await add_task(task_factory, migration, "movie_a")
        c = await add_task(task_factory, migration, "movie_c", sub_dir="subdir/")
        single = await add_task(task_factory, make_migration(), "movie_b")
        worker = worker_factory()
        release = _block_copies(worker, {"movie_a", "movie_c"})

        runs = [asyncio.create_task(worker.run(str(t.id))) for t in (a, c)]
        try:
            await _until_status(a, TaskStatus.PROCESSING)
            await _until_status(c, TaskStatus.PROCESSING)

            await asyncio.wait_for(worker.run(str(single.id)), timeout=5)

            assert (await MigrationTaskModel.get(single.id)).status == TaskStatus.COMPLETED
        finally:
            release.set()
            await asyncio.gather(*runs)

    async def test_a_migration_of_one_file_holds_a_place_while_it_runs(
        self, worker_factory, video_factory, task_factory,
    ):
        """
        Scenario: a migration of one file goes through the window like any other
          Given a migration of one file, "movie_a.mp4", whose copy is blocked
          When the worker runs its task
          Then the task holds a place in its migration's window while it copies
          And the place is given back once the task has ended
        """
        await _videos_for(video_factory, "movie_a.mp4")
        migration = make_migration()
        task = await add_task(task_factory, migration, "movie_a")
        worker = worker_factory()
        release = _block_copies(worker, {"movie_a"})

        run = asyncio.create_task(worker.run(str(task.id)))
        try:
            await _until_status(task, TaskStatus.PROCESSING)
            assert worker.window.held(str(migration.id)) == {str(task.id)}
        finally:
            release.set()
            await run

        assert worker.window.held(str(migration.id)) == set()


class TestHandOffToTheNextTask:
    async def test_a_finished_task_dispatches_the_next_pending_sibling(
        self, worker_factory, video_factory, task_factory,
    ):
        """
        Scenario: a task that ends makes room for the next one
          Given a migration with PENDING tasks "movie_a.mp4", "movie_b.mp4" and
            "subdir/movie_c.mp4", created in that order
          And the worker holds "movie_b.mp4" with a blocked copy
          And a broker that records deliveries
          When the worker runs "movie_a.mp4" to COMPLETED
          Then the id of "movie_c.mp4" is delivered to the migration queue
          And the id of "movie_b.mp4" is not delivered again
        """
        await _videos_for(video_factory, "movie_a.mp4", "movie_b.mp4", "subdir/movie_c.mp4")
        migration = make_migration()
        a = await add_task(task_factory, migration, "movie_a")
        b = await add_task(task_factory, migration, "movie_b")
        c = await add_task(task_factory, migration, "movie_c", sub_dir="subdir/")
        broker = RecordingBroker()
        worker = worker_factory(broker=broker)
        release = _block_copies(worker, {"movie_b"})

        held = asyncio.create_task(worker.run(str(b.id)))
        try:
            await _until_status(b, TaskStatus.PROCESSING)

            await worker.run(str(a.id))

            assert (await MigrationTaskModel.get(a.id)).status == TaskStatus.COMPLETED
            assert broker.delivered == [str(c.id)]
        finally:
            release.set()
            await held

    async def test_a_task_cancelled_while_queued_still_hands_off(
        self, worker_factory, task_factory,
    ):
        """
        Scenario: a delivery for a task cancelled while queued frees no place but still
          moves the migration on
          Given a migration with tasks "movie_a.mp4" CANCELLED and "movie_b.mp4" PENDING
          And a broker that records deliveries
          When the worker receives "movie_a.mp4"
          Then the id of "movie_b.mp4" is delivered to the migration queue
        """
        migration = make_migration()
        cancelled = await add_task(task_factory, migration, "movie_a", TaskStatus.CANCELLED)
        pending = await add_task(task_factory, migration, "movie_b")
        broker = RecordingBroker()
        worker = worker_factory(broker=broker)

        await worker.run(str(cancelled.id))

        assert broker.delivered == [str(pending.id)]


class TestProgressFrames:
    async def test_task_frames_name_their_migration_and_its_end_follows(
        self, worker_factory, redis, video_factory, task_factory,
    ):
        """
        Scenario: a task's frames name its migration, and the migration's end comes last
          Given a migration of one file, "movie_a.mp4", whose task is PENDING
          And a subscriber to every progress channel
          When the worker runs that task to COMPLETED
          Then every task frame received names the task and its migration
          And the last task frame is COMPLETED
          And the very last message is the end of that migration
        """
        await _videos_for(video_factory, "movie_a.mp4")
        migration = make_migration()
        task = await add_task(task_factory, migration, "movie_a")
        worker = worker_factory()
        pubsub = redis.pubsub(ignore_subscribe_messages=True)
        await pubsub.psubscribe("worker-test:task:*:progress")
        try:
            await worker.run(str(task.id))

            # A filtered subscribe confirmation reads as None too, so read for a fixed window.
            messages = []
            deadline = asyncio.get_running_loop().time() + 0.5
            while (remaining := deadline - asyncio.get_running_loop().time()) > 0:
                message = await pubsub.get_message(timeout=remaining)
                if message is not None:
                    messages.append(json.loads(message["data"]))
        finally:
            await pubsub.aclose()

        frames = [m for m in messages if m["kind"] == "task"]
        assert frames
        assert {(f["task_id"], f["group_id"]) for f in frames} == {(str(task.id), str(migration.id))}
        assert frames[-1]["status"] == "COMPLETED"
        assert (messages[-1]["kind"], messages[-1]["group_id"]) == ("group_end", str(migration.id))


class TestDirectoryRefreshAtTheEnd:
    async def test_a_migration_of_one_file_refreshes_its_directories_once_it_ends(
        self, worker_factory, video_factory, task_factory,
    ):
        """
        Scenario: the worker settles a migration of one file as soon as its task ends
          Given a migration of one file, "movie_a.mp4", whose task is PENDING
          When the worker runs that task to COMPLETED
          Then the source directory and the target directory are each refreshed once
        """
        await _videos_for(video_factory, "movie_a.mp4")
        task = await add_task(task_factory, make_migration(), "movie_a")
        worker = worker_factory()
        refreshed = record_directory_refreshes(worker.service)

        await worker.run(str(task.id))

        assert sorted(refreshed) == sorted([
            ("Test-category", SOURCE_ROOT),
            ("Target-category", TARGET_ROOT),
        ])

    async def test_the_last_task_to_end_refreshes_the_migration_directories(
        self, worker_factory, video_factory, task_factory,
    ):
        """
        Scenario: the migration's directories are refreshed once, after its last task
          Given a migration with PENDING tasks "movie_a.mp4" and "subdir/movie_c.mp4"
          When the worker runs "movie_a.mp4" to COMPLETED
          Then no directory metadata has been refreshed
          When the worker runs "movie_c.mp4" to COMPLETED
          Then the Test-resource root, "subdir" and the target directory are each
            refreshed exactly once
        """
        await _videos_for(video_factory, "movie_a.mp4", "subdir/movie_c.mp4")
        migration = make_migration()
        a = await add_task(task_factory, migration, "movie_a")
        c = await add_task(task_factory, migration, "movie_c", sub_dir="subdir/")
        worker = worker_factory()
        refreshed = record_directory_refreshes(worker.service)

        await worker.run(str(a.id))
        assert refreshed == []

        await worker.run(str(c.id))
        assert sorted(refreshed) == sorted([
            ("Test-category", SOURCE_ROOT),
            ("Test-category", f"{SOURCE_ROOT}/subdir"),
            ("Target-category", TARGET_ROOT),
        ])
