"""The copy loop samples progress at ``progress_flush_interval``, the one knob for it.

The loop used to sleep a hard-coded second, so setting the interval below one second
changed nothing.
"""

import asyncio

import pytest

from src.features.browsing.dir_metadata_service import DirMetadataService
from src.features.catalog.series_service import SeriesService
from src.features.library.library_service import LibraryService
from src.features.migration.migration_task_service import MigrationTaskService
from src.platform.jobs.task_model import TaskStatus

pytestmark = pytest.mark.unit

SOURCE_DB = "Test-category/Test-resource/movie_a.mp4"
TARGET_DB = "Target-category/Target-resource/movie_a.mp4"
INTERVAL = 0.05
COPY_DURATION = 0.5


# Scenario: a copy lasting several intervals reports a frame per interval
#   Given a migration service whose progress_flush_interval is 0.05 seconds
#   And a PENDING migration of "movie_a.mp4" from Test-category to Target-category
#   And a target storage whose streamed write takes 0.5 seconds
#   When the worker runs the task to the end
#   Then the copy reports at least 5 PROCESSING frames before it completes
#       (a hard-coded one-second sample would report at most one)
#   And the stored status is COMPLETED
async def test_the_copy_loop_samples_at_the_flush_interval(
    init_db, two_category_settings, two_cat_handler_service, redis_cache,
    video_factory, task_factory, target_dir, monkeypatch,
):
    svc = MigrationTaskService(
        resource_handler_service=two_cat_handler_service,
        dir_metadata_service=DirMetadataService(
            settings=two_category_settings,
            resource_handler_service=two_cat_handler_service,
            cache=redis_cache,
        ),
        series_service=SeriesService(),
        library_service=LibraryService(view_history_limit=1000),
        progress_flush_interval=INTERVAL,
    )
    await video_factory(name="movie_a", path=SOURCE_DB)
    task = await task_factory(source_path=SOURCE_DB, target_path=TARGET_DB)

    target_handler = two_cat_handler_service.get_handler("Target-category")
    write_file_streaming = target_handler.write_file_streaming

    async def slow_write(path, chunks):
        written = await write_file_streaming(path, chunks)
        await asyncio.sleep(COPY_DURATION)
        return written

    monkeypatch.setattr(target_handler, "write_file_streaming", slow_write)

    frames = [frame async for frame in svc.run_task(str(task.id))]

    sampled = [
        f for f in frames if f.status == TaskStatus.PROCESSING and f.message is None
    ]
    assert len(sampled) >= COPY_DURATION / INTERVAL / 2
    assert frames[-1].status == TaskStatus.COMPLETED
