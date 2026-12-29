"""Tests for migration pydantic input models."""

import pytest

from src.config import Settings

from pydantic import ValidationError

from src.schema.types.pydantic_types.migration_type import (
    CreateMigrationInputModel,
    MigrationPreflightInputModel,
    MigrationTaskQueryInputModel,
)

pytestmark = pytest.mark.unit

TARGET = {"relativePath": "Test-category/Test-resource", "parsedPath": None}


def _ids(count: int) -> list[str]:
    return [f"{i:024x}" for i in range(count)]


def _use_settings(monkeypatch, test_settings: Settings, section: str, **values) -> None:
    payload = test_settings.model_dump()
    payload[section].update(values)
    monkeypatch.setattr("src.config._settings", Settings.model_validate(payload))


class TestSourceVideoIds:
    def test_an_empty_source_list_is_rejected(self, test_settings):
        """
        Scenario: a migration needs at least one file
          Given a migration input with sourceVideoIds []
          When it is validated
          Then a validation error is raised
        """
        with pytest.raises(ValidationError):
            MigrationPreflightInputModel(source_video_ids=[], target_dir_relative_path=TARGET)

    def test_duplicate_source_ids_are_rejected(self, test_settings):
        """
        Scenario: the same file listed twice is a client mistake
          Given a migration input with sourceVideoIds ["v1", "v2", "v1"]
          When it is validated
          Then a validation error is raised
        """
        with pytest.raises(ValidationError):
            MigrationPreflightInputModel(
                source_video_ids=["v1", "v2", "v1"], target_dir_relative_path=TARGET
            )

    def test_more_than_500_source_ids_are_rejected(self, test_settings):
        """
        Scenario: one request cannot create an unbounded migration
          Given a migration input with 501 distinct sourceVideoIds
          When it is validated
          Then a validation error is raised
          And with exactly 500 distinct ids it is accepted
        """
        with pytest.raises(ValidationError):
            CreateMigrationInputModel(source_video_ids=_ids(501), target_dir_relative_path=TARGET)

        accepted = CreateMigrationInputModel(source_video_ids=_ids(500), target_dir_relative_path=TARGET)
        assert len(accepted.source_video_ids) == 500


class TestTargetDirectory:
    @pytest.mark.parametrize("model", [MigrationPreflightInputModel, CreateMigrationInputModel])
    @pytest.mark.parametrize("path", [None, "Test-category"])
    def test_a_target_that_is_no_real_directory_is_rejected(self, test_settings, model, path):
        """
        Scenario: the root and a category only list what is configured
          Given a preflight or create input whose target is the root or "Test-category"
          When it is validated
          Then a validation error is raised
        """
        with pytest.raises(ValidationError, match="target directory"):
            model(
                source_video_ids=_ids(1),
                target_dir_relative_path={"relativePath": path, "parsedPath": None},
            )

    @pytest.mark.parametrize("path", ["Test-category/Test-resource", "Test-category/Test-resource/a/b"])
    def test_a_mount_and_anything_below_it_are_accepted(self, test_settings, path):
        """
        Scenario: files can be moved into a mount or any directory in it
          Given a preflight input whose target is a mount or a directory below it
          When it is validated
          Then it is accepted
        """
        model = MigrationPreflightInputModel(
            source_video_ids=_ids(1),
            target_dir_relative_path={"relativePath": path, "parsedPath": None},
        )
        assert model.target_dir_relative_path.relativePath == path


class TestConflictStrategy:
    def test_the_known_strategies_and_none_are_accepted(self, test_settings):
        """
        Scenario: overwrite, rename, skip and no strategy are all valid
          Given a create-migration input for one video with each of those strategies
          When it is validated
          Then it is accepted with the strategy unchanged
        """
        for strategy in ("overwrite", "rename", "skip", None):
            model = CreateMigrationInputModel(
                source_video_ids=_ids(1), target_dir_relative_path=TARGET, conflict_strategy=strategy
            )
            assert model.conflict_strategy == strategy

    def test_an_unknown_conflict_strategy_is_rejected(self, test_settings):
        """
        Scenario: only the three known strategies are accepted
          Given a create-migration input with conflictStrategy "merge"
          When it is validated
          Then a validation error is raised
        """
        with pytest.raises(ValidationError):
            CreateMigrationInputModel(
                source_video_ids=_ids(2), target_dir_relative_path=TARGET, conflict_strategy="merge"
            )


class TestConfiguredMigrationSize:
    def test_the_file_limit_comes_from_the_configuration(self, test_settings, monkeypatch):
        """
        Scenario: the most files one migration may hold is a setting
          Given validation.migration_max_files is 3
          When a migration input with 4 distinct sourceVideoIds is validated
          Then a validation error is raised
          And with exactly 3 distinct ids it is accepted
        """
        payload = test_settings.model_dump()
        payload["validation"]["migration_max_files"] = 3
        monkeypatch.setattr("src.config._settings", Settings.model_validate(payload))

        with pytest.raises(ValidationError):
            CreateMigrationInputModel(source_video_ids=_ids(4), target_dir_relative_path=TARGET)

        accepted = CreateMigrationInputModel(source_video_ids=_ids(3), target_dir_relative_path=TARGET)
        assert len(accepted.source_video_ids) == 3


class TestMigrationTaskQueryInputModel:
    def test_valid_defaults(self):
        model = MigrationTaskQueryInputModel()
        assert model.page == 1
        assert model.page_size == 20
        assert model.status_filter is None

    def test_page_below_one_raises(self):
        with pytest.raises(ValueError, match="page must be >= 1"):
            MigrationTaskQueryInputModel(page=0)

    def test_page_size_too_small_raises(self):
        with pytest.raises(ValueError, match="page_size must be between"):
            MigrationTaskQueryInputModel(page_size=0)

    def test_page_size_too_large_raises(self):
        with pytest.raises(ValueError, match="page_size must be between"):
            MigrationTaskQueryInputModel(page_size=101)

    def test_status_filter(self):
        model = MigrationTaskQueryInputModel(status_filter=["PENDING", "PROCESSING"])
        assert model.status_filter == ["PENDING", "PROCESSING"]


class TestConfiguredPageSize:
    def test_the_largest_page_size_comes_from_the_configuration(self, test_settings, monkeypatch):
        """
        Scenario: the largest page a client may ask for is a setting
          Given validation.migration_page_size_max is 10
          When a migration task query asks for page_size 11
          Then a validation error is raised
          And with page_size 10 it is accepted
        """
        _use_settings(monkeypatch, test_settings, "validation", migration_page_size_max=10)

        with pytest.raises(ValueError, match="page_size must be between"):
            MigrationTaskQueryInputModel(page_size=11)

        assert MigrationTaskQueryInputModel(page_size=10).page_size == 10
