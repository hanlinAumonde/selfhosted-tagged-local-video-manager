"""
Operator commands for accounts: ``python -m src.scripts.accounts <command>``.

    ensure-admin [--username U]                   create an admin unless one exists
    create-user --username U --role user|admin    create a user unless the name is taken
    reset-password --username U                   set a new password, end every session

A password comes from the environment variable ``--password-env`` names, else from two
prompts on a terminal; never from an argument, which would end up in ``ps`` and shell
history. Nothing in the application imports this module.
"""

import argparse
import asyncio
import getpass as getpass_module
import os
import sys
from typing import Callable

from src.config import init_settings
from src.constants.accounts import ADMIN_PASSWORD_ENV, ADMIN_USERNAME_ENV, DEFAULT_ADMIN_USERNAME
from src.db.setup_mongo import setup_mongo
from src.errors import AuthUnavailableError, InputValidationError, UserNotFoundError

from src.features.accounts.services.account_service import AccountService
from src.features.accounts.services.session_store import SessionStore
from src.features.accounts.models.user_model import Role

from src.platform.redis.redis_service import RedisService


class _ScriptError(Exception):
    """Ends the command with a message on stderr and a non-zero exit."""


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m src.scripts.accounts")
    commands = parser.add_subparsers(dest="command", required=True)

    ensure = commands.add_parser("ensure-admin", help="create an admin unless one already exists")
    ensure.add_argument("--username", help=f"default: ${ADMIN_USERNAME_ENV}, else {DEFAULT_ADMIN_USERNAME}")
    ensure.add_argument("--password-env", default=ADMIN_PASSWORD_ENV)

    create = commands.add_parser("create-user", help="create a user unless the username is taken")
    create.add_argument("--username", required=True)
    create.add_argument("--role", required=True, choices=[r.value for r in Role])
    create.add_argument("--password-env")

    reset = commands.add_parser("reset-password", help="set a new password and end every session")
    reset.add_argument("--username", required=True)
    reset.add_argument("--password-env")
    return parser


async def run(
    argv: list[str],
    getpass: Callable[[str], str] = getpass_module.getpass,
    is_terminal: Callable[[], bool] = sys.stdin.isatty,
) -> int:
    """
    Run one command.

    :param argv: The command line after the module name.
    :type argv: list[str]
    :param getpass: Asks for a password without echoing it.
    :type getpass: Callable[[str], str]
    :param is_terminal: Whether there is an operator to ask.
    :type is_terminal: Callable[[], bool]
    :return: The process exit code.
    :rtype: int
    """
    args = _parser().parse_args(argv)
    settings = init_settings()
    await setup_mongo(settings.mongo)
    accounts = AccountService(validation=settings.validation)

    def password() -> str:
        return _read_password(args.password_env, getpass, is_terminal)

    try:
        if args.command == "ensure-admin":
            await _ensure_admin(accounts, args.username, password)
        elif args.command == "create-user":
            await _create_user(accounts, args.username, Role(args.role), password)
        else:
            redis = RedisService(settings.redis)
            try:
                await _reset_password(accounts, SessionStore(redis, settings.auth), args.username, password)
            finally:
                await redis.aclose()
    except (_ScriptError, InputValidationError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


async def _ensure_admin(accounts: AccountService, username: str | None, password: Callable[[], str]) -> None:
    # Asking which admins exist first means a deployment that already has one never
    # needs the password again, so ADMIN_PASSWORD can be dropped after the first start.
    admins = await accounts.admin_usernames()
    if admins:
        print(f"An admin already exists: {', '.join(sorted(admins))}")
        return
    username = username or os.environ.get(ADMIN_USERNAME_ENV) or DEFAULT_ADMIN_USERNAME
    await accounts.create_user(username, password(), Role.ADMIN)
    print(f"Created admin '{username}'")


async def _create_user(accounts: AccountService, username: str, role: Role, password: Callable[[], str]) -> None:
    if await accounts.find_by_username(username):
        print(f"User '{username}' already exists; left unchanged")
        return
    await accounts.create_user(username, password(), role)
    print(f"Created {role.value} '{username}'")


async def _reset_password(
    accounts: AccountService, sessions: SessionStore, username: str, password: Callable[[], str]
) -> None:
    try:
        user = await accounts.reset_password(username, password())
    except UserNotFoundError:
        admins = ", ".join(sorted(await accounts.admin_usernames())) or "none"
        raise _ScriptError(f"no user '{username}'. Admins: {admins}")
    try:
        await sessions.revoke_all(str(user.id))
    except AuthUnavailableError:
        # Reporting success would tell the operator the old sessions are gone when they are not.
        raise _ScriptError(
            f"the password of '{username}' was changed, but Redis did not answer, "
            "so its existing sessions may still be live. Run the command again once Redis is up."
        )
    print(f"Password of '{username}' reset; all of its sessions ended")


def _read_password(env_name: str | None, getpass: Callable[[str], str], is_terminal: Callable[[], bool]) -> str:
    if env_name and os.environ.get(env_name):
        return os.environ[env_name]
    if not is_terminal():
        source = f"${env_name}" if env_name else "a terminal"
        raise _ScriptError(f"no password given: set {source} or run on a terminal")
    first = getpass("Password: ")
    if getpass("Repeat password: ") != first:
        raise _ScriptError("the two passwords do not match")
    return first


if __name__ == "__main__":
    sys.exit(asyncio.run(run(sys.argv[1:])))
