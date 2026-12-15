from typing import Optional
import pymongo
from beanie import PydanticObjectId
from pymongo import IndexModel

from src.platform.jobs.task_model import BaseTaskModel

_ACTIVE = {"status": {"$in": ["PENDING", "PROCESSING", "COMMITTING", "CLEANING_UP"]}}

class MigrationTaskModel(BaseTaskModel):
    # Path info (DB format)
    source_path: str
    source_category: str
    target_path: str
    target_category: str
    file_name: str

    # File info
    file_size: int
    bytes_transferred: int = 0

    # Conflict resolution
    conflict_strategy: Optional[str] = None
    renamed_target_path: Optional[str] = None

    # The file stays at the source until the database phase renames it. Stored because a
    # replay of that phase in a new process cannot tell this from the state the world is in.
    move_by_rename: bool = False

    # The migration this task is one file of (see ``migration_service``); every task
    # belongs to exactly one, a migration of a single file included.
    migration_id: PydanticObjectId

    @property
    def final_target_path(self) -> str:
        """DB-format path the file ends up at, after any rename for a name conflict."""
        return self.renamed_target_path or self.target_path

    def get_progress(self) -> tuple[int, int]:
        """
        Progress in bytes copied out of the file's total size.

        :return: Bytes transferred so far and the source file's size.
        :rtype: tuple[int, int]
        """
        return self.bytes_transferred, self.file_size

    def set_progress(self, current: int) -> None:
        """
        Record bytes copied so far.

        :param current: Bytes transferred.
        :type current: int
        :rtype: None
        """
        self.bytes_transferred = current

    class Settings:
        name = "migration_tasks"
        indexes = [
            [("status", pymongo.ASCENDING)],
            [("created_at", pymongo.DESCENDING)],
            [("migration_id", pymongo.ASCENDING), ("status", pymongo.ASCENDING)],
            
            IndexModel(
                [("source_path", pymongo.ASCENDING)],
                name="source_path_active_unique",
                unique=True,
                partialFilterExpression=_ACTIVE,
            ),
            IndexModel(
                [("target_path", pymongo.ASCENDING)],
                name="target_path_active_unique",
                unique=True,
                partialFilterExpression=_ACTIVE,
            ),
        ]
