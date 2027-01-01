from pydantic import BaseModel, field_validator

from src.config import get_settings
from src.constants.schema import MIGRATION_PAGE_SIZE_DEFAULT
from src.schema.types.pydantic_types.fileBrowse_type import RelativePathInputModel

def _validate_conflict_strategy(v: str | None) -> str | None:
    if v is not None and v not in ("overwrite", "rename", "skip"):
        raise ValueError("conflict_strategy must be 'overwrite', 'rename', 'skip', or null")
    return v


class MigrationPreflightInputModel(BaseModel):
    source_video_ids: list[str]
    target_dir_relative_path: RelativePathInputModel

    @field_validator("source_video_ids", mode="after")
    @classmethod
    def validate_source_video_ids(cls, v: list[str]) -> list[str]:
        if not v:
            raise ValueError("a migration needs at least one source video")
        max_size = get_settings().validation.migration_max_files
        if len(v) > max_size:
            raise ValueError(f"a migration can move at most {max_size} videos")
        if len(set(v)) != len(v):
            raise ValueError("source video ids must not repeat")
        return v

    @field_validator("target_dir_relative_path", mode="after")
    @classmethod
    def validate_target_directory(cls, v: RelativePathInputModel) -> RelativePathInputModel:
        # The root and a category only list what is configured. A category still resolves to
        # a path, one relative to wherever the process runs, and files would land there.
        if v.parsedPath is None or v.parsedPath[1] is None:
            raise ValueError("the target directory must be inside a resource directory")
        return v


class CreateMigrationInputModel(MigrationPreflightInputModel):
    conflict_strategy: str | None = None

    @field_validator("conflict_strategy", mode="after")
    @classmethod
    def validate_strategy(cls, v: str | None) -> str | None:
        return _validate_conflict_strategy(v)


class MigrationTaskActionInputModel(BaseModel):
    task_id: str


class MigrationActionInputModel(BaseModel):
    migration_id: str


class MigrationTaskQueryInputModel(BaseModel):
    status_filter: list[str] | None = None
    page: int = 1
    page_size: int = MIGRATION_PAGE_SIZE_DEFAULT
    migration_id: str | None = None

    @field_validator("page", mode="after")
    @classmethod
    def validate_page(cls, v: int) -> int:
        if v < 1:
            raise ValueError("page must be >= 1")
        return v

    @field_validator("page_size", mode="after")
    @classmethod
    def validate_page_size(cls, v: int) -> int:
        max_size = get_settings().validation.migration_page_size_max
        if v < 1 or v > max_size:
            raise ValueError(f"page_size must be between 1 and {max_size}")
        return v
