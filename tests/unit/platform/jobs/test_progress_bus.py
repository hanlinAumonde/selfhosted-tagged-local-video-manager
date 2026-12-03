"""Progress frames travelling from a worker process to the web process over Redis.

Runs against the real Redis testcontainer: publishing, the single pattern subscription
in the web process, the database snapshot an observer opens with and the watchdog are all
exercised for real.
"""

import asyncio

import pytest
import pytest_asyncio
from redis.asyncio import Redis

from src.config import RedisConfig

from src.platform.jobs.progress import ProgressFrame
from src.platform.jobs.progress_bus import ProgressBus, ProgressPublisher
from src.platform.jobs.task_model import TaskStatus
from src.platform.redis.redis_service import RedisService

pytestmark = pytest.mark.unit

def _frame(task_id: str, status: TaskStatus, current: int = 0, total: int = 100) -> ProgressFrame:
    return ProgressFrame(task_id=task_id, status=status.value, current=current, total=total)


class _Snapshots:
    """A stand-in for the DB snapshot lookup: returns whatever state the test sets."""

    def __init__(self, frame: ProgressFrame | None = None):
        self.frame = frame
        self.calls: list[str] = []

    async def __call__(self, task_id: str) -> ProgressFrame | None:
        self.calls.append(task_id)
        return self.frame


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


async def _publish_before_anyone_watches(bus, publisher, frame: ProgressFrame) -> None:
    """Publish a frame and wait until the bus has dispatched it, so an observer attached
    afterwards cannot receive it."""
    witness = bus.observe(frame.task_id, _Snapshots(_frame(frame.task_id, TaskStatus.PENDING)))
    await anext(witness)
    await publisher.publish(frame)
    await asyncio.wait_for(anext(witness), timeout=2)
    await witness.aclose()


async def _rest(stream, timeout: float = 2.0) -> list[ProgressFrame]:
    """Consume a stream to its end, failing the test if it does not end in time."""

    async def _collect():
        return [frame async for frame in stream]

    return await asyncio.wait_for(_collect(), timeout)


class TestPublisher:
    # Scenario: publishing leaves nothing behind in Redis
    #   Given a ProgressPublisher on prefix "pfx"
    #   When it publishes a PROCESSING frame and then a COMPLETED frame for task "t1"
    #   Then no key exists under "pfx:task:" — the database is the only stored state
    async def test_publishing_stores_no_key_for_the_task(self, redis, publisher, prefix):
        await publisher.publish(_frame("t1", TaskStatus.PROCESSING, 40))
        await publisher.publish(_frame("t1", TaskStatus.COMPLETED, 100))

        assert [key async for key in redis.scan_iter(match=f"{prefix}:task:*")] == []


