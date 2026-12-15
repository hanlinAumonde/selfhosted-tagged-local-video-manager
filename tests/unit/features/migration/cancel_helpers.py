"""Raising the cancel flag as the web process does, and waiting for the worker to see it."""

import asyncio
from collections.abc import Awaitable, Callable

from beanie.operators import Set

from src.features.migration.services.migration_state_machine import MigrationStateMachine
from src.features.migration.models.migration_task_model import MigrationTaskModel


async def raise_cancel_flag(task: MigrationTaskModel) -> None:
    """Write the flag straight to the collection; the worker's copy of the task stays stale."""
    await MigrationTaskModel.find_one(MigrationTaskModel.id == task.id).update(
        Set({MigrationTaskModel.cancel_requested: True})
    )


def cancel_and_wait_for_the_worker_to_notice(
    machine: MigrationStateMachine, task: MigrationTaskModel, monkeypatch
) -> Callable[[], Awaitable[None]]:
    """
    A callback that raises the flag, then returns once a progress flush has read it back
    into the worker's copy of the task — the only way it reaches a running copy.
    """
    noticed = asyncio.Event()
    flush = machine._maybe_flush_progress

    async def flush_and_watch(running: MigrationTaskModel, current: int) -> None:
        await flush(running, current)
        if running.cancel_requested:
            noticed.set()

    monkeypatch.setattr(machine, "_maybe_flush_progress", flush_and_watch)

    async def cancel() -> None:
        await raise_cancel_flag(task)
        await noticed.wait()

    return cancel
