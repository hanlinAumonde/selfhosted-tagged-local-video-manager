from unittest.mock import AsyncMock, MagicMock

import pytest

from src.config import Settings
from src.features.browsing.dir_metadata_service import DirMetadataService
from src.features.catalog.catalog_service import CatalogService
from src.features.catalog.series_service import SeriesService
from src.features.library.library_service import LibraryService
from src.features.catalog.tag_operation_service import TagOperationService
from src.platform.redis.redis_cache import RedisCache
from src.platform.media.ffmpeg_service import FFmpegService
from src.platform.storage.resource_handler_service import ResourceHandlerService


@pytest.fixture
def catalog_svc_factory(
    fs_settings: Settings,
    local_resource_handler_service: ResourceHandlerService,
    redis_cache: RedisCache,
):
    """Build a catalog service around a given lock registry."""
    def _build(registry) -> CatalogService:
        ffmpeg = MagicMock(spec=FFmpegService, name="FFmpegService")
        ffmpeg.get_video_duration = AsyncMock(return_value=120.0)
        return CatalogService(
            settings=fs_settings,
            tag_operation_service=TagOperationService(settings=fs_settings),
            dir_metadata_service=DirMetadataService(
                settings=fs_settings,
                resource_handler_service=local_resource_handler_service,
                cache=redis_cache,
            ),
            resource_handler_service=local_resource_handler_service,
            ffmpeg_service=ffmpeg,
            path_locks=registry,
            series_service=SeriesService(),
            library_service=LibraryService(view_history_limit=1000),
        )
    return _build
