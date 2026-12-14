"""AccountService: who a user is, and the account operations that need no session."""

import pytest
from argon2 import PasswordHasher

from src.errors import AuthenticationFailedError, IncorrectPasswordError, InputValidationError, UserNotFoundError
from src.features.accounts.services.account_service import AccountService
from src.features.accounts.models.user_model import Role, UserModel

pytestmark = pytest.mark.unit


class _CountingHasher(PasswordHasher):
    """A real hasher that also counts how often it verified."""

    def __init__(self):
        super().__init__()
        self.verifications = 0

    def verify(self, hash, password):
        self.verifications += 1
        return super().verify(hash, password)


class TestAuthenticate:
    async def test_correct_password_returns_the_user(self, account_service):
        """
        Given a user "alice" whose password is "correct-horse"
        When someone authenticates as "alice" with "correct-horse"
        Then the user "alice" is returned
        """
        alice = await account_service.create_user("alice", "correct-horse", Role.USER)

        user = await account_service.authenticate("alice", "correct-horse")

        assert user.id == alice.id
        assert user.username == "alice"

    async def test_wrong_password_is_refused(self, account_service):
        """
        Given a user "alice" whose password is "correct-horse"
        When someone authenticates as "alice" with "wrong-password"
        Then AuthenticationFailedError is raised
        """
        await account_service.create_user("alice", "correct-horse", Role.USER)

        with pytest.raises(AuthenticationFailedError):
            await account_service.authenticate("alice", "wrong-password")

    async def test_unknown_username_is_refused_with_the_same_error(self, account_service):
        """
        Given no user named "nobody"
        When someone authenticates as "nobody"
        Then AuthenticationFailedError is raised, with the same message as for a wrong password
        """
        await account_service.create_user("alice", "correct-horse", Role.USER)
        with pytest.raises(AuthenticationFailedError) as wrong_password:
            await account_service.authenticate("alice", "wrong-password")

        with pytest.raises(AuthenticationFailedError) as unknown_user:
            await account_service.authenticate("nobody", "wrong-password")

        assert str(unknown_user.value) == str(wrong_password.value)

    async def test_unknown_username_still_costs_one_password_verification(self, init_db, test_settings):
        """
        Given no user named "nobody"
        When someone authenticates as "nobody"
        Then one argon2 verification still runs (against a fixed dummy hash)
        So response time does not tell whether a username exists
        """
        hasher = _CountingHasher()
        service = AccountService(validation=test_settings.validation, hasher=hasher)

        with pytest.raises(AuthenticationFailedError):
            await service.authenticate("nobody", "whatever-password")

        assert hasher.verifications == 1

    async def test_outdated_hash_is_rehashed_on_success(self, init_db, test_settings):
        """
        Given a user whose stored hash was made with weaker argon2 parameters than the current ones
        When they authenticate with the right password
        Then the stored hash is replaced by one made with the current parameters
        And the same password still authenticates
        """
        weak = AccountService(
            validation=test_settings.validation,
            hasher=PasswordHasher(time_cost=1, memory_cost=8, parallelism=1),
        )
        await weak.create_user("alice", "correct-horse", Role.USER)
        current_hasher = PasswordHasher()
        stored_before = (await UserModel.find_one(UserModel.username == "alice")).password_hash
        assert current_hasher.check_needs_rehash(stored_before)

        current = AccountService(validation=test_settings.validation, hasher=current_hasher)
        await current.authenticate("alice", "correct-horse")

        stored_after = (await UserModel.find_one(UserModel.username == "alice")).password_hash
        assert not current_hasher.check_needs_rehash(stored_after)
        assert (await current.authenticate("alice", "correct-horse")).username == "alice"


