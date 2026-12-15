"""Tests for the getMigrationTasks GraphQL query."""

import time

import pytest
from beanie import PydanticObjectId

from src.features.migration.models.migration_task_model import MigrationTaskModel
from src.platform.jobs.task_model import TaskStatus
from tests.graphql.helpers import (
    GET_MIGRATION_TASKS,
    assert_no_errors,
)
from tests.unit.features.migration.migration_helpers import add_task, make_migration

pytestmark = pytest.mark.query


async def test_get_migration_tasks_empty(execute_gql, init_db):
    result = await execute_gql(GET_MIGRATION_TASKS, {
        "input": {}
    })
    assert_no_errors(result)
    data = result.data["getMigrationTasks"]
    assert data["totalCount"] == 0
    assert data["tasks"] == []
    assert data["page"] == 1


async def test_get_migration_tasks_returns_tasks(execute_gql, init_db):
    now = time.time()
    for i in range(3):
        task = MigrationTaskModel(
            source_path=f"Cat/Pseudo/file{i}.mp4",
            source_category="Cat",
            target_path=f"Cat2/Pseudo2/file{i}.mp4",
            target_category="Cat2",
            file_name=f"file{i}",
            file_size=100 * (i + 1),
            status=TaskStatus.PENDING,
            migration_id=PydanticObjectId(),
            created_at=now + i,
            updated_at=now + i,
        )
        await task.insert()

    result = await execute_gql(GET_MIGRATION_TASKS, {
        "input": {"pageSize": 2, "page": 1}
    })
    assert_no_errors(result)
    data = result.data["getMigrationTasks"]
    assert data["totalCount"] == 3
    assert len(data["tasks"]) == 2
    assert data["pageSize"] == 2


async def test_get_migration_tasks_status_filter(execute_gql, init_db):
    now = time.time()
    for status in (TaskStatus.PENDING, TaskStatus.COMPLETED, TaskStatus.FAILED):
        task = MigrationTaskModel(
            source_path=f"Cat/Pseudo/{status}.mp4",
            source_category="Cat",
            target_path=f"Cat2/Pseudo2/{status}.mp4",
            target_category="Cat2",
            file_name=status,
            file_size=100,
            status=status,
            migration_id=PydanticObjectId(),
            created_at=now,
            updated_at=now,
        )
        await task.insert()

    result = await execute_gql(GET_MIGRATION_TASKS, {
        "input": {"statusFilter": ["PENDING", "FAILED"]}
    })
    assert_no_errors(result)
    data = result.data["getMigrationTasks"]
    assert data["totalCount"] == 2
    statuses = {t["status"] for t in data["tasks"]}
    assert statuses == {"PENDING", "FAILED"}


async def test_get_migration_tasks_pagination(execute_gql, init_db):
    now = time.time()
    for i in range(5):
        task = MigrationTaskModel(
            source_path=f"Cat/Pseudo/f{i}.mp4",
            source_category="Cat",
            target_path=f"Cat2/Pseudo2/f{i}.mp4",
            target_category="Cat2",
            file_name=f"f{i}",
            file_size=100,
            status=TaskStatus.PENDING,
            migration_id=PydanticObjectId(),
            created_at=now + i,
            updated_at=now + i,
        )
        await task.insert()

    result = await execute_gql(GET_MIGRATION_TASKS, {
        "input": {"page": 2, "pageSize": 2}
    })
    assert_no_errors(result)
    data = result.data["getMigrationTasks"]
    assert data["totalCount"] == 5
    assert data["page"] == 2
    assert len(data["tasks"]) == 2


class TestTasksOfAMigration:
    async def test_tasks_can_be_filtered_by_migration(self, execute_gql, task_factory):
        """
        Scenario: listing the tasks of one migration
          Given migration "M1" with tasks "movie_a" PENDING and "movie_b" FAILED
          And migration "M2" with task "movie_c" PENDING
          When getMigrationTasks is called with migrationId "M1"
          Then exactly "movie_a" and "movie_b" are returned
        """
        m1 = make_migration()
        m2 = make_migration()
        await add_task(task_factory, m1, "movie_a", TaskStatus.PENDING)
        await add_task(task_factory, m1, "movie_b", TaskStatus.FAILED)
        await add_task(task_factory, m2, "movie_c", TaskStatus.PENDING)

        result = await execute_gql(GET_MIGRATION_TASKS, {"input": {"migrationId": str(m1.id)}})

        assert_no_errors(result)
        data = result.data["getMigrationTasks"]
        assert sorted(t["fileName"] for t in data["tasks"]) == ["movie_a", "movie_b"]
        assert data["totalCount"] == 2

    async def test_each_task_reports_its_migration(self, execute_gql, task_factory):
        """
        Scenario: every task says which migration it belongs to, a lone file's included
          Given migration "M1" with tasks "movie_a" and "movie_b"
          And migration "M2" of one file, "movie_c"
          When getMigrationTasks is called without a filter
          Then "movie_a" and "movie_b" report "M1" and "movie_c" reports "M2"
        """
        m1 = make_migration()
        m2 = make_migration()
        await add_task(task_factory, m1, "movie_a")
        await add_task(task_factory, m1, "movie_b", TaskStatus.COMPLETED)
        await add_task(task_factory, m2, "movie_c", TaskStatus.FAILED)

        result = await execute_gql(GET_MIGRATION_TASKS, {"input": {}})

        assert_no_errors(result)
        reported = {t["fileName"]: t["migrationId"] for t in result.data["getMigrationTasks"]["tasks"]}
        assert reported == {"movie_a": str(m1.id), "movie_b": str(m1.id), "movie_c": str(m2.id)}
