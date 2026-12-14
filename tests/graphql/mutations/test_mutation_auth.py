"""login / logout / changePassword / changeUsername, driven through schema.execute."""

from http.cookies import SimpleCookie

import pytest

from src.context import ContextEnum
from src.errors import AuthenticationFailedError
from src.features.accounts.models.user_model import Role, UserModel
from tests.graphql.helpers import (
    CHANGE_PASSWORD,
    CHANGE_USERNAME,
    LOGIN,
    LOGOUT,
    ME,
    assert_error_contains,
    assert_no_errors,
)

pytestmark = pytest.mark.mutation


def _session_cookie(response, settings):
    """The session cookie a response sets, as a morsel, or None."""
    for name, value in response.raw_headers:
        if name == b"set-cookie":
            cookie = SimpleCookie(value.decode())
            if settings.auth.cookie_name in cookie:
                return cookie[settings.auth.cookie_name], value.decode()
    return None


@pytest.fixture
async def alice(account_service):
    return await account_service.create_user("alice", "correct-horse", Role.USER)


@pytest.fixture
def as_anonymous(graphql_context, request_auth_for):
    graphql_context[ContextEnum.REQUEST_AUTH] = request_auth_for(None)


@pytest.fixture
async def alice_sessions(alice, session_store, graphql_context, request_auth_for):
    """Two sessions of alice; this request carries the first."""
    a = await session_store.create(str(alice.id), Role.USER, remember=False)
    b = await session_store.create(str(alice.id), Role.USER, remember=False)
    graphql_context[ContextEnum.REQUEST_AUTH] = request_auth_for(a)
    return a, b


class TestLogin:
    async def test_right_password_sets_an_httponly_session_cookie(
        self, alice, as_anonymous, execute_gql, http_response, test_settings, session_store
    ):
        """
        Given a user "alice" with password "correct-horse", and an anonymous request
        When `login(username: "alice", password: "correct-horse", rememberMe: false)` runs
        Then it returns alice's id, username and role
        And the response sets the session cookie HttpOnly, SameSite=Lax, Path=/, without Max-Age
        And the cookie's token reads back as a session of alice
        """
        result = await execute_gql(LOGIN, {"username": "alice", "password": "correct-horse", "rememberMe": False})

        assert_no_errors(result)
        assert result.data["login"] == {"id": str(alice.id), "username": "alice", "role": "USER"}
        morsel, raw = _session_cookie(http_response, test_settings)
        assert "HttpOnly" in raw
        assert morsel["samesite"].lower() == "lax"
        assert morsel["path"] == "/"
        assert morsel["max-age"] == ""
        assert morsel["secure"] == ""
        session = await session_store.read(morsel.value)
        assert session.user_id == str(alice.id)
        assert session.remember is False

    async def test_remember_me_gives_the_cookie_a_long_max_age(
        self, alice, as_anonymous, execute_gql, http_response, test_settings, session_store
    ):
        """
        Given a user "alice", and an anonymous request
        When `login(..., rememberMe: true)` runs
        Then the session cookie has Max-Age = auth.remember_cookie_max_age
        """
        result = await execute_gql(LOGIN, {"username": "alice", "password": "correct-horse", "rememberMe": True})

        assert_no_errors(result)
        morsel, _ = _session_cookie(http_response, test_settings)
        assert morsel["max-age"] == str(test_settings.auth.remember_cookie_max_age)
        assert (await session_store.read(morsel.value)).remember is True

    async def test_secure_flag_follows_the_configuration(
        self, alice, as_anonymous, execute_gql, http_response, test_settings, monkeypatch
    ):
        """
        Given auth.cookie_secure = true
        When alice logs in
        Then the session cookie is Secure
        """
        monkeypatch.setattr(test_settings.auth, "cookie_secure", True)

        await execute_gql(LOGIN, {"username": "alice", "password": "correct-horse", "rememberMe": False})

        _, raw = _session_cookie(http_response, test_settings)
        assert "Secure" in raw

    async def test_wrong_password_and_unknown_user_fail_alike(
        self, alice, as_anonymous, execute_gql, http_response, test_settings
    ):
        """
        Given a user "alice"
        When `login` runs once with alice and a wrong password, and once with "nobody"
        Then both fail with the same error message
        And neither response sets a cookie
        """
        wrong = await execute_gql(LOGIN, {"username": "alice", "password": "wrong-password", "rememberMe": False})
        unknown = await execute_gql(LOGIN, {"username": "nobody", "password": "wrong-password", "rememberMe": False})

        assert wrong.errors[0].message == unknown.errors[0].message == str(AuthenticationFailedError())
        assert _session_cookie(http_response, test_settings) is None


