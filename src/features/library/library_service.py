import time

from beanie import PydanticObjectId
from bson.errors import InvalidId

from src.errors import DatabaseOperationError, VideoNotFoundError
from src.features.catalog.video_model import VideoModel
from src.features.library.user_loved_model import UserLovedModel
from src.features.library.view_history_model import ViewHistoryModel
from src.logger import get_logger

logger = get_logger("library_service")


def _object_id(video_id: str, operation: str) -> PydanticObjectId:
    try:
        return PydanticObjectId(str(video_id))
    except (InvalidId, TypeError):
        raise DatabaseOperationError(operation, f"videoId-{video_id}")


class LibraryService:
    """
    A user's relation to videos: what they loved and what they watched.

    Knows nothing of who is asking: callers pass the user id, so the same rules serve
    GraphQL, a script, or a test that never builds a schema.
    """

    def __init__(self, view_history_limit: int):
        self.view_history_limit = view_history_limit

    async def set_loved(self, user_id: str, video_id: str, loved: bool) -> int:
        """
        Love or unlove a video for one user.

        ``lovedCount`` moves only when a row was really inserted or really deleted, and the
        unique (user, video) index decides that, so a repeated click never counts twice.

        :param user_id: The user's id.
        :type user_id: str
        :param video_id: The video's id.
        :type video_id: str
        :param loved: True to love, False to unlove.
        :type loved: bool
        :return: The video's lovedCount after the change.
        :rtype: int
        :raises VideoNotFoundError: If no video has that id; nothing is written.
        :raises DatabaseOperationError: If the id is malformed.
        """
        vid = _object_id(video_id, "set_video_loved")
        # Checked first so a mark can never point at a video that does not exist.
        if await VideoModel.find_one({"_id": vid}) is None:
            raise VideoNotFoundError(str(video_id))

        key = {"user_id": PydanticObjectId(user_id), "video_id": vid}
        loved_rows = UserLovedModel.get_pymongo_collection()
        if loved:
            result = await loved_rows.update_one(
                key, {"$setOnInsert": {"loved_at": time.time()}}, upsert=True
            )
            delta = 1 if result.upserted_id is not None else 0
        else:
            result = await loved_rows.delete_one(key)
            delta = -result.deleted_count

        videos = VideoModel.get_pymongo_collection()
        if delta:
            await videos.update_one({"_id": vid}, {"$inc": {"lovedCount": delta}})
        stored = await videos.find_one({"_id": vid}, {"lovedCount": 1})
        return (stored or {}).get("lovedCount", 0)

    async def loved_among(self, user_id: str, video_ids: list[str]) -> set[str]:
        """
        Which of the given videos this user loved, in one query for the whole list.

        :param user_id: The user's id.
        :type user_id: str
        :param video_ids: The videos about to be shown.
        :type video_ids: list[str]
        :return: The ids, as strings, of the ones the user loved.
        :rtype: set[str]
        """
        if not video_ids:
            return set()
        rows = await UserLovedModel.find({
            "user_id": PydanticObjectId(user_id),
            "video_id": {"$in": [PydanticObjectId(str(v)) for v in video_ids]},
        }).to_list()
        return {str(r.video_id) for r in rows}

    async def record_view(self, user_id: str, video_id: str) -> None:
        """
        Put a video at the top of a user's history, dropping the oldest rows beyond the limit.

        :param user_id: The user's id.
        :type user_id: str
        :param video_id: The video watched.
        :type video_id: str
        :rtype: None
        """
        uid = PydanticObjectId(user_id)
        history = ViewHistoryModel.get_pymongo_collection()
        await history.update_one(
            {"user_id": uid, "video_id": _object_id(video_id, "record_video_view")},
            {"$set": {"viewed_at": time.time()}},
            upsert=True,
        )
        await self.trim_history(user_id)

    async def trim_history(self, user_id: str) -> None:
        """
        Drop a user's oldest history rows beyond ``view_history_limit``.

        :param user_id: The user's id.
        :type user_id: str
        :rtype: None
        """
        history = ViewHistoryModel.get_pymongo_collection()
        # Normally at most one row is past the limit, and the (user, viewed_at) index
        # serves the skip, so this stays cheap however long the history is.
        beyond = (
            history.find({"user_id": PydanticObjectId(user_id)}, {"_id": 1})
            .sort("viewed_at", -1)
            .skip(self.view_history_limit)
        )
        stale_ids = [row["_id"] async for row in beyond]
        if stale_ids:
            await history.delete_many({"_id": {"$in": stale_ids}})

    async def forget(self, video_ids: list[str]) -> None:
        """
        Drop every user's loved marks and history of videos that have been deleted.

        :param video_ids: The deleted videos.
        :type video_ids: list[str]
        :rtype: None
        """
        if not video_ids:
            return
        ids = {"video_id": {"$in": [PydanticObjectId(str(v)) for v in video_ids]}}
        await UserLovedModel.get_pymongo_collection().delete_many(ids)
        await ViewHistoryModel.get_pymongo_collection().delete_many(ids)
