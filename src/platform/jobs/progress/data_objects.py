from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ProgressFrame:
    """
    One report of how far a background task has got.

    Deliberately unit-agnostic: ``current``/``total`` are counted in whatever the task
    measures — bytes for a file copy, frames for a transcode, documents for a rescan — and
    ``unit`` names it for anyone rendering the frame. Transports are free to republish the
    numbers under their own field names.

    Frozen because a single frame is broadcast to every observer of a task; no consumer
    may edit what the others are about to read.

    ``group_id`` is stamped on by the publisher: every task is observed through the group
    it belongs to, so the web process can hand the frame to that group's observers. The
    state machine never sets it.
    """

    task_id: str
    status: str
    current: int
    total: int
    unit: str = "bytes"
    message: str | None = None
    group_id: str | None = None

    @property
    def percentage(self) -> float:
        """
        Completion as a percentage, rounded to one decimal.

        A task whose total is unknown or not measurable reports 0 rather than raising.

        :return: Percentage complete, between 0 and 100.
        :rtype: float
        """
        if self.total <= 0:
            return 0.0
        return round(self.current / self.total * 100, 1)


@dataclass(frozen=True)
class GroupEnd:
    """
    Announces that a group of tasks has ended and everything done once for the whole group
    afterwards is finished too, so observers may now rely on its outcome.

    Distinct from a task's terminal frame: the last task's frame only says the task
    ended, and work that follows it — such as refreshing what the group changed — may
    still be under way.
    """

    group_id: str



@dataclass(frozen=True)
class GroupEvent:
    """
    What an observer of a group receives.

    ``summary`` comes with the opening event, with every task that ends, with the group's
    end and from the watchdog — the moments the counts can have changed. ``frame`` is a
    task's own frame, relayed as is.
    """

    summary: Any = None
    frame: ProgressFrame | None = None