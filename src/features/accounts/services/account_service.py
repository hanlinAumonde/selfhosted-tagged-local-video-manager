import asyncio
import time

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from beanie import PydanticObjectId
from bson.errors import InvalidId
from pymongo.errors import DuplicateKeyError

from src.config import ValidationConfig
from src.errors import (
    AuthenticationFailedError, 
    IncorrectPasswordError, 
    InputValidationError, 
    UserNotFoundError
)

from src.features.accounts.models.user_model import Role, UserModel


class AccountService:
    """
    Who a user is: checking a password, and the account operations that touch only the
    users collection. Sessions are SessionStore's; callers that must revoke them after a
    password change do so themselves.

    argon2 takes tens of milliseconds and a lot of memory per call, so every hash and
    verification runs on the default executor, off the event loop.
    """

    def __init__(self, validation: ValidationConfig, hasher: PasswordHasher | None = None):
        """
        :param validation: The ``validation`` section of the settings: username and password lengths.
        :type validation: ValidationConfig
        :param hasher: The argon2 hasher; its parameters are what "outdated hash" is measured against.
        :type hasher: PasswordHasher | None
        """
        self._validation = validation
        self._hasher = hasher or PasswordHasher()
        # Verified against when the username is unknown, so that case costs what a wrong
        # password costs and response time does not reveal which usernames exist.
        self._dummy_hash = self._hasher.hash("dummy-password-never-matches")

    async def authenticate(self, username: str, password: str) -> UserModel:
        """
        Return the user whose username and password these are, rehashing an outdated hash.

        :param username: The username as typed; surrounding whitespace is ignored.
        :type username: str
        :param password: The password as typed.
        :type password: str
        :raises AuthenticationFailedError: The username is unknown or the password wrong.
        :rtype: UserModel
        """
        user = await self.find_by_username(username)
        if user is None:
            await self._verify(self._dummy_hash, password)
            raise AuthenticationFailedError()
        if not await self._verify(user.password_hash, password):
            raise AuthenticationFailedError()
        if self._hasher.check_needs_rehash(user.password_hash):
            await user.set({UserModel.password_hash: await self._hash(password)})
        return user

    async def get_user(self, user_id: str) -> UserModel | None:
        """
        :param user_id: A user's id, as a session stores it.
        :type user_id: str
        :return: The user, or None if it no longer exists or the id is malformed.
        :rtype: UserModel | None
        """
        try:
            return await UserModel.get(PydanticObjectId(user_id))
        except InvalidId:
            return None

    async def find_by_username(self, username: str) -> UserModel | None:
        """
        :param username: A username; surrounding whitespace is ignored.
        :type username: str
        :return: The user with this username, or None.
        :rtype: UserModel | None
        """
        return await UserModel.find_one(UserModel.username == username.strip())

    async def create_user(self, username: str, password: str, role: Role) -> UserModel:
        """
        Create a user.

        :param username: Trimmed, then checked against the username rules.
        :type username: str
        :param password: Checked against the password rules, then stored as an argon2id hash.
        :type password: str
        :param role: The new user's role.
        :type role: Role
        :raises InputValidationError: A rule is broken, or the username is taken.
        :rtype: UserModel
        """
        username = self._validated_username(username)
        self._validate_password(password)
        user = UserModel(
            username=username,
            password_hash=await self._hash(password),
            role=role,
            created_at=time.time(),
        )
        try:
            await user.insert()
        except DuplicateKeyError:
            raise InputValidationError("username", "Username is already taken")
        return user

    async def change_password(self, user_id: str, current_password: str, new_password: str) -> None:
        """
        Replace a user's password, given the current one.

        :param user_id: The user whose password changes.
        :type user_id: str
        :param current_password: Must match the stored password.
        :type current_password: str
        :param new_password: Checked against the password rules.
        :type new_password: str
        :raises IncorrectPasswordError: The current password is wrong, or the user is gone.
        :raises InputValidationError: The new password breaks a rule.
        """
        user = await self.get_user(user_id)
        if user is None or not await self._verify(user.password_hash, current_password):
            raise IncorrectPasswordError()
        self._validate_password(new_password)
        await user.set({UserModel.password_hash: await self._hash(new_password)})

    async def change_username(self, user_id: str, new_username: str) -> UserModel:
        """
        Rename a user. Sessions point at the id, so none of them is affected.

        :param user_id: The user to rename.
        :type user_id: str
        :param new_username: Trimmed, then checked against the username rules.
        :type new_username: str
        :raises InputValidationError: A rule is broken, or the username is taken.
        :raises UserNotFoundError: No user has this id.
        :rtype: UserModel
        """
        new_username = self._validated_username(new_username)
        user = await self.get_user(user_id)
        if user is None:
            raise UserNotFoundError(user_id)
        try:
            await user.set({UserModel.username: new_username})
        except DuplicateKeyError:
            raise InputValidationError("username", "Username is already taken")
        return user

    async def reset_password(self, username: str, new_password: str) -> UserModel:
        """
        Set a user's password without the current one, for an operator.

        :param username: The user whose password is reset.
        :type username: str
        :param new_password: Checked against the password rules.
        :type new_password: str
        :raises UserNotFoundError: No user has this username.
        :raises InputValidationError: The new password breaks a rule.
        :rtype: UserModel
        """
        self._validate_password(new_password)
        user = await self.find_by_username(username)
        if user is None:
            raise UserNotFoundError(username)
        await user.set({UserModel.password_hash: await self._hash(new_password)})
        return user

    async def admin_usernames(self) -> list[str]:
        """
        :return: The usernames of every admin, in no particular order.
        :rtype: list[str]
        """
        admins = await UserModel.find(UserModel.role == Role.ADMIN).to_list()
        return [admin.username for admin in admins]

    def _validated_username(self, username: str) -> str:
        username = username.strip()
        v = self._validation
        if not v.username_min_length <= len(username) <= v.username_max_length:
            raise InputValidationError(
                "username",
                f"Username must be {v.username_min_length}-{v.username_max_length} characters",
            )
        if any(c.isspace() or not c.isprintable() for c in username):
            raise InputValidationError("username", "Username must not contain whitespace or control characters")
        return username

    def _validate_password(self, password: str) -> None:
        v = self._validation
        if not v.password_min_length <= len(password) <= v.password_max_length:
            raise InputValidationError(
                "password",
                f"Password must be {v.password_min_length}-{v.password_max_length} characters",
            )

    async def _hash(self, password: str) -> str:
        return await asyncio.to_thread(self._hasher.hash, password)

    async def _verify(self, password_hash: str, password: str) -> bool:
        def verify() -> bool:
            try:
                return self._hasher.verify(password_hash, password)
            except (VerificationError, InvalidHashError):
                return False
        return await asyncio.to_thread(verify)
