"""Tasks stored by the version that still had PROCESS_DONE and COMMITTED.

Transitional: delete this file together with ``convert_legacy_statuses``.

The two statuses each meant "the next stage has not started", so they become that stage.
An unknown status must never be treated as PROCESSING: compensating a rename that already
happened would delete the only copy of the file.
"""

import pytest

from src.platform.jobs.task_model import TaskStatus, convert_legacy_statuses
from tests.unit.platform.jobs.reindex import ReindexStateMachine, ReindexTaskModel

pytestmark = pytest.mark.unit


async def _store_raw(task: ReindexTaskModel, **fields) -> None:
    # A raw $set: the current enum no longer accepts these values.
    await ReindexTaskModel.find_one(ReindexTaskModel.id == task.id).update({"$set": fields})


async def _raw_fields(task: ReindexTaskModel) -> dict:
    return await ReindexTaskModel.get_pymongo_collection().find_one({"_id": task.id})


# Scenario: tasks left in the old intermediate statuses resume at the stage that follows
#   Given a reindex task stored as PROCESS_DONE and another stored as COMMITTED
#   When the legacy statuses are converted and plan_recovery runs
#   Then both tasks are planned
#   And the first resumes from COMMITTING and the second from CLEANING_UP
async def test_old_intermediate_statuses_resume_at_the_following_stage(reindex_task_factory):
    process_done = await reindex_task_factory(status=TaskStatus.PROCESSING)
    committed = await reindex_task_factory(status=TaskStatus.PROCESSING)
    await _store_raw(process_done, status="PROCESS_DONE")
    await _store_raw(committed, status="COMMITTED")

    await convert_legacy_statuses(ReindexTaskModel)
    planned = await ReindexStateMachine().plan_recovery()

    assert sorted(planned) == sorted([str(process_done.id), str(committed.id)])
    assert (await ReindexTaskModel.get(process_done.id)).resume_from == TaskStatus.COMMITTING
    assert (await ReindexTaskModel.get(committed.id)).resume_from == TaskStatus.CLEANING_UP


# Scenario: a failed task recorded at an old status keeps its place for a retry
#   Given a FAILED reindex task whose failed_step is "COMMITTED"
#   And a FAILED reindex task whose failed_step is "PROCESS_DONE"
#   When the legacy statuses are converted
#   Then their failed_step is "CLEANING_UP" and "COMMITTING" respectively
async def test_failed_steps_recorded_at_old_statuses_are_converted(reindex_task_factory):
    after_commit = await reindex_task_factory(status=TaskStatus.FAILED)
    after_copy = await reindex_task_factory(status=TaskStatus.FAILED)
    await _store_raw(after_commit, failed_step="COMMITTED")
    await _store_raw(after_copy, failed_step="PROCESS_DONE")

    await convert_legacy_statuses(ReindexTaskModel)

    assert (await _raw_fields(after_commit))["failed_step"] == "CLEANING_UP"
    assert (await _raw_fields(after_copy))["failed_step"] == "COMMITTING"


# Scenario: converting twice changes nothing more
#   Given a reindex task stored as COMMITTED and another stored as COMMITTING
#   When the legacy statuses are converted twice
#   Then the first is CLEANING_UP and the second still COMMITTING
async def test_converting_is_idempotent(reindex_task_factory):
    committed = await reindex_task_factory(status=TaskStatus.PROCESSING)
    committing = await reindex_task_factory(status=TaskStatus.COMMITTING)
    await _store_raw(committed, status="COMMITTED")

    await convert_legacy_statuses(ReindexTaskModel)
    await convert_legacy_statuses(ReindexTaskModel)

    assert (await ReindexTaskModel.get(committed.id)).status == TaskStatus.CLEANING_UP
    assert (await ReindexTaskModel.get(committing.id)).status == TaskStatus.COMMITTING
