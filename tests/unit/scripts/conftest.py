from typing import Callable

import pytest

from src.config import RedisConfig, Settings
from src.features.accounts.services.account_service import AccountService
from src.features.accounts.services.session_store import SessionStore
from src.platform.redis.redis_service import RedisService
from src.scripts import accounts


@pytest.fixture(autouse=True)
def script_environment(init_db, test_settings: Settings, redis_url: str, redis_prefix: str, monkeypatch):
    """
    Run the script against the test containers. ``init_db`` has already registered the
    models on the test Mongo, whose root user authenticates against ``admin`` rather than
    the application database, so the script's own connect step is skipped; its Redis
    connection is built from the settings, pointed at the test container here.
    """
    async def _already_connected(_mongo_config):
        return None

    monkeypatch.setattr(accounts, "setup_mongo", _already_connected)
    monkeypatch.setattr(test_settings, "redis", RedisConfig(url=redis_url, key_prefix=redis_prefix))
    for name in ("ADMIN_USERNAME", "ADMIN_PASSWORD", "TEST_PW", "NEW_PW"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def account_service(test_settings: Settings) -> AccountService:
    return AccountService(validation=test_settings.validation)


@pytest.fixture
def session_store(redis_service: RedisService, test_settings: Settings) -> SessionStore:
    return SessionStore(redis_service, test_settings.auth)


class Terminal:
    """Stands in for the operator at a terminal: answers getpass prompts in order."""

    def __init__(self, *answers: str):
        self.answers = list(answers)
        self.prompts: list[str] = []

    def getpass(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return self.answers.pop(0)


@pytest.fixture
def run_script() -> Callable:
    """Run the script in-process. ``terminal`` None means stdin is not a terminal."""
    async def _run(*argv: str, terminal: Terminal | None = None) -> int:
        return await accounts.run(
            list(argv),
            getpass=terminal.getpass if terminal else _never_asked,
            is_terminal=lambda: terminal is not None,
        )
    return _run


def _never_asked(prompt: str) -> str:
    raise AssertionError(f"asked for a password without a terminal: {prompt}")
