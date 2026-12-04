import asyncio
from collections.abc import AsyncGenerator, AsyncIterable, Awaitable, Callable
from contextlib import suppress
from dataclasses import asdict, dataclass, replace
import json
from typing import Any

from src.constants.redis import PROGRESS_CHANNEL, TASK_NAMESPACE
from src.logger import get_logger
from src.platform.jobs.progress import GroupEnd, ProgressFrame
from src.platform.jobs.state_machine import TaskStateMachine
from src.platform.redis.redis_service import REDIS_UNAVAILABLE, RedisService

logger = get_logger("progress_bus")

#: Counts a group's tasks from the store; None when there is no such group.
SummarizeFn = Callable[[str], Awaitable[Any]]

_END_OF_STREAM = object()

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


class ProgressPublisher:
    """
    The worker's side of the bus: sends each frame a task produces to whoever is watching.

    Frames are only published, never stored: the task documents are the one stored state,
    and an observer that attaches mid-run opens with its group's counts read from them.
    """

    def __init__(self, redis: RedisService):
        """
        :param redis: The Redis the web process subscribes to.
        :type redis: RedisService
        """
        self._redis = redis

    async def publish(self, frame: ProgressFrame, group_id: str) -> None:
        """
        Send one frame to the observers of the task's group.

        The frame goes out once, on the task's channel, with ``group_id`` stamped on it;
        the web process's bus uses that field to reach the group's observers.

        A Redis failure is logged and swallowed. Progress is advisory: a task must not
        fail because nobody could be told how far it got, and observers fall back to the
        database once frames stop arriving.

        :param frame: The frame to deliver.
        :type frame: ProgressFrame
        :param group_id: The group the task belongs to.
        :type group_id: str
        :rtype: None
        """
        frame = replace(frame, group_id=group_id)
        await self._send(_progress_channel(self._redis, frame.task_id), _encode_frame(frame))

    async def publish_group_end(self, group_id: str) -> None:
        """
        Tell the group's observers that it has ended and its closing work is done.

        Failures are swallowed like ``publish``'s: observers that miss it are ended by
        their watchdog.

        :param group_id: The group that has ended.
        :type group_id: str
        :rtype: None
        """
        await self._send(
            _progress_channel(self._redis, group_id), _encode_group_end(GroupEnd(group_id))
        )

    async def relay(self, frames: AsyncIterable[ProgressFrame], group_id: str) -> None:
        """
        Publish every frame of a run, as it is produced.

        :param frames: The frames a state machine yields for one run.
        :type frames: AsyncIterable[ProgressFrame]
        :param group_id: The group the task belongs to.
        :type group_id: str
        :rtype: None
        """
        async for frame in frames:
            await self.publish(frame, group_id)

    async def _send(self, channel: str, payload: str) -> None:
        try:
            await self._redis.client.publish(channel, payload)
        except REDIS_UNAVAILABLE as e:
            logger.warning(f"Could not publish progress on {channel}: {e}")


