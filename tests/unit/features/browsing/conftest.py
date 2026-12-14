from unittest.mock import AsyncMock, MagicMock

import pytest

from src.config import Settings
from src.features.browsing.services.batch_operation_service import BatchOperationService
from src.features.browsing.services.browse_file_service import BrowseFileService
from src.features.browsing.services.dir_metadata_service import DirMetadataService
from src.features.catalog.services.series_service import SeriesService
from src.features.library.services.library_service import LibraryService
from src.features.catalog.services.tag_operation_service import TagOperationService
from src.constants.tasks import MIGRATION_EXECUTOR_KEY
from src.features.migration.services.migration_task_service import MigrationTaskService
from src.platform.redis.redis_cache import RedisCache
from src.platform.jobs.path_locks import PathLockRegistry
from src.platform.media.ffmpeg_service import FFmpegService
from src.platform.storage.resource_handler_service import ResourceHandlerService


@pytest.fixture
def dir_meta_svc(
    fs_settings: Settings,
    local_resource_handler_service: ResourceHandlerService,
    redis_cache: RedisCache,
) -> DirMetadataService:
    return DirMetadataService(
        settings=fs_settings,
        resource_handler_service=local_resource_handler_service,
        cache=redis_cache,
    )


@pytest.fixture
def dir_svc(dir_meta_svc: DirMetadataService) -> DirMetadataService:
    """The same service under its own tests' name.

    `dir_meta_svc` reads as a collaborator where browsing is the subject; `dir_svc` reads as
    the subject in the dir-metadata tests. One implementation, so the two can never drift.
    """
    return dir_meta_svc


@pytest.fixture
def ffmpeg_svc() -> MagicMock:
    svc = MagicMock(spec=FFmpegService, name="FFmpegService")
    svc.get_video_duration = AsyncMock(return_value=120.0)
    return svc


@pytest.fixture
def migration_path_locks(
    dir_meta_svc: DirMetadataService,
    local_resource_handler_service: ResourceHandlerService,
) -> PathLockRegistry:
    """A registry wired to the real migration provider.

    Browsing itself no longer knows migration exists; the tests that are *about* migration
    targets still need the genuine provider behind the registry.
    """
    registry = PathLockRegistry()
    registry.register(
        MIGRATION_EXECUTOR_KEY,
        MigrationTaskService(
            resource_handler_service=local_resource_handler_service,
            dir_metadata_service=dir_meta_svc,
            series_service=SeriesService(),
            library_service=LibraryService(view_history_limit=1000),
            progress_flush_interval=1.0,
        ),
    )
    return registry


@pytest.fixture
def browse_svc(
    fs_settings: Settings,
    dir_meta_svc: DirMetadataService,
    local_resource_handler_service: ResourceHandlerService,
    ffmpeg_svc: MagicMock,
    migration_path_locks: PathLockRegistry,
) -> BrowseFileService:
    return BrowseFileService(
        settings=fs_settings,
        dir_metadata_service=dir_meta_svc,
        resource_handler_service=local_resource_handler_service,
        ffmpegService=ffmpeg_svc,
        path_locks=migration_path_locks,
    )


@pytest.fixture
def mock_ffmpeg():
    svc = MagicMock(name="FFmpegService")
    svc.get_video_duration = AsyncMock(return_value=120.0)
    return svc


@pytest.fixture
def mock_thumbnail():
    return MagicMock(name="ThumbnailService")


@pytest.fixture
def batch_svc(
    fs_settings: Settings,
    local_resource_handler_service: ResourceHandlerService,
    dir_meta_svc: DirMetadataService,
    mock_ffmpeg,
    mock_thumbnail,
) -> BatchOperationService:
    return BatchOperationService(
        dir_metadata_service=dir_meta_svc,
        tag_operation_service=TagOperationService(settings=fs_settings),
        thumbnail_service=mock_thumbnail,
        resource_handler_service=local_resource_handler_service,
        ffmpeg_service=mock_ffmpeg,
        series_service=SeriesService(),
        library_service=LibraryService(view_history_limit=1000),
    )
