"""Unit tests for MigrationTaskService helper methods."""

import pytest

from src.features.migration.services.migration_task_service import MigrationTaskService

pytestmark = pytest.mark.unit


# =======================================================================
# _generate_unique_name
# =======================================================================

class TestGenerateUniqueName:
    async def test_generates_counter_1(self, two_cat_handler_service, target_dir):
        handler = two_cat_handler_service.get_handler("Target-category")
        target_fs = str(target_dir).replace("\\", "/")

        result = await MigrationTaskService._generate_unique_name(handler, target_fs, "video.mp4")
        assert "video(1).mp4" in result

    async def test_skips_existing_counter(self, two_cat_handler_service, target_dir):
        handler = two_cat_handler_service.get_handler("Target-category")
        target_fs = str(target_dir).replace("\\", "/")

        (target_dir / "video(1).mp4").write_bytes(b"x")

        result = await MigrationTaskService._generate_unique_name(handler, target_fs, "video.mp4")
        assert "video(2).mp4" in result

    async def test_file_without_extension(self, two_cat_handler_service, target_dir):
        handler = two_cat_handler_service.get_handler("Target-category")
        target_fs = str(target_dir).replace("\\", "/")

        result = await MigrationTaskService._generate_unique_name(handler, target_fs, "noext")
        assert "noext(1)" in result
        assert "." not in result.rsplit("/", 1)[-1] or result.endswith("(1)")
