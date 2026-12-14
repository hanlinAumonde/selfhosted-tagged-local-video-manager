from typing import AsyncGenerator, Callable

import pytest
import pytest_asyncio

from src.config import AuthConfig, RedisConfig, Settings
from src.features.accounts.services.account_service import AccountService
from src.features.accounts.services.session_store import SessionStore
from src.platform.redis.redis_service import RedisService
from tests.unit.platform.redis.conftest import UNREACHABLE_REDIS_URL


@pytest.fixture
def account_service(init_db, test_settings: Settings) -> AccountService:
    return AccountService(validation=test_settings.validation)


@pytest.fixture
def auth_config() -> AuthConfig:
    return AuthConfig(session_ttl=43200, remember_me_ttl=1296000, renew_interval=3600)


@pytest.fixture
def session_store(redis_service: RedisService, auth_config: AuthConfig) -> SessionStore:
    return SessionStore(redis_service, auth_config)


@pytest_asyncio.fixture
async def unreachable_session_store(auth_config: AuthConfig) -> AsyncGenerator[SessionStore, None]:
    redis = RedisService(RedisConfig(url=UNREACHABLE_REDIS_URL, socket_timeout=0.2))
    yield SessionStore(redis, auth_config)
    await redis.aclose()


@pytest.fixture
def redis_keys(redis_service: RedisService) -> Callable:
    """Every key under this test's prefix, so a test can assert what was (not) written."""
    async def _keys() -> list[str]:
        return [k async for k in redis_service.client.scan_iter(match=redis_service.key("*"))]
    return _keys
