"""RequestAuth: who is making this request, as read from its session cookie."""

import pytest
from starlette.requests import HTTPConnection
from starlette.responses import Response

from src.features.accounts.services.request_auth import CurrentUser, RequestAuth
from src.features.accounts.models.user_model import Role

pytestmark = pytest.mark.unit

USER_ID = "656565656565656565656565"


def _connection(scope_type: str, cookie: str | None) -> HTTPConnection:
    headers = [(b"cookie", cookie.encode())] if cookie else []
    return HTTPConnection({"type": scope_type, "headers": headers, "path": "/graphql"})


def _auth(session_store, auth_config, scope_type="http", cookie=None):
    response = Response()
    auth = RequestAuth.from_connection(_connection(scope_type, cookie), response, session_store, auth_config)
    return auth, response


def _cookie(auth_config, token: str) -> str:
    return f"{auth_config.cookie_name}={token}"


async def test_no_cookie_is_anonymous(session_store, auth_config):
    """
    Given a request without the session cookie
    When its user is asked for
    Then None is returned
    And no Set-Cookie is added to the response
    """
    auth, response = _auth(session_store, auth_config)

    assert await auth.user() is None
    assert "set-cookie" not in response.headers


async def test_live_cookie_is_its_sessions_user(session_store, auth_config):
    """
    Given a request carrying the cookie of a live session for admin U
    When its user is asked for
    Then CurrentUser(id U, role admin) is returned
    """
    token = await session_store.create(USER_ID, Role.ADMIN, remember=False)
    auth, _ = _auth(session_store, auth_config, cookie=_cookie(auth_config, token))

    assert await auth.user() == CurrentUser(id=USER_ID, role=Role.ADMIN)


async def test_dead_cookie_is_anonymous_and_is_cleared(session_store, auth_config):
    """
    Given a request carrying a cookie whose session no longer exists
    When its user is asked for
    Then None is returned
    And the response carries a Set-Cookie that deletes the session cookie
    """
    auth, response = _auth(session_store, auth_config, cookie=_cookie(auth_config, "expired-token"))

    assert await auth.user() is None
    set_cookie = response.headers["set-cookie"]
    assert set_cookie.startswith(f"{auth_config.cookie_name}=")
    assert "Max-Age=0" in set_cookie


async def test_http_request_reads_the_session_once(session_store, auth_config):
    """
    Given an HTTP request carrying a live cookie
    And its user has been asked for once
    When the session is deleted and its user is asked for again
    Then the same user is returned: one request sees one answer
    """
    token = await session_store.create(USER_ID, Role.USER, remember=False)
    auth, _ = _auth(session_store, auth_config, cookie=_cookie(auth_config, token))
    first = await auth.user()

    await session_store.delete(token)

    assert await auth.user() == first


async def test_websocket_rereads_the_session_on_every_call(session_store, auth_config):
    """
    Given a WebSocket connection carrying a live cookie
    And its user has been asked for once
    When the session is deleted and its user is asked for again
    Then None is returned
    So a subscription opened after logout is refused
    """
    token = await session_store.create(USER_ID, Role.USER, remember=False)
    auth, _ = _auth(session_store, auth_config, scope_type="websocket", cookie=_cookie(auth_config, token))
    assert await auth.user() is not None

    await session_store.delete(token)

    assert await auth.user() is None
