import errno
import os
from pathlib import Path

import pytest

from src.config import Settings
from src.features.browsing.services.dir_metadata_service import DirMetadataService
from src.features.catalog.services.series_service import SeriesService
from src.features.library.services.library_service import LibraryService
from src.features.migration.services.device_slots import DeviceSlots
from src.features.migration.services.migration_service import MigrationService
from src.features.migration.services.migration_state_machine import MigrationStateMachine
from src.features.migration.services.migration_task_service import MigrationTaskService
from tests.unit.features.migration.migration_helpers import record_directory_refreshes
from src.platform.jobs.progress.progress_publisher import ProgressPublisher
from src.platform.redis.redis_cache import RedisCache
from src.platform.storage.resource_handler_service import ResourceHandlerService


@pytest.fixture
def no_hard_links(monkeypatch) -> None:
    """A filesystem such as exFAT, which refuses every hard link."""

    def refuse(src, dst, **kwargs):
        raise OSError(errno.EPERM, "Incorrect function")

    monkeypatch.setattr(os, "link", refuse)


@pytest.fixture
def shelf(local_resource_dir: Path) -> Path:
    directory = local_resource_dir / "shelf"
    directory.mkdir()
    return directory


@pytest.fixture
async def shelving_task(video_factory, task_factory, shelf):
    """A PENDING migration between two directories of one mount."""
    source = "Test-category/Test-resource/movie_a.mp4"
    await video_factory(name="movie_a", path=source)
    return await task_factory(
        source_path=source,
        target_path="Test-category/Test-resource/shelf/movie_a.mp4",
        target_category="Test-category",
    )


@pytest.fixture
def task_svc(
    fs_settings: Settings,
    local_resource_handler_service: ResourceHandlerService,
    redis_cache: RedisCache,
) -> MigrationTaskService:
    dir_meta = DirMetadataService(
        settings=fs_settings,
        resource_handler_service=local_resource_handler_service,
        cache=redis_cache,
    )
    return MigrationTaskService(
        resource_handler_service=local_resource_handler_service,
        dir_metadata_service=dir_meta,
        series_service=SeriesService(),
        library_service=LibraryService(view_history_limit=1000),
        progress_flush_interval=0.05,
    )


def _machine(
    handler_service: ResourceHandlerService, copy_slots: DeviceSlots | None = None
) -> MigrationStateMachine:
    return MigrationStateMachine(
        resource_handler_service=handler_service,
        series_service=SeriesService(),
        library_service=LibraryService(view_history_limit=1000),
        progress_flush_interval=0.05,
        copy_slots=copy_slots,
    )


@pytest.fixture
def two_cat_machine(two_cat_handler_service: ResourceHandlerService) -> MigrationStateMachine:
    """Runs tasks between the two categories, with no limit on concurrent copies."""
    return _machine(two_cat_handler_service)


@pytest.fixture
def slotted_machine(
    two_category_settings: Settings, two_cat_handler_service: ResourceHandlerService
) -> MigrationStateMachine:
    """Runs tasks between the two categories, holding device slots while copying."""
    return _machine(two_cat_handler_service, DeviceSlots.from_settings(two_category_settings))


@pytest.fixture
def two_cat_task_svc(
    two_category_settings: Settings,
    two_cat_handler_service: ResourceHandlerService,
    redis_cache: RedisCache,
) -> MigrationTaskService:
    dir_meta = DirMetadataService(
        settings=two_category_settings,
        resource_handler_service=two_cat_handler_service,
        cache=redis_cache,
    )
    return MigrationTaskService(
        resource_handler_service=two_cat_handler_service,
        dir_metadata_service=dir_meta,
        series_service=SeriesService(),
        library_service=LibraryService(view_history_limit=1000),
        progress_flush_interval=0.05,
    )


@pytest.fixture
def migration_svc(two_cat_task_svc: MigrationTaskService, redis_service) -> MigrationService:
    return MigrationService(two_cat_task_svc, ProgressPublisher(redis_service))


@pytest.fixture
def refreshed_dirs(two_cat_task_svc: MigrationTaskService) -> list[tuple[str, str]]:
    """Records every directory whose metadata is refreshed, as ``(category, DB path)``,
    while still letting the real refresh run."""
    return record_directory_refreshes(two_cat_task_svc)
