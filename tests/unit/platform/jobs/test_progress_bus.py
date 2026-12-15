"""Progress frames travelling from a worker process to the web process over Redis.

Tasks are observed by the group they belong to: an observer follows every task of one
group until the group ends. Runs against the real Redis testcontainer: publishing, the
single pattern subscription in the web process and the watchdog are all exercised for
real. The group summary is opaque to the bus; the tests hand it a stand-in summarizer
and a settled-check.
"""

import asyncio
from contextlib import suppress
import json

import pytest
import pytest_asyncio
from redis.asyncio import Redis

from src.config import RedisConfig

from src.platform.jobs.progress.data_objects import ProgressFrame
from src.platform.jobs.progress.progress_bus import ProgressBus
from src.platform.jobs.progress.progress_publisher import ProgressPublisher
from src.platform.jobs.task_model import TaskStatus
from src.platform.redis.redis_service import RedisService

pytestmark = pytest.mark.unit


def _frame(task_id: str, status: TaskStatus, current: int = 0, total: int = 100) -> ProgressFrame:
    return ProgressFrame(task_id=task_id, status=status.value, current=current, total=total)


class _Summaries:
    """A stand-in for the group summary lookup: returns whatever the test sets."""

    def __init__(self, value: dict | None):
        self.value = value
        self.calls = 0

    async def __call__(self, group_id: str) -> dict | None:
        self.calls += 1
        return self.value


def _settled(summary: dict) -> bool:
    return summary["active"] == 0


@pytest.fixture
def redis(redis_service: RedisService) -> Redis:
    """The service's own client, for inspecting what landed in Redis."""
    return redis_service.client


@pytest.fixture
def prefix(redis_prefix: str) -> str:
    # A fresh namespace per test, so frames from one test can never reach another.
    return redis_prefix


@pytest.fixture
def publisher(redis_service) -> ProgressPublisher:
    return ProgressPublisher(redis_service)


@pytest_asyncio.fixture
async def bus_factory(redis_service):
    buses: list[ProgressBus] = []

    async def _create(**kwargs) -> ProgressBus:
        bus = ProgressBus(redis_service, **kwargs)
        await bus.start()
        buses.append(bus)
        return bus

    yield _create
    for bus in buses:
        await bus.stop()


async def _next(stream, timeout: float = 2.0):
    return await asyncio.wait_for(anext(stream), timeout)


async def _rest(stream, timeout: float = 2.0) -> list:
    """Consume a stream to its end, failing the test if it does not end in time."""

    async def _collect():
        return [event async for event in stream]

    return await asyncio.wait_for(_collect(), timeout)


async def _messages(pubsub, window: float = 0.5) -> list[dict]:
    """Everything delivered within ``window`` seconds. A filtered subscribe confirmation
    reads as None too, so a None does not mean the stream is drained."""
    received = []
    deadline = asyncio.get_running_loop().time() + window
    while (remaining := deadline - asyncio.get_running_loop().time()) > 0:
        message = await pubsub.get_message(timeout=remaining)
        if message is not None:
            received.append(json.loads(message["data"]))
    return received