class TestCreateUser:
    async def test_creates_a_user_whose_password_authenticates(self, account_service):
        """
        Given an empty users collection
        When create_user("alice", "correct-horse", role=user) runs
        Then a user "alice" with role user exists
        And the stored hash is an argon2id hash, not the password
        And "correct-horse" authenticates as "alice"
        """
        await account_service.create_user("alice", "correct-horse", Role.USER)

        stored = await UserModel.find_one(UserModel.username == "alice")
        assert stored.role == Role.USER
        assert stored.password_hash.startswith("$argon2id$")
        assert "correct-horse" not in stored.password_hash
        assert (await account_service.authenticate("alice", "correct-horse")).id == stored.id

    async def test_username_is_trimmed(self, account_service):
        """
        Given an empty users collection
        When create_user("  alice  ", ...) runs
        Then the stored username is "alice"
        """
        await account_service.create_user("  alice  ", "correct-horse", Role.USER)

        assert [u.username for u in await UserModel.find_all().to_list()] == ["alice"]

    @pytest.mark.parametrize("username", ["ab", "a" * 33, "al ice", "ali\x07ce", "   "])
    async def test_invalid_username_is_refused(self, account_service, username):
        """
        Given an empty users collection
        When create_user is given a username that, once trimmed, is shorter than 3,
            longer than 32, or contains whitespace or a control character
        Then InputValidationError on field "username" is raised
        And no user was stored
        """
        with pytest.raises(InputValidationError) as error:
            await account_service.create_user(username, "correct-horse", Role.USER)

        assert error.value.field == "username"
        assert await UserModel.count() == 0

    @pytest.mark.parametrize("password", ["short7c", "x" * 129])
    async def test_invalid_password_is_refused(self, account_service, password):
        """
        Given an empty users collection
        When create_user is given a password shorter than 8 or longer than 128 characters
        Then InputValidationError on field "password" is raised
        And no user was stored
        """
        with pytest.raises(InputValidationError) as error:
            await account_service.create_user("alice", password, Role.USER)

        assert error.value.field == "password"
        assert await UserModel.count() == 0

    async def test_boundary_lengths_are_accepted(self, account_service):
        """
        Given an empty users collection
        When create_user is given a 3- and a 32-character username, with 8- and 128-character passwords
        Then both users exist
        """
        await account_service.create_user("abc", "x" * 8, Role.USER)
        await account_service.create_user("a" * 32, "x" * 128, Role.USER)

        assert await UserModel.count() == 2

    async def test_duplicate_username_is_refused(self, account_service):
        """
        Given a user "alice"
        When create_user("alice", ...) runs again
        Then InputValidationError on field "username" is raised
        And there is still exactly one "alice", with its original password
        """
        await account_service.create_user("alice", "correct-horse", Role.USER)

        with pytest.raises(InputValidationError) as error:
            await account_service.create_user("alice", "battery-staple", Role.ADMIN)

        assert error.value.field == "username"
        assert await UserModel.find(UserModel.username == "alice").count() == 1
        assert (await account_service.authenticate("alice", "correct-horse")).role == Role.USER

    async def test_usernames_are_case_sensitive(self, account_service):
        """
        Given a user "alice"
        When create_user("Alice", ...) runs
        Then both "alice" and "Alice" exist as separate users
        """
        await account_service.create_user("alice", "correct-horse", Role.USER)
        await account_service.create_user("Alice", "battery-staple", Role.USER)

        assert {u.username for u in await UserModel.find_all().to_list()} == {"alice", "Alice"}


class TestChangePassword:
    async def test_wrong_current_password_is_refused_and_nothing_changes(self, account_service):
        """
        Given a user "alice" whose password is "correct-horse"
        When change_password is called with current password "wrong-password"
        Then IncorrectPasswordError is raised, saying the current password is incorrect:
          the caller is already logged in, so there is no username to keep secret
        And "correct-horse" still authenticates
        """
        alice = await account_service.create_user("alice", "correct-horse", Role.USER)

        with pytest.raises(IncorrectPasswordError, match="Current password is incorrect"):
            await account_service.change_password(str(alice.id), "wrong-password", "battery-staple")

        assert (await account_service.authenticate("alice", "correct-horse")).id == alice.id

    async def test_new_password_replaces_the_old_one(self, account_service):
        """
        Given a user "alice" whose password is "correct-horse"
        When change_password("correct-horse" -> "battery-staple") runs
        Then "battery-staple" authenticates
        And "correct-horse" no longer does
        """
        alice = await account_service.create_user("alice", "correct-horse", Role.USER)

        await account_service.change_password(str(alice.id), "correct-horse", "battery-staple")

        assert (await account_service.authenticate("alice", "battery-staple")).id == alice.id
        with pytest.raises(AuthenticationFailedError):
            await account_service.authenticate("alice", "correct-horse")

    async def test_invalid_new_password_is_refused(self, account_service):
        """
        Given a user "alice" whose password is "correct-horse"
        When change_password is given a new password of 7 characters
        Then InputValidationError on field "password" is raised
        And "correct-horse" still authenticates
        """
        alice = await account_service.create_user("alice", "correct-horse", Role.USER)

        with pytest.raises(InputValidationError) as error:
            await account_service.change_password(str(alice.id), "correct-horse", "short7c")

        assert error.value.field == "password"
        assert (await account_service.authenticate("alice", "correct-horse")).id == alice.id


