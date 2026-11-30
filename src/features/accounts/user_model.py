from enum import StrEnum

from beanie import Document, Indexed
import pymongo


class Role(StrEnum):
    ADMIN = "admin"
    USER = "user"


class UserModel(Document):
    username: Indexed(str, pymongo.ASCENDING, unique=True)  # type: ignore
    # An argon2id encoded hash: algorithm, parameters and salt travel with it.
    password_hash: str
    # Reserved; nothing reads or writes it yet.
    email: str | None = None
    # Indexed because "is there an admin yet?" is how ensure-admin decides to do nothing.
    role: Role
    created_at: float

    class Settings:
        name = "users"
        indexes = [pymongo.IndexModel([("role", pymongo.ASCENDING)])]