class TestPublisher:
    async def test_publishing_stores_no_key(self, redis, publisher, prefix):
        """
        Scenario: publishing leaves nothing behind in Redis
          Given a ProgressPublisher on prefix "pfx"
          When it publishes a PROCESSING frame and a COMPLETED frame for task "t1" of group "G"
          And then the end of group "G"
          Then no key exists under "pfx:" — the database is the only stored state
        """
        await publisher.publish(_frame("t1", TaskStatus.PROCESSING, 40), "G")
        await publisher.publish(_frame("t1", TaskStatus.COMPLETED, 100), "G")
        await publisher.publish_group_end("G")

        assert [key async for key in redis.scan_iter(match=f"{prefix}:*")] == []

    async def test_a_task_frame_travels_once_on_its_task_channel_naming_its_group(
        self, redis, prefix, publisher,
    ):
        """
        Scenario: a task's frame goes out once, on its task's channel, naming its group
          Given a subscriber to channel "pfx:task:t1:progress"
          When a PROCESSING frame at 40 for task "t1" is published for group "G"
          Then the subscriber receives one message: a task frame for "t1" at 40 in group "G"
        """
        sub = redis.pubsub(ignore_subscribe_messages=True)
        await sub.subscribe(f"{prefix}:task:t1:progress")
        try:
            await publisher.publish(_frame("t1", TaskStatus.PROCESSING, 40), "G")

            received = await _messages(sub)
        finally:
            await sub.aclose()

        assert [(m["kind"], m["task_id"], m["current"], m["group_id"]) for m in received] == [
            ("task", "t1", 40, "G")
        ]

    async def test_a_group_end_names_its_group_and_no_task(self, redis, prefix, publisher):
        """
        Scenario: the end of a group is one message that names no task
          Given a subscriber to every progress channel under "pfx"
          When the end of group "G" is published
          Then the subscriber receives one message: a group end for "G" without a task id
        """
        sub = redis.pubsub(ignore_subscribe_messages=True)
        await sub.psubscribe(f"{prefix}:task:*:progress")
        try:
            await publisher.publish_group_end("G")

            received = await _messages(sub)
        finally:
            await sub.aclose()

        assert [(m["kind"], m["group_id"], m.get("task_id")) for m in received] == [
            ("group_end", "G", None)
        ]


class TestOpening:
    async def test_an_observer_joining_mid_run_opens_with_the_counts_only(self, bus_factory):
        """
        Scenario: an observer first learns where the group stands, with no task's progress
          Given a summarizer that reports group "G" as 3 tasks with 3 active
          When group "G" is observed
          Then the first event carries that summary and no frame
        """
        bus = await bus_factory()
        summary = {"total": 3, "active": 3}

        stream = bus.observe("G", _Summaries(summary), _settled)
        try:
            opening = await _next(stream)
        finally:
            await stream.aclose()

        assert (opening.summary, opening.frame) == (summary, None)

    async def test_an_already_settled_group_ends_after_its_summary(self, bus_factory):
        """
        Scenario: observing a group that has already ended
          Given a summarizer that reports group "G" as settled
          When group "G" is observed
          Then exactly one event is received, carrying that summary, and the stream ends
        """
        bus = await bus_factory()

        events = await _rest(bus.observe("G", _Summaries({"total": 2, "active": 0}), _settled))

        assert [(e.summary, e.frame) for e in events] == [({"total": 2, "active": 0}, None)]

    async def test_an_unknown_group_yields_nothing(self, bus_factory):
        """
        Scenario: observing a group that does not exist
          Given a summarizer that returns None for group "G"
          When group "G" is observed
          Then the stream ends without any event
        """
        bus = await bus_factory()

        assert await _rest(bus.observe("G", _Summaries(None), _settled)) == []


