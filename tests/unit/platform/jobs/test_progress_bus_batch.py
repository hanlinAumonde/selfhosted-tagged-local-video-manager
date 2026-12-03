"""Progress for a batch of tasks: child frames carry their batch id on the task channel, and
observers that follow a whole batch rather than one task.

Runs against the real Redis testcontainer. The batch summary is opaque to the bus; the
tests hand it a stand-in summarizer and a settled-check.
"""

import asyncio
import json

import pytest

from src.platform.jobs.task_model import TaskStatus
from tests.unit.platform.jobs.test_progress_bus import (  # noqa: F401  (fixtures)
    _frame,
    _rest,
    _Snapshots,
    bus_factory,
    prefix,
    publisher,
    redis,
)

pytestmark = pytest.mark.unit


class _Summaries:
    """A stand-in for the batch summary lookup: returns whatever the test sets."""

    def __init__(self, value: dict | None):
        self.value = value

    async def __call__(self, batch_id: str) -> dict | None:
        return self.value


def _settled(summary: dict) -> bool:
    return summary["active"] == 0


async def _next(stream, timeout: float = 2.0):
    return await asyncio.wait_for(anext(stream), timeout)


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


class TestPublishingForABatch:
    async def test_a_child_frame_travels_on_its_task_channel_carrying_the_batch_id(
        self, redis, prefix, publisher,
    ):
        """
        Scenario: a child's frame goes out once, on its task's channel, naming its batch
          Given a subscriber to channel "pfx:task:t1:progress"
          And a subscriber to pattern "pfx:batch:*"
          When a PROCESSING frame for task "t1" is published with batch id "B"
          Then the task subscriber receives that frame once, with batch_id "B"
          And the batch-pattern subscriber receives nothing
        """
        task_sub = redis.pubsub(ignore_subscribe_messages=True)
        batch_sub = redis.pubsub(ignore_subscribe_messages=True)
        await task_sub.subscribe(f"{prefix}:task:t1:progress")
        await batch_sub.psubscribe(f"{prefix}:batch:*")
        try:
            await publisher.publish(_frame("t1", TaskStatus.PROCESSING, 40), batch_id="B")

            received = await _messages(task_sub)
            assert [(m["task_id"], m["current"], m["batch_id"]) for m in received] == [
                ("t1", 40, "B")
            ]
            assert await _messages(batch_sub) == []
        finally:
            await task_sub.aclose()
            await batch_sub.aclose()

    async def test_a_frame_outside_any_batch_names_no_batch(self, redis, prefix, publisher):
        """
        Scenario: a task outside any batch publishes as before
          Given a subscriber to channel "pfx:task:t1:progress"
          When a PROCESSING frame for task "t1" is published without a batch id
          Then the subscriber receives that frame with no batch_id
        """
        task_sub = redis.pubsub(ignore_subscribe_messages=True)
        await task_sub.subscribe(f"{prefix}:task:t1:progress")
        try:
            await publisher.publish(_frame("t1", TaskStatus.PROCESSING, 40))

            assert [m["batch_id"] for m in await _messages(task_sub)] == [None]
        finally:
            await task_sub.aclose()


