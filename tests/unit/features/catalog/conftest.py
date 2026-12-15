from unittest.mock import AsyncMock, MagicMock

import pytest

from src import config
from src.config import Settings
from src.features.browsing.services.dir_metadata_service import DirMetadataService
from src.features.catalog.services.catalog_service import CatalogService
from src.features.catalog.services.series_service import SeriesService
from src.features.library.services.library_service import LibraryService
from src.features.catalog.services.tag_operation_service import TagOperationService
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


class _NoLocks:
    """A lock registry that never reports a lock."""

    async def locked_paths(self, db_paths) -> set[str]:
        return set()

    async def is_locked(self, db_path: str) -> bool:
        return False


@pytest.fixture
def catalog_svc(catalog_svc_factory) -> CatalogService:
    """A catalog service for behaviour that does not depend on migration locks."""
    return catalog_svc_factory(_NoLocks())


@pytest.fixture
def unmounted_video_factory(video_factory, fs_settings: Settings, monkeypatch):
    """Create videos in a category that was configured when they were filed, and no longer is."""
    async def _create(name: str, **kwargs):
        payload = fs_settings.model_dump()
        payload["resource_paths"]["Unmounted-category"] = {"x": "/nowhere"}
        with monkeypatch.context() as m:
            m.setattr(config, "_settings", Settings.model_validate(payload))
            return await video_factory(
                name=name, category="Unmounted-category",
                path=f"Unmounted-category/x/{name}.mp4", **kwargs,
            )
    return _create