class TestObserve:
    # Scenario: an observer joining mid-run opens with the stored state, then follows live
    #   Given task "t1" already running, with PROCESSING 40 published before anyone watched
    #   And a snapshot function that returns PROCESSING at 30 — the last flushed progress
    #   When a client observes "t1"
    #   Then the first frame it receives is the PROCESSING snapshot at 30
    #   And when the publisher then sends PROCESSING 60 and COMPLETED 100
    #   Then the client receives those frames and the stream ends after COMPLETED
    async def test_an_observer_joining_mid_run_opens_with_the_snapshot_then_follows(
        self, bus_factory, publisher
    ):
        bus = await bus_factory()
        await _publish_before_anyone_watches(bus, publisher, _frame("t1", TaskStatus.PROCESSING, 40))
        snapshots = _Snapshots(_frame("t1", TaskStatus.PROCESSING, 30))

        stream = bus.observe("t1", snapshots)
        first = await anext(stream)

        assert (first.status, first.current) == ("PROCESSING", 30)
        assert snapshots.calls == ["t1"]
        await publisher.publish(_frame("t1", TaskStatus.PROCESSING, 60))
        await publisher.publish(_frame("t1", TaskStatus.COMPLETED, 100))
        rest = await _rest(stream)
        assert [(f.status, f.current) for f in rest] == [("PROCESSING", 60), ("COMPLETED", 100)]

    async def test_observer_follows_live_frames_until_a_terminal_frame(
        self, bus_factory, publisher
    ):
        # Given a client observing PENDING task "t1"
        bus = await bus_factory()
        stream = bus.observe("t1", _Snapshots(_frame("t1", TaskStatus.PENDING)))
        opening = await anext(stream)

        # When a publisher sends PROCESSING 10, PROCESSING 50, then COMPLETED 100 for "t1"
        await publisher.publish(_frame("t1", TaskStatus.PROCESSING, 10))
        await publisher.publish(_frame("t1", TaskStatus.PROCESSING, 50))
        await publisher.publish(_frame("t1", TaskStatus.COMPLETED, 100))

        # Then the client receives the opening frame followed by those three frames in order
        # And the stream ends after the COMPLETED frame
        rest = await _rest(stream)
        assert opening.status == "PENDING"
        assert [(f.status, f.current) for f in rest] == [
            ("PROCESSING", 10), ("PROCESSING", 50), ("COMPLETED", 100),
        ]

    async def test_observing_a_settled_task_yields_its_state_and_ends(self, bus_factory):
        # Given task "t1" whose snapshot is COMPLETED
        bus = await bus_factory()
        snapshots = _Snapshots(_frame("t1", TaskStatus.COMPLETED, 100))

        # When a client observes "t1"
        frames = await _rest(bus.observe("t1", snapshots))

        # Then it receives exactly the COMPLETED frame and the stream ends
        assert [f.status for f in frames] == ["COMPLETED"]

    async def test_every_observer_of_a_task_receives_every_frame(self, bus_factory, publisher):
        # Given two clients observing PENDING task "t1"
        bus = await bus_factory()
        snapshots = _Snapshots(_frame("t1", TaskStatus.PENDING))
        first, second = bus.observe("t1", snapshots), bus.observe("t1", snapshots)
        await anext(first)
        await anext(second)

        # When a publisher sends PROCESSING 30 then COMPLETED 100 for "t1"
        await publisher.publish(_frame("t1", TaskStatus.PROCESSING, 30))
        await publisher.publish(_frame("t1", TaskStatus.COMPLETED, 100))

        # Then each client receives both frames
        for stream in (first, second):
            assert [f.status for f in await _rest(stream)] == ["PROCESSING", "COMPLETED"]

    async def test_frames_of_another_task_are_not_delivered(self, bus_factory, publisher):
        # Given a client observing PENDING task "t1"
        bus = await bus_factory()
        stream = bus.observe("t1", _Snapshots(_frame("t1", TaskStatus.PENDING)))
        await anext(stream)

        # When a publisher sends PROCESSING 30 for "t2" and then COMPLETED for "t1"
        await publisher.publish(_frame("t2", TaskStatus.PROCESSING, 30))
        await publisher.publish(_frame("t1", TaskStatus.COMPLETED, 100))

        # Then the client never receives a frame for "t2"
        assert [f.task_id for f in await _rest(stream)] == ["t1"]

    async def test_detaching_one_observer_leaves_the_others_receiving(
        self, bus_factory, publisher
    ):
        # Given two clients observing PENDING task "t1"
        bus = await bus_factory()
        snapshots = _Snapshots(_frame("t1", TaskStatus.PENDING))
        first, second = bus.observe("t1", snapshots), bus.observe("t1", snapshots)
        await anext(first)
        await anext(second)

        # When the first client stops consuming its stream
        await first.aclose()
        # And a publisher sends COMPLETED for "t1"
        await publisher.publish(_frame("t1", TaskStatus.COMPLETED, 100))

        # Then the second client still receives the COMPLETED frame
        assert [f.status for f in await _rest(second)] == ["COMPLETED"]


class TestIdleSubscription:
    async def test_a_frame_published_after_an_idle_longer_than_the_socket_timeout_still_arrives(
        self, redis_url, redis_prefix,
    ):
        # Given a ProgressBus and a ProgressPublisher built on one RedisService
        #   whose socket_timeout is 0.5 seconds
        service = RedisService(
            RedisConfig(url=redis_url, socket_timeout=0.5, key_prefix=redis_prefix)
        )
        bus = ProgressBus(service, watchdog_interval=60)
        await bus.start()
        publisher = ProgressPublisher(service)
        try:
            # And a client observing task "t1", which opened with its PENDING snapshot
            stream = bus.observe("t1", _Snapshots(_frame("t1", TaskStatus.PENDING)))
            assert (await anext(stream)).status == "PENDING"

            # When nothing is published for 1.5 seconds
            await asyncio.sleep(1.5)
            # And then a COMPLETED frame for "t1" is published
            await publisher.publish(_frame("t1", TaskStatus.COMPLETED, 100))

            # Then the observer receives that COMPLETED frame and its stream ends
            frames = await _rest(stream)
            assert [f.status for f in frames] == ["COMPLETED"]
        finally:
            await bus.stop()
            await service.aclose()


