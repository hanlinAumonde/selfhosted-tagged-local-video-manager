
from dataclasses import dataclass
from enum import StrEnum

class Role(StrEnum):
    ADMIN = "admin"
    USER = "user"

@dataclass(frozen=True)
class CurrentUser:
    """Who a request is from, as its session says. No username: authorising a request
    needs only the role, so it costs one Redis read and no database lookup."""

    id: str
    role: Role

@dataclass(frozen=True)
class Session:
    """What a live session says about the request carrying its token."""

    user_id: str
    role: Role
    remember: bool