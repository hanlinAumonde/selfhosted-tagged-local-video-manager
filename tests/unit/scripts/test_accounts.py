"""The account script ``python -m src.scripts.accounts``, run in-process via ``run(argv)``."""

import pytest

from src.config import RedisConfig
from src.features.accounts.models.user_model import Role, UserModel
from tests.unit.platform.redis.conftest import UNREACHABLE_REDIS_URL
from tests.unit.scripts.conftest import Terminal

pytestmark = pytest.mark.unit


async def _users() -> dict[str, Role]:
    return {u.username: u.role for u in await UserModel.find_all().to_list()}


class TestEnsureAdmin:
    async def test_creates_the_default_admin_on_an_empty_database(self, run_script, account_service, monkeypatch):
        """
        Given no users, ADMIN_PASSWORD set and ADMIN_USERNAME unset
        When `ensure-admin` runs
        Then it exits 0
        And an admin "AppAdmin" exists whose password is ADMIN_PASSWORD
        """
        monkeypatch.setenv("ADMIN_PASSWORD", "correct-horse")

        assert await run_script("ensure-admin") == 0

        assert await _users() == {"AppAdmin": Role.ADMIN}
        assert (await account_service.authenticate("AppAdmin", "correct-horse")).role == Role.ADMIN

    async def test_takes_the_username_from_admin_username(self, run_script, monkeypatch):
        """
        Given no users, ADMIN_USERNAME=root and ADMIN_PASSWORD set
        When `ensure-admin` runs
        Then an admin "root" exists
        """
        monkeypatch.setenv("ADMIN_USERNAME", "root")
        monkeypatch.setenv("ADMIN_PASSWORD", "correct-horse")

        assert await run_script("ensure-admin") == 0

        assert await _users() == {"root": Role.ADMIN}

    async def test_username_option_beats_admin_username(self, run_script, monkeypatch):
        """
        Given no users, ADMIN_USERNAME=root and ADMIN_PASSWORD set
        When `ensure-admin --username boss` runs
        Then an admin "boss" exists and no "root"
        """
        monkeypatch.setenv("ADMIN_USERNAME", "root")
        monkeypatch.setenv("ADMIN_PASSWORD", "correct-horse")

        assert await run_script("ensure-admin", "--username", "boss") == 0

        assert await _users() == {"boss": Role.ADMIN}

    async def test_does_nothing_when_a_renamed_admin_exists(self, run_script, account_service, capsys):
        """
        Given an admin that has been renamed to "chief", and ADMIN_PASSWORD unset
        When `ensure-admin` runs
        Then it exits 0 and prints "chief"
        And no user was created, and no password was asked for
        """
        admin = await account_service.create_user("AppAdmin", "correct-horse", Role.ADMIN)
        await account_service.change_username(str(admin.id), "chief")

        # run_script without a terminal fails the test if a password is asked for.
        assert await run_script("ensure-admin") == 0

        assert "chief" in capsys.readouterr().out
        assert await _users() == {"chief": Role.ADMIN}

    async def test_creates_an_admin_when_only_ordinary_users_exist(self, run_script, account_service, monkeypatch):
        """
        Given a user "alice" with role user, and ADMIN_PASSWORD set
        When `ensure-admin` runs
        Then an admin "AppAdmin" exists besides "alice"
        """
        await account_service.create_user("alice", "correct-horse", Role.USER)
        monkeypatch.setenv("ADMIN_PASSWORD", "battery-staple")

        assert await run_script("ensure-admin") == 0

        assert await _users() == {"alice": Role.USER, "AppAdmin": Role.ADMIN}

    async def test_invalid_password_fails_and_stores_nothing(self, run_script, monkeypatch, capsys):
        """
        Given no users and ADMIN_PASSWORD of 7 characters
        When `ensure-admin` runs
        Then it exits non-zero and says why
        And there are still no users
        """
        monkeypatch.setenv("ADMIN_PASSWORD", "short7c")

        assert await run_script("ensure-admin") != 0

        assert "password" in capsys.readouterr().err.lower()
        assert await _users() == {}

    async def test_no_password_source_fails_and_stores_nothing(self, run_script):
        """
        Given no users, ADMIN_PASSWORD unset and stdin not a terminal
        When `ensure-admin` runs
        Then it exits non-zero
        And there are still no users
        """
        assert await run_script("ensure-admin") != 0

        assert await _users() == {}

    async def test_asks_twice_on_a_terminal(self, run_script, account_service):
        """
        Given no users, ADMIN_PASSWORD unset and stdin a terminal
        And getpass answers "correct-horse" twice
        When `ensure-admin` runs
        Then it exits 0 and "correct-horse" authenticates as "AppAdmin"
        """
        terminal = Terminal("correct-horse", "correct-horse")

        assert await run_script("ensure-admin", terminal=terminal) == 0

        assert len(terminal.prompts) == 2
        assert (await account_service.authenticate("AppAdmin", "correct-horse")).role == Role.ADMIN

    async def test_mismatched_terminal_answers_fail(self, run_script):
        """
        Given no users, ADMIN_PASSWORD unset and stdin a terminal
        And getpass answers "correct-horse" then "correct-house"
        When `ensure-admin` runs
        Then it exits non-zero
        And there are still no users
        """
        assert await run_script("ensure-admin", terminal=Terminal("correct-horse", "correct-house")) != 0

        assert await _users() == {}


