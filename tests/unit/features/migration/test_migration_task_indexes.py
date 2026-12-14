"""The unique indexes that keep one file from being in two migrations at once.

Each covers only the statuses a task can still be working in, so a finished migration
never blocks the next one of the same file.
"""

import pytest
from pymongo.errors import DuplicateKeyError

from src.features.migration.models.migration_task_model import MigrationTaskModel
from src.platform.jobs.state_machine import TaskStateMachine
from src.platform.jobs.task_model import TaskStatus

pytestmark = pytest.mark.unit

ACTIVE_STATUSES = sorted(s.value for s in TaskStatus if s not in TaskStateMachine.TERMINAL_STATUSES)


async def _indexes() -> dict[str, dict]:
    cursor = await MigrationTaskModel.get_pymongo_collection().list_indexes()
    return {index["name"]: index for index in await cursor.to_list()}


# Scenario: each path has a unique index over exactly the active statuses
#   Given the migration task collection set up from the model
#   When its indexes are listed
#   Then "source_path_active_unique" and "target_path_active_unique" are unique
#   And each covers exactly PENDING, PROCESSING, COMMITTING and CLEANING_UP
@pytest.mark.parametrize("name", ["source_path_active_unique", "target_path_active_unique"])
async def test_each_path_is_unique_among_active_tasks_only(init_db, name):
    index = (await _indexes())[name]

    assert index["unique"] is True
    assert sorted(index["partialFilterExpression"]["status"]["$in"]) == ACTIVE_STATUSES


# Scenario: a file can be migrated again once its earlier migrations have ended
#   Given tasks for the same source file that ended COMPLETED, FAILED and CANCELLED
#   When a PENDING task for that file is stored
#   Then it is stored
#   But storing a second PENDING task for that file is refused
async def test_ended_tasks_do_not_block_a_new_migration_of_the_same_file(task_factory):
    for i, status in enumerate((TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED)):
        await task_factory(
            source_path="Test-category/Test-resource/movie_a.mp4",
            target_path=f"Target-category/Target-resource/old_{i}/movie_a.mp4",
            status=status,
        )

    await task_factory(
        source_path="Test-category/Test-resource/movie_a.mp4",
        target_path="Target-category/Target-resource/movie_a.mp4",
    )
    with pytest.raises(DuplicateKeyError):
        await task_factory(
            source_path="Test-category/Test-resource/movie_a.mp4",
            target_path="Target-category/Target-resource/again/movie_a.mp4",
        )
