from dataclasses import asdict
import json

from src.constants.redis import PROGRESS_CHANNEL, TASK_NAMESPACE

from src.platform.jobs.progress.data_objects import GroupEnd, ProgressFrame
from src.platform.jobs.state_machine import TaskStateMachine
from src.platform.redis.redis_service import RedisService


_KIND_TASK = "task"
_KIND_GROUP_END = "group_end"


def _progress_channel(redis: RedisService, owner_id: str) -> str:
    # A group's end goes out on a channel named after the group. It matches the same
    # pattern as every task's channel, so the web process still needs one subscription.
    return redis.key(TASK_NAMESPACE, owner_id, PROGRESS_CHANNEL)


def _encode_frame(frame: ProgressFrame) -> str:
    return json.dumps({"kind": _KIND_TASK, **asdict(frame)})


def _encode_group_end(end: GroupEnd) -> str:
    return json.dumps({"kind": _KIND_GROUP_END, **asdict(end)})


def _decode(raw: str | bytes) -> ProgressFrame | GroupEnd:
    fields = json.loads(raw)
    kind = fields.pop("kind", _KIND_TASK)
    if kind == _KIND_GROUP_END:
        return GroupEnd(**fields)
    return ProgressFrame(**fields)


def _is_terminal(frame: ProgressFrame) -> bool:
    return frame.status in TaskStateMachine.TERMINAL_STATUSES

