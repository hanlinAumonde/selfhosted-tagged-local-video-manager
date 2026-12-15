from typing import Callable

import pytest
from beanie import PydanticObjectId

from src.features.library.services.library_service import LibraryService
from src.features.library.models.user_loved_model import UserLovedModel
from src.features.library.models.view_history_model import ViewHistoryModel

#: Two users; no user document backs them, the library only stores their ids.
ALICE = "a11ce0000000000000000001"
BOB = "b0b000000000000000000002"


@pytest.fixture
def library(init_db) -> LibraryService:
    return LibraryService(view_history_limit=1000)


@pytest.fixture
def library_with_limit(init_db) -> Callable[[int], LibraryService]:
    return lambda limit: LibraryService(view_history_limit=limit)


@pytest.fixture
def loved_rows() -> Callable:
    """(user_id, video_id) of every stored loved row, as strings."""
    async def _rows() -> set[tuple[str, str]]:
        return {(str(r.user_id), str(r.video_id)) for r in await UserLovedModel.find_all().to_list()}
    return _rows


@pytest.fixture
def history_rows() -> Callable:
    """(user_id, video_id) -> viewed_at of every stored history row."""
    async def _rows() -> dict[tuple[str, str], float]:
        return {
            (str(r.user_id), str(r.video_id)): r.viewed_at
            for r in await ViewHistoryModel.find_all().to_list()
        }
    return _rows


@pytest.fixture
def add_history() -> Callable:
    """Insert a history row directly, at a chosen time."""
    async def _add(user_id: str, video_id, viewed_at: float) -> None:
        await ViewHistoryModel(
            user_id=PydanticObjectId(user_id), video_id=PydanticObjectId(str(video_id)), viewed_at=viewed_at
        ).insert()
    return _add


@pytest.fixture
def add_loved() -> Callable:
    """Insert a loved row directly, at a chosen time."""
    async def _add(user_id: str, video_id, loved_at: float) -> None:
        await UserLovedModel(
            user_id=PydanticObjectId(user_id), video_id=PydanticObjectId(str(video_id)), loved_at=loved_at
        ).insert()
    return _add