class ProgressBus:
    """
    The web process's side of the bus: one Redis subscription, fanned out to every client
    watching a group of tasks.

    One pattern subscription over every progress channel covers everything, so attaching
    an observer never costs a Redis round trip of its own and there is no
    subscribe/unsubscribe race to get wrong. Each message is handed to the observers of
    the group it names; messages for groups nobody watches are simply dropped.

    Each observer gets its own bounded channel. A full channel drops its oldest message:
    clients only care about the newest numbers, and a slow browser must never hold up the
    reader every other observer depends on.
    """

    def __init__(
        self,
        redis: RedisService,
        watchdog_interval: float = 10.0,
        channel_size: int = 64,
    ):
        """
        :param redis: The Redis the workers publish to.
        :type redis: RedisService
        :param watchdog_interval: Seconds without a message after which an observer checks
            the store. A worker that crashes before its group's end is announced sends
            nothing more; without this the observer would wait forever.
        :type watchdog_interval: float
        :param channel_size: Messages buffered per observer before the oldest is dropped.
        :type channel_size: int
        """
        self._redis = redis
        self._watchdog_interval = watchdog_interval
        self._channel_size = channel_size

        self._channels: dict[str, set[asyncio.Queue]] = {}
        self._pubsub = None
        self._reader: asyncio.Task | None = None

    async def start(self) -> None:
        """
        Subscribe and start delivering frames. Returns once the subscription is in place,
        so a frame published afterwards is guaranteed to arrive.

        :rtype: None
        """
        self._pubsub = self._redis.client.pubsub(ignore_subscribe_messages=True)
        await self._pubsub.psubscribe(_progress_channel(self._redis, "*"))
        self._reader = asyncio.create_task(self._read_loop(), name="progress-bus-reader")

    async def stop(self) -> None:
        """
        Stop reading and end every observer's stream.

        :rtype: None
        """
        if self._reader is not None:
            self._reader.cancel()
            with suppress(asyncio.CancelledError):
                await self._reader
            self._reader = None
        if self._pubsub is not None:
            await self._pubsub.aclose()
            self._pubsub = None
        for channels in self._channels.values():
            for channel in channels:
                self._offer(channel, _END_OF_STREAM)

    async def observe(
        self,
        group_id: str,
        summarize: SummarizeFn,
        is_settled: Callable[[Any], bool],
    ) -> AsyncGenerator[GroupEvent, None]:
        """
        Yield a group's state, then its tasks' frames, until the group ends.

        A pure read: attaching never affects any task. The summary is opaque here: the bus
        only fetches it and asks whether it is settled. It is fetched again whenever a task
        ends, since only then can the counts change.

        The stream ends on the group's end, which the group's owner announces once its
        closing work is done, and not on the last task's terminal frame, which comes
        before that work. The watchdog ends it too once the counts say nothing is active,
        for a group whose end was never announced.

        The channel is registered *before* the opening summary is read, so a frame
        published in between is queued rather than lost.

        :param group_id: The group to follow.
        :type group_id: str
        :param summarize: Reads the group's counts from the store.
        :type summarize: SummarizeFn
        :param is_settled: Whether a summary describes a group with nothing left to run.
        :type is_settled: Callable[[Any], bool]
        :yield: The opening summary, then one event per relayed frame, then the final
            summary.
        :rtype: AsyncGenerator[GroupEvent, None]
        """
        channel: asyncio.Queue = asyncio.Queue(maxsize=self._channel_size)
        self._channels.setdefault(group_id, set()).add(channel)
        try:
            summary = await summarize(group_id)
            if summary is None:
                return
            yield GroupEvent(summary=summary)
            if is_settled(summary):
                return

            while True:
                try:
                    message = await asyncio.wait_for(channel.get(), self._watchdog_interval)
                except TimeoutError:
                    summary = await summarize(group_id)
                    if summary is None:
                        return
                    if is_settled(summary):
                        yield GroupEvent(summary=summary)
                        return
                    continue

                if message is _END_OF_STREAM:
                    return
                if isinstance(message, GroupEnd):
                    yield GroupEvent(summary=await summarize(group_id))
                    return
                if _is_terminal(message):
                    yield GroupEvent(summary=await summarize(group_id), frame=message)
                else:
                    yield GroupEvent(frame=message)
        finally:
            self._detach(group_id, channel)

    def _detach(self, group_id: str, channel: asyncio.Queue) -> None:
        channels = self._channels.get(group_id)
        if channels is not None:
            channels.discard(channel)
            if not channels:
                self._channels.pop(group_id, None)

    async def _read_loop(self) -> None:
        """
        Move messages from the subscription into observer channels, for as long as the bus
        runs.

        A Redis failure is logged and retried rather than ending the loop. redis-py
        re-subscribes on reconnect, and observers ride out the gap on their watchdogs.

        :rtype: None
        """
        while True:
            try:
                message = await self._pubsub.get_message(timeout=1.0)
            except asyncio.CancelledError:
                raise
            except REDIS_UNAVAILABLE as e:
                logger.warning(f"Progress subscription interrupted, retrying: {e}")
                await asyncio.sleep(1.0)
                continue
            if message is None:
                continue
            try:
                decoded = _decode(message["data"])
            except (TypeError, ValueError) as e:
                logger.warning(f"Ignoring malformed progress message: {e}")
                continue
            if decoded.group_id is not None:
                self._broadcast(decoded.group_id, decoded)

    def _broadcast(self, group_id: str, message: ProgressFrame | GroupEnd) -> None:
        # Synchronous on purpose: with no await inside, an observer detaching cannot change
        # the channel set mid-iteration.
        for channel in self._channels.get(group_id, ()):
            self._offer(channel, message)

    @staticmethod
    def _offer(channel: asyncio.Queue, item) -> None:
        if channel.full():
            with suppress(asyncio.QueueEmpty):
                channel.get_nowait()
        with suppress(asyncio.QueueFull):
            channel.put_nowait(item)
