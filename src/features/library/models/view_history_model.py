from beanie import Document, PydanticObjectId
import pymongo


class ViewHistoryModel(Document):
    user_id: PydanticObjectId
    video_id: PydanticObjectId
    viewed_at: float

    class Settings:
        name = "view_history"
        indexes = [
            # Watching again refreshes viewed_at on the one row rather than adding another.
            pymongo.IndexModel(
                [("user_id", pymongo.ASCENDING), ("video_id", pymongo.ASCENDING)], unique=True
            ),
            # Paging a user's history, and finding the rows beyond the limit to trim.
            pymongo.IndexModel([("user_id", pymongo.ASCENDING), ("viewed_at", pymongo.DESCENDING)]),
            pymongo.IndexModel([("video_id", pymongo.ASCENDING)]),
        ]
