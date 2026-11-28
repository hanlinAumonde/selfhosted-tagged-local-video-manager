from typing import Callable

import pytest

from src.config import Settings
from src.features.accounts.account_service import AccountService
from src.features.accounts.user_model import Role
from src.features.catalog.video_model import VideoModel
from src.scripts import migrate_legacy_user_data

#: The indexes the pre-account VideoModel declared on the fields the script removes.
LEGACY_INDEXES = {
    "lastViewTime_-1": [("lastViewTime", -1)],
    "loved_-1": [("loved", -1)],
    "loved_-1_lastViewTime_-1": [("loved", -1), ("lastViewTime", -1)],
    "viewCount_-1_lastViewTime_-1": [("viewCount", -1), ("lastViewTime", -1)],
}


@pytest.fixture(autouse=True)
def _database(init_db):
    """Every library journey reads and writes users' marks."""


@pytest.fixture
def legacy_script(integration_settings: Settings, monkeypatch) -> Callable:
    """The script as an operator runs it, against this test's database. Its Mongo connect
    step is skipped: the test database is already registered, under a root user that
    authenticates against ``admin`` rather than the application database."""
    async def _already_connected(_mongo_config):
        return None

    monkeypatch.setattr(migrate_legacy_user_data, "setup_mongo", _already_connected)
    monkeypatch.setattr(migrate_legacy_user_data, "init_settings", lambda: integration_settings)

    async def _run(*argv: str) -> int:
        return await migrate_legacy_user_data.run(list(argv))
    return _run


@pytest.fixture
def make_user(real_account_service: AccountService) -> Callable:
    """Create a real account; returns its id."""
    async def _make(username: str, role: Role) -> str:
        return str((await real_account_service.create_user(username, "a-password", role)).id)
    return _make


@pytest.fixture
def insert_legacy_video() -> Callable:
    """Insert a video the way the pre-account code stored it, through the raw collection:
    the model no longer has ``loved`` / ``lastViewTime``, nor a ``lovedCount``."""
    async def _insert(name: str, *, loved: bool = False, last_view_time: float = 0.0,
                      last_modify_time: float = 1700000000.0) -> str:
        result = await VideoModel.get_pymongo_collection().insert_one({
            "category": "Test-category",
            "path": f"Test-category/Test-resource/{name}.mp4",
            "isDir": False,
            "lastModifyTime": last_modify_time,
            "name": name,
            "size": 1000.0,
            "tags": [],
            "viewCount": 0,
            "loved": loved,
            "lastViewTime": last_view_time,
        })
        return str(result.inserted_id)
    return _insert


@pytest.fixture
def create_legacy_indexes() -> Callable:
    async def _create() -> None:
        collection = VideoModel.get_pymongo_collection()
        for name, keys in LEGACY_INDEXES.items():
            await collection.create_index(keys, name=name)
    return _create
