from dataclasses import dataclass

from src.features.migration.models.migration_task_model import MigrationTaskModel
from src.platform.storage.base_resource_handler import BaseResourceHandler


@dataclass(frozen=True)
class Device:
    """
    A piece of storage that copies compete for: a disk, or an S3 bucket.

    :param name: Identity of the device; mounts with the same name share its slots.
    :param limit: Copies allowed on it at once.
    """

    name: str
    limit: int

@dataclass
class MigrationPreflightResult:
    valid: bool
    source_file_size: int
    conflict_exists: bool
    space_available: int | None
    space_sufficient: bool | None
    already_migrating: bool
    same_location: bool
    error_message: str | None = None

@dataclass
class MigrationPreflightReport:
    valid: bool
    #: One per source, in the order given.
    items: list[MigrationPreflightResult]
    #: Bytes the migration would add to the target; files that will not move are left out.
    total_size: int
    space_available: int | None
    space_sufficient: bool | None


@dataclass(frozen=True)
class SkippedSource:
    source_path: str
    reason: str


@dataclass
class MigrationCreation:
    #: The id the tasks share; None when no file could be added.
    migration_id: str | None
    tasks: list[MigrationTaskModel]
    skipped: list[SkippedSource]


@dataclass(frozen=True)
class MigrationSummary:
    migration_id: str
    total: int
    active: int
    completed: int
    failed: int
    cancelled: int

    @property
    def settled(self) -> bool:
        """Whether no task of the migration is still waiting or running."""
        return self.active == 0

@dataclass(frozen=True)
class Route:
    """The storages and FS-format paths one task's phases work on."""

    source: BaseResourceHandler
    target: BaseResourceHandler
    source_fs_path: str
    target_fs_path: str
    #: Where phase 1 writes: the target itself, or a staging file for an overwrite that
    #: the storage cannot do atomically.
    write_fs: str
    #: An overwrite whose finished write already is the replacement, so there is no
    #: partial copy of ours to discard.
    replaces_in_place: bool

    @property
    def same_storage(self) -> bool:
        # A path means nothing to another storage, so storage-side shortcuts (link, rename,
        # server-side copy) only apply within one handler: linking to an S3 key would
        # create a stray local file named after it.
        return self.source is self.target

    @property
    def may_skip_copy(self) -> bool:
        """Whether a link or a rename is worth attempting."""
        return self.same_storage and self.source.moves_without_copying

@dataclass(frozen=True)
class Destination:
    """Where a source file would land in a target directory, before any conflict handling."""

    file_size: int
    file_name: str
    target_fs_path: str
    target_db_path: str