from dataclasses import replace
from typing import AsyncIterable

from src.logger import get_logger

from src.platform.jobs.progress.data_objects import GroupEnd, ProgressFrame
from src.platform.jobs.progress.utils import (
    _encode_frame, 
    _encode_group_end, 
    _progress_channel
)
from src.platform.redis.redis_service import RedisService

logger = get_logger("progress_publisher")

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
        await self._send(
            _progress_channel(self._redis, frame.task_id), 
            _encode_frame(frame)
        )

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
            _progress_channel(self._redis, group_id), 
            _encode_group_end(GroupEnd(group_id))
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
        except RedisService.UNAVAILABLE_ERRORS as e:
            logger.warning(f"Could not publish progress on {channel}: {e}")