class TestFollowing:
    async def test_task_frames_of_the_group_are_relayed_in_order(self, bus_factory, publisher):
        """
        Scenario: frames of the group's tasks are relayed as they arrive
          Given an observer of group "G" that has received its opening summary
          When PROCESSING frames for tasks "t1" and then "t2" are published for group "G"
          Then the observer receives events carrying those two frames, in order, without summaries
        """
        bus = await bus_factory()
        stream = bus.observe("G", _Summaries({"total": 2, "active": 2}), _settled)
        try:
            await _next(stream)

            await publisher.publish(_frame("t1", TaskStatus.PROCESSING, 10), "G")
            await publisher.publish(_frame("t2", TaskStatus.PROCESSING, 20), "G")
            events = [await _next(stream), await _next(stream)]
        finally:
            await stream.aclose()

        assert [(e.frame.task_id, e.frame.current, e.summary) for e in events] == [
            ("t1", 10, None), ("t2", 20, None),
        ]

    async def test_frames_of_another_group_are_not_relayed(self, bus_factory, publisher):
        """
        Scenario: an observer only hears its own group
          Given an observer of group "G1"
          When a PROCESSING frame for task "t9" is published for group "G2"
          And then a PROCESSING frame for task "t1" for group "G1"
          Then the first event the observer receives is for "t1"
        """
        bus = await bus_factory()
        stream = bus.observe("G1", _Summaries({"total": 1, "active": 1}), _settled)
        try:
            await _next(stream)

            await publisher.publish(_frame("t9", TaskStatus.PROCESSING, 90), "G2")
            await publisher.publish(_frame("t1", TaskStatus.PROCESSING, 10), "G1")
            event = await _next(stream)
        finally:
            await stream.aclose()

        assert event.frame.task_id == "t1"

    async def test_the_last_tasks_terminal_frame_brings_fresh_counts_but_does_not_end_the_stream(
        self, bus_factory, publisher,
    ):
        """
        Scenario: a task's end updates the counts; only the group's end closes the stream
          Given an observer of group "G" whose summarizer now reports no task active
          When a COMPLETED frame for its last task "t1" is published for group "G"
          Then the observer receives one event carrying that frame and the settled summary
          And its stream is still open half a second later
        """
        bus = await bus_factory()
        summaries = _Summaries({"total": 1, "active": 1})
        stream = bus.observe("G", summaries, _settled)
        try:
            await _next(stream)
            summaries.value = {"total": 1, "active": 0}

            await publisher.publish(_frame("t1", TaskStatus.COMPLETED, 100), "G")
            event = await _next(stream)
            pending = asyncio.ensure_future(anext(stream))
            done, _ = await asyncio.wait({pending}, timeout=0.5)
            pending.cancel()
            with suppress(asyncio.CancelledError, StopAsyncIteration):
                await pending
        finally:
            await stream.aclose()

        assert (event.frame.task_id, event.frame.status) == ("t1", "COMPLETED")
        assert event.summary == {"total": 1, "active": 0}
        assert done == set()

    async def test_the_group_end_brings_the_final_counts_and_ends_the_stream(
        self, bus_factory, publisher,
    ):
        """
        Scenario: the group's end is what closes the stream
          Given an observer of group "G" that has received the COMPLETED frame of its last task
          And the summarizer reports 1 completed and none active
          When the end of group "G" is published
          Then the observer receives one event carrying the summary read afresh, and no frame
          And the stream ends
        """
        bus = await bus_factory()
        summaries = _Summaries({"total": 1, "active": 1})
        stream = bus.observe("G", summaries, _settled)
        await _next(stream)
        summaries.value = {"total": 1, "active": 0, "completed": 1}
        await publisher.publish(_frame("t1", TaskStatus.COMPLETED, 100), "G")
        await _next(stream)
        reads_before_end = summaries.calls

        await publisher.publish_group_end("G")
        rest = await _rest(stream)

        assert [(e.summary, e.frame) for e in rest] == [
            ({"total": 1, "active": 0, "completed": 1}, None)
        ]
        assert summaries.calls == reads_before_end + 1

    async def test_every_observer_of_a_group_receives_each_frame_once(self, bus_factory, publisher):
        """
        Scenario: one frame reaches every observer of its group exactly once
          Given two observers of group "G"
          When a PROCESSING frame for "t1" and then the end of group "G" are published
          Then each observer receives the frame once and then the final summary, and ends
        """
        bus = await bus_factory()
        summaries = _Summaries({"total": 1, "active": 1})
        first = bus.observe("G", summaries, _settled)
        second = bus.observe("G", summaries, _settled)
        await _next(first)
        await _next(second)

        await publisher.publish(_frame("t1", TaskStatus.PROCESSING, 10), "G")
        summaries.value = {"total": 1, "active": 0}
        await asyncio.sleep(0.2)
        await publisher.publish_group_end("G")

        for stream in (first, second):
            events = await _rest(stream)
            assert [(e.frame.current if e.frame else None, e.summary) for e in events] == [
                (10, None), (None, {"total": 1, "active": 0}),
            ]

    async def test_detaching_one_observer_leaves_the_others_receiving(
        self, bus_factory, publisher
    ):
        """
        Scenario: an observer leaving does not affect the others
          Given two observers of group "G"
          When the first stops consuming its stream
          And a PROCESSING frame for "t1" is published for group "G"
          Then the second observer still receives it
        """
        bus = await bus_factory()
        summaries = _Summaries({"total": 1, "active": 1})
        first = bus.observe("G", summaries, _settled)
        second = bus.observe("G", summaries, _settled)
        await _next(first)
        await _next(second)

        await first.aclose()
        await publisher.publish(_frame("t1", TaskStatus.PROCESSING, 10), "G")
        try:
            event = await _next(second)
        finally:
            await second.aclose()

        assert event.frame.task_id == "t1"