class TestObservingABatch:
    async def test_opens_with_the_summary(self, bus_factory):
        """
        Scenario: an observer first learns where the batch stands
          Given a summarizer that reports batch "B" as 3 children with 3 active
          When batch "B" is observed
          Then the first event carries that summary and no frame
        """
        bus = await bus_factory()
        summary = {"total": 3, "active": 3}

        stream = bus.observe_batch("B", _Summaries(summary), _settled)
        try:
            opening = await _next(stream)
        finally:
            await stream.aclose()

        assert opening.summary == summary
        assert opening.frame is None

    async def test_forwards_child_frames(self, bus_factory, publisher):
        """
        Scenario: frames of the batch's children are relayed as they arrive
          Given an observer of batch "B" that has received its opening summary
          When PROCESSING frames for children "t1" and then "t2" are published with batch id "B"
          Then the observer receives events carrying those two frames, in order
          And neither event carries a summary
        """
        bus = await bus_factory()
        stream = bus.observe_batch("B", _Summaries({"total": 2, "active": 2}), _settled)
        try:
            await _next(stream)

            await publisher.publish(_frame("t1", TaskStatus.PROCESSING, 10), batch_id="B")
            await publisher.publish(_frame("t2", TaskStatus.PROCESSING, 20), batch_id="B")
            events = [await _next(stream), await _next(stream)]
        finally:
            await stream.aclose()

        assert [(e.frame.task_id, e.frame.current) for e in events] == [("t1", 10), ("t2", 20)]
        assert [e.summary for e in events] == [None, None]

    async def test_does_not_forward_frames_of_another_batch(self, bus_factory, publisher):
        """
        Scenario: an observer only hears its own batch
          Given an observer of batch "B1"
          When a PROCESSING frame for task "t9" is published with batch id "B2"
          Then the observer of "B1" receives no event for it
        """
        bus = await bus_factory()
        stream = bus.observe_batch("B1", _Summaries({"total": 1, "active": 1}), _settled)
        try:
            await _next(stream)

            await publisher.publish(_frame("t9", TaskStatus.PROCESSING, 90), batch_id="B2")
            await publisher.publish(_frame("t1", TaskStatus.PROCESSING, 10), batch_id="B1")
            event = await _next(stream)
        finally:
            await stream.aclose()

        assert event.frame.task_id == "t1"

    async def test_a_terminal_child_frame_comes_with_a_fresh_summary(self, bus_factory, publisher):
        """
        Scenario: when a child ends the observer gets the new counts with it
          Given an observer of batch "B" whose summarizer now reports 1 of 2 children completed
          When a COMPLETED frame for child "t1" is published with batch id "B"
          Then the observer receives one event carrying that frame and the fresh summary
        """
        bus = await bus_factory()
        summaries = _Summaries({"total": 2, "active": 2, "completed": 0})
        stream = bus.observe_batch("B", summaries, _settled)
        try:
            await _next(stream)
            summaries.value = {"total": 2, "active": 1, "completed": 1}

            await publisher.publish(_frame("t1", TaskStatus.COMPLETED, 100), batch_id="B")
            event = await _next(stream)
        finally:
            await stream.aclose()

        assert (event.frame.task_id, event.frame.status) == ("t1", "COMPLETED")
        assert event.summary == {"total": 2, "active": 1, "completed": 1}

    async def test_ends_once_the_summary_is_settled(self, bus_factory, publisher):
        """
        Scenario: the stream ends with the batch
          Given an observer of batch "B"
          And the summarizer reports every child ended once "t2" completes
          When a COMPLETED frame for the last child "t2" is published with batch id "B"
          Then the observer's stream ends after that event
        """
        bus = await bus_factory()
        summaries = _Summaries({"total": 2, "active": 1})
        stream = bus.observe_batch("B", summaries, _settled)
        await _next(stream)
        summaries.value = {"total": 2, "active": 0}

        await publisher.publish(_frame("t2", TaskStatus.COMPLETED, 100), batch_id="B")
        rest = await _rest(stream)

        assert [(e.frame.task_id, e.summary) for e in rest] == [("t2", {"total": 2, "active": 0})]

    async def test_an_already_settled_batch_ends_after_its_summary(self, bus_factory):
        """
        Scenario: observing a batch that has already ended
          Given a summarizer that reports batch "B" as settled
          When batch "B" is observed
          Then exactly one event is received, carrying that summary
          And the stream ends
        """
        bus = await bus_factory()

        events = await _rest(bus.observe_batch("B", _Summaries({"total": 2, "active": 0}), _settled))

        assert [(e.summary, e.frame) for e in events] == [({"total": 2, "active": 0}, None)]

    async def test_an_unknown_batch_yields_nothing(self, bus_factory):
        """
        Scenario: observing a batch that does not exist
          Given a summarizer that returns None for batch "B"
          When batch "B" is observed
          Then the stream ends without any event
        """
        bus = await bus_factory()

        assert await _rest(bus.observe_batch("B", _Summaries(None), _settled)) == []

    async def test_watchdog_ends_a_batch_whose_last_child_sent_no_frame(self, bus_factory):
        """
        Scenario: a child settled with no frame — cancelled while queued, or its worker
          died — still lets the observer finish
          Given a bus with a watchdog interval of 0.1 seconds
          And an observer of batch "B" whose summarizer starts reporting it settled
            without any frame being published
          When the watchdog interval passes
          Then the observer receives an event carrying the settled summary
          And the stream ends
        """
        bus = await bus_factory(watchdog_interval=0.1)
        summaries = _Summaries({"total": 1, "active": 1})
        stream = bus.observe_batch("B", summaries, _settled)
        await _next(stream)
        summaries.value = {"total": 1, "active": 0}

        rest = await _rest(stream)

        assert [(e.summary, e.frame) for e in rest] == [({"total": 1, "active": 0}, None)]

    async def test_each_observer_receives_a_batch_child_frame_once(self, bus_factory, publisher):
        """
        Scenario: one frame, dispatched by its fields to every kind of observer once
          Given an observer of task "t1", an observer of task "t2" and an observer of batch "B"
          When a PROCESSING frame for "t1" is published with batch id "B"
          And a PROCESSING frame for "t2" is published without a batch id
          And COMPLETED frames for "t1" (batch "B") and "t2" follow
          Then the observer of "t1" receives its two frames, each once
          And the observer of "t2" receives its two frames, each once
          And the observer of "B" receives only the frames of "t1", each once
        """
        bus = await bus_factory()
        first = bus.observe("t1", _Snapshots(_frame("t1", TaskStatus.PENDING)))
        second = bus.observe("t2", _Snapshots(_frame("t2", TaskStatus.PENDING)))
        batch = bus.observe_batch("B", _Summaries({"total": 1, "active": 1}), _settled)
        await _next(first)
        await _next(second)
        await _next(batch)

        await publisher.publish(_frame("t1", TaskStatus.PROCESSING, 10), batch_id="B")
        await publisher.publish(_frame("t2", TaskStatus.PROCESSING, 20))
        await publisher.publish(_frame("t1", TaskStatus.COMPLETED, 100), batch_id="B")
        await publisher.publish(_frame("t2", TaskStatus.COMPLETED, 100))
        batch_events = [await _next(batch), await _next(batch)]
        await batch.aclose()

        assert [(f.status, f.current) for f in await _rest(first)] == [
            ("PROCESSING", 10), ("COMPLETED", 100),
        ]
        assert [(f.status, f.current) for f in await _rest(second)] == [
            ("PROCESSING", 20), ("COMPLETED", 100),
        ]
        assert [(e.frame.task_id, e.frame.status) for e in batch_events] == [
            ("t1", "PROCESSING"), ("t1", "COMPLETED"),
        ]
