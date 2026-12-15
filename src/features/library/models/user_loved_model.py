from beanie import Document, PydanticObjectId
import pymongo


class UserLovedModel(Document):
    user_id: PydanticObjectId
    video_id: PydanticObjectId
    loved_at: float

    class Settings:
        name = "user_loved"
        indexes = [
            # One row per (user, video): loving twice cannot count twice.
            pymongo.IndexModel(
                [("user_id", pymongo.ASCENDING), ("video_id", pymongo.ASCENDING)], unique=True
            ),
            pymongo.IndexModel([("user_id", pymongo.ASCENDING), ("loved_at", pymongo.DESCENDING)]),
            # A deleted video's rows are found by video alone.
            pymongo.IndexModel([("video_id", pymongo.ASCENDING)]),
        ]
