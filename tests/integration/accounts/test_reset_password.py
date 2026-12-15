"""
Journey: the first admin is created by the account script, forgets the password, and an
operator resets it. Crosses MongoDB (the user) and Redis (the sessions).
"""

import pytest

from src.config import Settings
from src.features.accounts.models.user_model import UserModel
from src.scripts import accounts
from tests.integration.graphql_documents import LOGIN, ME

pytestmark = pytest.mark.integration


@pytest.fixture
def account_script(integration_settings: Settings, monkeypatch):
    """The script as an operator runs it, against this test's database and Redis. Its
    Mongo connect step is skipped: the test database is already registered, under a root
    user that authenticates against ``admin`` rather than the application database."""
    async def _already_connected(_mongo_config):
        return None

    monkeypatch.setattr(accounts, "setup_mongo", _already_connected)
    monkeypatch.setattr(accounts, "init_settings", lambda: integration_settings)

    async def _run(*argv: str) -> int:
        return await accounts.run(list(argv), is_terminal=lambda: False)
    return _run


async def _log_in(device, password: str) -> dict:
    return await device.gql(LOGIN, {"username": "AppAdmin", "password": password, "rememberMe": True})


async def test_reset_password_ends_every_session_and_keeps_the_account(account_script, new_device, monkeypatch):
    """
    Given an empty database, and `ensure-admin` run with ADMIN_PASSWORD "first-password"
    And the admin logged in over HTTP on two devices
    When `reset-password --username AppAdmin` runs with "second-password"
    Then `me` is null on both devices
    And "first-password" no longer logs in, "second-password" does
    And the admin's id is the one ensure-admin created
    """
    monkeypatch.delenv("ADMIN_USERNAME", raising=False)
    monkeypatch.setenv("ADMIN_PASSWORD", "first-password")
    assert await account_script("ensure-admin") == 0
    admin_id = str((await UserModel.find_one(UserModel.username == "AppAdmin")).id)
    devices = [new_device(), new_device()]
    for device in devices:
        assert (await _log_in(device, "first-password"))["data"]["login"]["id"] == admin_id

    monkeypatch.setenv("NEW_PASSWORD", "second-password")
    assert await account_script("reset-password", "--username", "AppAdmin", "--password-env", "NEW_PASSWORD") == 0

    for device in devices:
        assert (await device.gql(ME))["data"]["me"] is None
    assert "errors" in await _log_in(new_device(), "first-password")
    assert (await _log_in(new_device(), "second-password"))["data"]["login"]["id"] == admin_id