class TestWatchdog:
    async def test_stream_ends_when_the_task_settled_without_a_terminal_frame(
        self, bus_factory
    ):
        # Given a bus with a 0.2 second watchdog
        bus = await bus_factory(watchdog_interval=0.2)
        # And a client observing task "t1" whose snapshot is PENDING
        snapshots = _Snapshots(_frame("t1", TaskStatus.PENDING))
        stream = bus.observe("t1", snapshots)
        await anext(stream)

        # When the snapshot turns CANCELLED and no frame is ever published
        snapshots.frame = _frame("t1", TaskStatus.CANCELLED)

        # Then the client receives the CANCELLED snapshot and the stream ends
        assert [f.status for f in await _rest(stream)] == ["CANCELLED"]

    async def test_stream_keeps_waiting_while_the_task_is_still_active(
        self, bus_factory, publisher
    ):
        # Given a bus with a 0.2 second watchdog
        bus = await bus_factory(watchdog_interval=0.2)
        # And a client observing task "t1" whose snapshot stays PROCESSING
        stream = bus.observe("t1", _Snapshots(_frame("t1", TaskStatus.PROCESSING, 5)))
        await anext(stream)
        rest = asyncio.create_task(_rest(stream, timeout=5))

        # When one second passes without any frame
        await asyncio.sleep(1)
        assert not rest.done()
        # And then a publisher sends COMPLETED for "t1"
        await publisher.publish(_frame("t1", TaskStatus.COMPLETED, 100))

        # Then the client's stream ends with that COMPLETED frame
        frames = await rest
        assert frames[-1].status == "COMPLETED"


class TestSlowObserver:
    async def test_a_lagging_observer_loses_its_oldest_frames_not_the_newest(
        self, bus_factory, publisher
    ):
        # Given a bus whose observer channels hold 2 frames
        bus = await bus_factory(channel_size=2)
        # And a client observing task "t1" that does not consume
        stream = bus.observe("t1", _Snapshots(_frame("t1", TaskStatus.PENDING)))
        await anext(stream)

        # When 5 PROCESSING frames at 1..5 are published followed by COMPLETED
        for current in range(1, 6):
            await publisher.publish(_frame("t1", TaskStatus.PROCESSING, current))
        await publisher.publish(_frame("t1", TaskStatus.COMPLETED, 100))
        await asyncio.sleep(0.3)

        # Then once the client resumes consuming, the last frame it receives is COMPLETED
        frames = await _rest(stream)
        assert frames[-1].status == "COMPLETED"
        # And it receives fewer than 6 live frames
        assert len(frames) < 6


class TestRetriedTask:
    # Scenario: a retried task is not reported as still failed
    #   Given task "t1" whose FAILED frame from an earlier run was published
    #   And a snapshot function that returns a PENDING frame for "t1", as after a retry
    #   When a client observes "t1"
    #   Then the first frame it receives is the PENDING snapshot, not the FAILED frame
    #   And when the publisher then sends PROCESSING 50 and COMPLETED 100
    #   Then the client receives those frames and the stream ends after COMPLETED
    async def test_a_retried_task_does_not_open_with_its_previous_failure(
        self, bus_factory, publisher
    ):
        bus = await bus_factory()
        await _publish_before_anyone_watches(bus, publisher, _frame("t1", TaskStatus.FAILED, 30))
        snapshots = _Snapshots(_frame("t1", TaskStatus.PENDING))

        stream = bus.observe("t1", snapshots)
        first = await asyncio.wait_for(anext(stream), timeout=2)

        assert first.status == "PENDING"
        await publisher.publish(_frame("t1", TaskStatus.PROCESSING, 50))
        await publisher.publish(_frame("t1", TaskStatus.COMPLETED, 100))
        rest = await _rest(stream)
        assert [(f.status, f.current) for f in rest] == [("PROCESSING", 50), ("COMPLETED", 100)]