class TestLogout:
    async def test_deletes_the_session_and_clears_the_cookie(
        self, alice_sessions, execute_gql, session_store, http_response, test_settings
    ):
        """
        Given a request authenticated by alice's session S
        When `logout` runs
        Then S reads as None
        And the response deletes the session cookie
        """
        this, other = alice_sessions

        result = await execute_gql(LOGOUT)

        assert_no_errors(result)
        assert await session_store.read(this) is None
        assert await session_store.read(other) is not None
        morsel, _ = _session_cookie(http_response, test_settings)
        assert morsel["max-age"] == "0"


class TestChangePassword:
    async def test_revokes_the_other_sessions_and_keeps_this_one(
        self, alice_sessions, execute_gql, session_store, account_service
    ):
        """
        Given alice with sessions A (this request) and B
        When `changePassword(currentPassword: "correct-horse", newPassword: "battery-staple")` runs
        Then it succeeds
        And A still reads, B reads as None
        And "battery-staple" authenticates as alice
        """
        a, b = alice_sessions

        result = await execute_gql(CHANGE_PASSWORD, {"currentPassword": "correct-horse", "newPassword": "battery-staple"})

        assert_no_errors(result)
        assert await session_store.read(a) is not None
        assert await session_store.read(b) is None
        assert (await account_service.authenticate("alice", "battery-staple")).username == "alice"

    async def test_wrong_current_password_changes_nothing(
        self, alice_sessions, execute_gql, session_store, account_service
    ):
        """
        Given alice with sessions A (this request) and B
        When `changePassword` runs with a wrong current password
        Then it fails with "Current password is incorrect"
        And A and B both still read, and "correct-horse" still authenticates
        """
        a, b = alice_sessions

        result = await execute_gql(CHANGE_PASSWORD, {"currentPassword": "wrong-password", "newPassword": "battery-staple"})

        assert_error_contains(result, "Current password is incorrect")
        assert await session_store.read(a) is not None
        assert await session_store.read(b) is not None
        assert (await account_service.authenticate("alice", "correct-horse")).username == "alice"


class TestChangeUsername:
    async def test_renames_the_current_user(self, alice, alice_sessions, execute_gql):
        """
        Given a request authenticated as alice
        When `changeUsername(username: "alicia")` runs
        Then it returns username "alicia"
        And `me` on the same session now says "alicia"
        """
        result = await execute_gql(CHANGE_USERNAME, {"username": "alicia"})

        assert_no_errors(result)
        assert result.data["changeUsername"]["username"] == "alicia"
        assert (await execute_gql(ME)).data["me"]["username"] == "alicia"

    async def test_taken_username_fails(self, alice, alice_sessions, account_service, execute_gql):
        """
        Given users alice and bob, and a request authenticated as alice
        When `changeUsername(username: "bob")` runs
        Then it fails with an error saying the username is taken
        And alice is still called "alice"
        """
        await account_service.create_user("bob", "correct-horse", Role.USER)

        result = await execute_gql(CHANGE_USERNAME, {"username": "bob"})

        assert_error_contains(result, "already taken")
        assert (await UserModel.get(alice.id)).username == "alice"