class TestChangeUsername:
    async def test_renames_the_user_without_changing_its_id(self, account_service):
        """
        Given a user "alice"
        When change_username(alice.id, "alicia") runs
        Then the user with alice's id is now called "alicia"
        And its password still authenticates under "alicia"
        """
        alice = await account_service.create_user("alice", "correct-horse", Role.USER)

        renamed = await account_service.change_username(str(alice.id), "alicia")

        assert renamed.username == "alicia"
        assert (await UserModel.get(alice.id)).username == "alicia"
        assert (await account_service.authenticate("alicia", "correct-horse")).id == alice.id

    async def test_taken_username_is_refused(self, account_service):
        """
        Given users "alice" and "bob"
        When change_username(alice.id, "bob") runs
        Then InputValidationError on field "username" is raised
        And alice is still called "alice"
        """
        alice = await account_service.create_user("alice", "correct-horse", Role.USER)
        await account_service.create_user("bob", "correct-horse", Role.USER)

        with pytest.raises(InputValidationError) as error:
            await account_service.change_username(str(alice.id), "bob")

        assert error.value.field == "username"
        assert (await UserModel.get(alice.id)).username == "alice"

    async def test_invalid_username_is_refused(self, account_service):
        """
        Given a user "alice"
        When change_username(alice.id, "ab") runs
        Then InputValidationError on field "username" is raised
        And alice is still called "alice"
        """
        alice = await account_service.create_user("alice", "correct-horse", Role.USER)

        with pytest.raises(InputValidationError) as error:
            await account_service.change_username(str(alice.id), "ab")

        assert error.value.field == "username"
        assert (await UserModel.get(alice.id)).username == "alice"


class TestResetPassword:
    async def test_sets_a_new_password_without_the_old_one(self, account_service):
        """
        Given a user "alice" whose password is "correct-horse"
        When reset_password("alice", "battery-staple") runs
        Then "battery-staple" authenticates and "correct-horse" does not
        And alice's id is unchanged
        """
        alice = await account_service.create_user("alice", "correct-horse", Role.USER)

        await account_service.reset_password("alice", "battery-staple")

        assert (await account_service.authenticate("alice", "battery-staple")).id == alice.id
        with pytest.raises(AuthenticationFailedError):
            await account_service.authenticate("alice", "correct-horse")

    async def test_unknown_username_is_refused(self, account_service):
        """
        Given no user named "nobody"
        When reset_password("nobody", ...) runs
        Then UserNotFoundError is raised
        """
        with pytest.raises(UserNotFoundError):
            await account_service.reset_password("nobody", "battery-staple")


class TestAdminUsernames:
    async def test_lists_only_admins(self, account_service):
        """
        Given admins "root" and "boss", and a user "alice"
        When admin_usernames() runs
        Then it returns exactly {"root", "boss"}
        """
        await account_service.create_user("root", "correct-horse", Role.ADMIN)
        await account_service.create_user("boss", "correct-horse", Role.ADMIN)
        await account_service.create_user("alice", "correct-horse", Role.USER)

        assert set(await account_service.admin_usernames()) == {"root", "boss"}


class TestFindByUsername:
    async def test_finds_a_user_by_its_trimmed_name(self, account_service):
        """
        Given a user "alice"
        When find_by_username(" alice ") runs
        Then alice is returned
        """
        alice = await account_service.create_user("alice", "correct-horse", Role.USER)

        assert (await account_service.find_by_username(" alice ")).id == alice.id

    async def test_unknown_name_is_none(self, account_service):
        """
        Given no user named "nobody"
        When find_by_username("nobody") runs
        Then None is returned
        """
        assert await account_service.find_by_username("nobody") is None