class TestCreateUser:
    async def test_creates_a_user_with_the_given_role(self, run_script, account_service, monkeypatch):
        """
        Given no users and TEST_PW set
        When `create-user --username alice --role user --password-env TEST_PW` runs
        Then it exits 0 and a user "alice" with role user exists, whose password is TEST_PW
        """
        monkeypatch.setenv("TEST_PW", "correct-horse")

        assert await run_script("create-user", "--username", "alice", "--role", "user", "--password-env", "TEST_PW") == 0

        assert await _users() == {"alice": Role.USER}
        assert (await account_service.authenticate("alice", "correct-horse")).username == "alice"

    async def test_leaves_an_existing_user_untouched(self, run_script, account_service, monkeypatch):
        """
        Given a user "alice" with role user and password "correct-horse"
        When `create-user --username alice --role admin --password-env TEST_PW` runs
        Then it exits 0
        And "alice" still has role user and password "correct-horse"
        """
        await account_service.create_user("alice", "correct-horse", Role.USER)
        monkeypatch.setenv("TEST_PW", "battery-staple")

        assert await run_script("create-user", "--username", "alice", "--role", "admin", "--password-env", "TEST_PW") == 0

        assert await _users() == {"alice": Role.USER}
        assert (await account_service.authenticate("alice", "correct-horse")).username == "alice"


class TestResetPassword:
    async def test_sets_the_password_and_revokes_every_session(
        self, run_script, account_service, session_store, monkeypatch
    ):
        """
        Given a user "alice" with two live sessions, and NEW_PW set
        When `reset-password --username alice --password-env NEW_PW` runs
        Then it exits 0
        And NEW_PW authenticates as "alice"
        And both sessions read as None
        """
        alice = await account_service.create_user("alice", "correct-horse", Role.USER)
        tokens = [await session_store.create(str(alice.id), Role.USER, remember=r) for r in (False, True)]
        monkeypatch.setenv("NEW_PW", "battery-staple")

        assert await run_script("reset-password", "--username", "alice", "--password-env", "NEW_PW") == 0

        assert (await account_service.authenticate("alice", "battery-staple")).id == alice.id
        for token in tokens:
            assert await session_store.read(token) is None

    async def test_unknown_user_fails_and_lists_the_admins(self, run_script, account_service, monkeypatch, capsys):
        """
        Given admins "root" and "chief", no user "AppAdmin", and NEW_PW set
        When `reset-password --username AppAdmin --password-env NEW_PW` runs
        Then it exits non-zero
        And its output names "root" and "chief"
        """
        await account_service.create_user("root", "correct-horse", Role.ADMIN)
        await account_service.create_user("chief", "correct-horse", Role.ADMIN)
        monkeypatch.setenv("NEW_PW", "battery-staple")

        assert await run_script("reset-password", "--username", "AppAdmin", "--password-env", "NEW_PW") != 0

        err = capsys.readouterr().err
        assert "root" in err and "chief" in err

    async def test_unreachable_redis_fails_after_the_password_changed(
        self, run_script, account_service, test_settings, monkeypatch, capsys
    ):
        """
        Given a user "alice", NEW_PW set, and a Redis that does not answer
        When `reset-password --username alice --password-env NEW_PW` runs
        Then it exits non-zero and says the old sessions may still be live
        And NEW_PW already authenticates as "alice"
        """
        await account_service.create_user("alice", "correct-horse", Role.USER)
        monkeypatch.setenv("NEW_PW", "battery-staple")
        monkeypatch.setattr(test_settings, "redis", RedisConfig(url=UNREACHABLE_REDIS_URL, socket_timeout=0.2))

        assert await run_script("reset-password", "--username", "alice", "--password-env", "NEW_PW") != 0

        assert "session" in capsys.readouterr().err.lower()
        assert (await account_service.authenticate("alice", "battery-staple")).username == "alice"
