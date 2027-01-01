"""
Journey: alice logs in on two devices, changes her password on one of them.

Over real HTTP (httpx2 + ASGITransport against the app's GraphQL route), so the cookie
really travels: Set-Cookie on login, the cookie on every later request.
"""

import pytest

from src.features.accounts.models.user_model import Role
from tests.integration.graphql_documents import CHANGE_PASSWORD, GET_TOP_TAGS, LOGIN, LOGOUT, ME

pytestmark = pytest.mark.integration


async def _log_in(device, password: str = "correct-horse") -> dict:
    return await device.gql(LOGIN, {"username": "alice", "password": password, "rememberMe": False})


@pytest.fixture
async def alice(real_account_service):
    return await real_account_service.create_user("alice", "correct-horse", Role.USER)


async def test_changing_the_password_logs_out_the_other_devices_only(alice, new_device):
    """
    Given user alice, logged in on device A and on device B (two cookie jars)
    When alice changes her password on device A
    Then `me` on device A is still alice
    And `me` on device B is null, and B's next protected query is UNAUTHENTICATED
    And logging in with the old password fails and with the new one succeeds
    """
    a, b = new_device(), new_device()
    await _log_in(a)
    await _log_in(b)

    changed = await a.gql(CHANGE_PASSWORD, {"currentPassword": "correct-horse", "newPassword": "battery-staple"})

    assert changed["data"] == {"changePassword": True}
    assert (await a.gql(ME))["data"]["me"]["username"] == "alice"
    assert (await b.gql(ME))["data"]["me"] is None
    assert (await b.gql(GET_TOP_TAGS))["errors"][0]["extensions"]["code"] == "UNAUTHENTICATED"
    assert "errors" in await _log_in(new_device(), "correct-horse")
    assert (await _log_in(new_device(), "battery-staple"))["data"]["login"]["username"] == "alice"


async def test_logout_ends_only_that_device(alice, new_device, integration_settings):
    """
    Given user alice, logged in on device A and on device B
    When alice logs out on device A
    Then `me` on device A is null and A's cookie has been cleared
    And `me` on device B is still alice
    """
    a, b = new_device(), new_device()
    await _log_in(a)
    await _log_in(b)
    assert a.cookie(integration_settings.auth.cookie_name) is not None

    assert (await a.gql(LOGOUT))["data"] == {"logout": True}

    assert a.cookie(integration_settings.auth.cookie_name) is None
    assert (await a.gql(ME))["data"]["me"] is None
    assert (await b.gql(ME))["data"]["me"]["username"] == "alice"