class TestIdleSubscription:
    async def test_a_frame_published_after_an_idle_longer_than_the_socket_timeout_still_arrives(
        self, redis_url, redis_prefix,
    ):
        """
        Scenario: a long quiet spell does not break the subscription
          Given a bus and a publisher on one RedisService whose socket_timeout is 0.5 seconds
          And an observer of group "G" that has received its opening summary
          When nothing is published for 1.5 seconds
          And then a PROCESSING frame for task "t1" of group "G" is published
          Then the observer receives that frame
        """
        service = RedisService(
            RedisConfig(url=redis_url, socket_timeout=0.5, key_prefix=redis_prefix)
        )
        bus = ProgressBus(service, watchdog_interval=60)
        await bus.start()
        publisher = ProgressPublisher(service)
        try:
            stream = bus.observe("G", _Summaries({"total": 1, "active": 1}), _settled)
            await _next(stream)

            await asyncio.sleep(1.5)
            await publisher.publish(_frame("t1", TaskStatus.PROCESSING, 10), "G")

            event = await _next(stream)
            await stream.aclose()
            assert event.frame.task_id == "t1"
        finally:
            await bus.stop()
            await service.aclose()


class TestWatchdog:
    async def test_the_watchdog_ends_a_group_that_settled_without_a_group_end(self, bus_factory):
        """
        Scenario: a group whose end was never announced — its worker died before settling —
          still lets the observer finish
          Given a bus with a watchdog interval of 0.1 seconds
          And an observer of group "G" whose summarizer starts reporting it settled
            without anything being published
          When the watchdog interval passes
          Then the observer receives an event carrying the settled summary, and the stream ends
        """
        bus = await bus_factory(watchdog_interval=0.1)
        summaries = _Summaries({"total": 1, "active": 1})
        stream = bus.observe("G", summaries, _settled)
        await _next(stream)
        summaries.value = {"total": 1, "active": 0}

        rest = await _rest(stream)

        assert [(e.summary, e.frame) for e in rest] == [({"total": 1, "active": 0}, None)]

    async def test_the_watchdog_keeps_waiting_while_a_task_is_still_active(
        self, bus_factory, publisher
    ):
        """
        Scenario: a quiet but unfinished group is not ended by the watchdog
          Given a bus with a watchdog interval of 0.2 seconds
          And an observer of group "G" whose summarizer keeps reporting one task active
          When one second passes without any frame
          Then the stream has not ended
          And when the end of group "G" is then published, the stream ends
        """
        bus = await bus_factory(watchdog_interval=0.2)
        summaries = _Summaries({"total": 1, "active": 1})
        stream = bus.observe("G", summaries, _settled)
        await _next(stream)
        rest = asyncio.create_task(_rest(stream, timeout=5))

        await asyncio.sleep(1)
        assert not rest.done()
        summaries.value = {"total": 1, "active": 0}
        await publisher.publish_group_end("G")

        assert [e.summary for e in await rest] == [{"total": 1, "active": 0}]


class TestSlowObserver:
    async def test_a_lagging_observer_loses_its_oldest_frames_not_the_newest(
        self, bus_factory, publisher
    ):
        """
        Scenario: a slow observer keeps the newest frames
          Given a bus whose observer channels hold 2 frames
          And an observer of group "G" that does not consume
          When 5 PROCESSING frames at 1..5 for task "t1" are published, then the group's end
          Then once the observer resumes, its last event is the final summary
          And it receives fewer than 6 events
        """
        bus = await bus_factory(channel_size=2)
        summaries = _Summaries({"total": 1, "active": 1})
        stream = bus.observe("G", summaries, _settled)
        await _next(stream)

        for current in range(1, 6):
            await publisher.publish(_frame("t1", TaskStatus.PROCESSING, current), "G")
        summaries.value = {"total": 1, "active": 0}
        await publisher.publish_group_end("G")
        await asyncio.sleep(0.3)

        events = await _rest(stream)
        assert (events[-1].summary, events[-1].frame) == ({"total": 1, "active": 0}, None)
        assert len(events) < 6
