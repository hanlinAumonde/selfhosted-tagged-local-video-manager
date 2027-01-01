"""The REST routes for streams and thumbnails require a logged-in user of any role."""

from unittest.mock import AsyncMock, MagicMock

import httpx2
import pytest
import pytest_asyncio
from fastapi import FastAPI
from fastapi.responses import Response

from src.app import register_exception_handlers
from src.config import AuthConfig, RedisConfig
from src.context import get_session_store, get_settings, get_thumbnail_service, get_video_stream_service
from src.features.accounts.services.session_store import SessionStore
from src.features.accounts.models.user_model import Role
from src.features.playback import video_router
from src.features.playback.services.thumbnail_service import ThumbnailService
from src.features.playback.services.video_stream_service import VideoStreamService
from src.platform.redis.redis_service import RedisService
from tests.unit.platform.redis.conftest import UNREACHABLE_REDIS_URL

pytestmark = pytest.mark.unit

VIDEO_ID = "d0d0d0d0d0d0d0d0d0d0d0d0"
PATHS = [f"/video/stream/{VIDEO_ID}", f"/video/thumbnail?video_id={VIDEO_ID}"]
THUMBNAIL = b"\xff\xd8thumbnail"


@pytest.fixture
def session_store(redis_service, test_settings) -> SessionStore:
    return SessionStore(redis_service, test_settings.auth)


@pytest.fixture
def services():
    """The stream and thumbnail services behind the routes; their own behaviour is tested
    elsewhere, here only whether a request reaches them."""
    stream = MagicMock(spec=VideoStreamService, name="VideoStreamService")
    stream.video_stream_resolver = AsyncMock(return_value=Response(b"bytes", media_type="video/mp4"))
    thumbnail = MagicMock(spec=ThumbnailService, name="ThumbnailService")
    thumbnail.get_thumbnail = AsyncMock(return_value=Response(THUMBNAIL, media_type="image/jpeg"))
    return stream, thumbnail


def _app(store: SessionStore, services, settings) -> FastAPI:
    stream, thumbnail = services
    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(video_router.router)
    app.dependency_overrides[get_session_store] = lambda: store
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_video_stream_service] = lambda: stream
    app.dependency_overrides[get_thumbnail_service] = lambda: thumbnail
    return app


@pytest_asyncio.fixture
async def client(session_store, services, test_settings):
    transport = httpx2.ASGITransport(app=_app(session_store, services, test_settings))
    async with httpx2.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.mark.parametrize("path", PATHS)
async def test_anonymous_request_is_401(client, services, path):
    """
    Given a request without a session cookie
    When <path> is requested
    Then the status is 401
    And the stream / thumbnail service was never reached
    """
    response = await client.get(path)

    assert response.status_code == 401
    stream, thumbnail = services
    stream.video_stream_resolver.assert_not_awaited()
    thumbnail.get_thumbnail.assert_not_awaited()


@pytest.mark.parametrize("path", PATHS)
async def test_dead_cookie_is_401_and_cleared(client, test_settings, path):
    """
    Given a request carrying a cookie whose session no longer exists
    When <path> is requested
    Then the status is 401
    And the response deletes the session cookie
    """
    name = test_settings.auth.cookie_name

    response = await client.get(path, headers={"cookie": f"{name}=expired-token"})

    assert response.status_code == 401
    set_cookie = response.headers["set-cookie"]
    assert set_cookie.startswith(f"{name}=")
    assert "Max-Age=0" in set_cookie


async def test_ordinary_user_may_fetch_a_thumbnail(client, session_store, test_settings):
    """
    Given a request carrying a live session of user "alice" (not an admin)
    When /video/thumbnail is requested for an existing video
    Then the thumbnail is returned
    """
    token = await session_store.create("e0e0e0e0e0e0e0e0e0e0e0e0", Role.USER, remember=False)

    response = await client.get(PATHS[1], headers={"cookie": f"{test_settings.auth.cookie_name}={token}"})

    assert response.status_code == 200
    assert response.content == THUMBNAIL


async def test_unreachable_session_store_is_503(services, test_settings):
    """
    Given a request carrying a session cookie, and a Redis that does not answer
    When /video/thumbnail is requested
    Then the status is 503
    """
    redis = RedisService(RedisConfig(url=UNREACHABLE_REDIS_URL, socket_timeout=0.2))
    store = SessionStore(redis, test_settings.auth)
    transport = httpx2.ASGITransport(app=_app(store, services, test_settings))
    try:
        async with httpx2.AsyncClient(transport=transport, base_url="http://test") as c:
            response = await c.get(PATHS[1], headers={"cookie": f"{test_settings.auth.cookie_name}=some-token"})
    finally:
        await redis.aclose()

    assert response.status_code == 503
