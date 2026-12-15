import strawberry

from src.context import ContextEnum, get_context_value
from src.errors import AuthUnavailableError

from src.features.accounts.services.account_service import AccountService
from src.features.accounts.services.request_auth import RequestAuth
from src.features.accounts.services.session_store import SessionStore

from src.schema.utils.permissions import AUTH_UNAVAILABLE, coded_error, require_user
from src.schema.types.account_type import AuthUser

async def resolve_me(info: strawberry.Info) -> AuthUser | None:
    """
    The logged-in user, or null for an anonymous request: how a client learns at startup
    whether it is logged in, without an error to handle.

    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :rtype: AuthUser | None
    """
    accounts: AccountService = get_context_value(info, ContextEnum.ACCOUNT_SERVICE)
    auth: RequestAuth = get_context_value(info, ContextEnum.REQUEST_AUTH)
    try:
        current = await auth.user()
    except AuthUnavailableError as e:
        raise coded_error(e, AUTH_UNAVAILABLE)
    if current is None:
        return None
    user = await accounts.get_user(current.id)
    return AuthUser.from_service(user) if user else None


async def resolve_login(username: str, password: str, rememberMe: bool, info: strawberry.Info) -> AuthUser:
    """
    Check a username and password, start a session and point the client's cookie at it.

    :param username: The username as typed.
    :type username: str
    :param password: The password as typed.
    :type password: str
    :param rememberMe: Whether the session survives the browser closing and lives longer idle.
    :type rememberMe: bool
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :rtype: AuthUser
    """
    accounts: AccountService = get_context_value(info, ContextEnum.ACCOUNT_SERVICE)
    sessions: SessionStore = get_context_value(info, ContextEnum.SESSION_STORE)
    auth: RequestAuth = get_context_value(info, ContextEnum.REQUEST_AUTH)
    user = await accounts.authenticate(username, password)
    try:
        token = await sessions.create(str(user.id), user.role, remember=rememberMe)
    except AuthUnavailableError as e:
        raise coded_error(e, AUTH_UNAVAILABLE)
    auth.set_cookie(token, remember=rememberMe)
    return AuthUser.from_service(user)


async def resolve_logout(info: strawberry.Info) -> bool:
    """
    End this request's session and delete its cookie.

    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :rtype: bool
    """
    sessions: SessionStore = get_context_value(info, ContextEnum.SESSION_STORE)
    auth: RequestAuth = get_context_value(info, ContextEnum.REQUEST_AUTH)
    try:
        await sessions.delete(auth.token)
    except AuthUnavailableError as e:
        raise coded_error(e, AUTH_UNAVAILABLE)
    auth.clear_cookie()
    return True


async def resolve_change_password(currentPassword: str, newPassword: str, info: strawberry.Info) -> bool:
    """
    Change the logged-in user's password and end their other sessions: a password that may
    have leaked should stop working everywhere but here, at once.

    :param currentPassword: Must match the stored password.
    :type currentPassword: str
    :param newPassword: The new password.
    :type newPassword: str
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :rtype: bool
    """
    accounts: AccountService = get_context_value(info, ContextEnum.ACCOUNT_SERVICE)
    sessions: SessionStore = get_context_value(info, ContextEnum.SESSION_STORE)
    auth: RequestAuth = get_context_value(info, ContextEnum.REQUEST_AUTH)
    current = await require_user(info)
    await accounts.change_password(current.id, currentPassword, newPassword)
    try:
        await sessions.revoke_others(current.id, keep_token=auth.token)
    except AuthUnavailableError as e:
        raise coded_error(e, AUTH_UNAVAILABLE)
    return True


async def resolve_change_username(username: str, info: strawberry.Info) -> AuthUser:
    """
    Rename the logged-in user. Sessions point at the user id, so none of them ends.

    :param username: The new username.
    :type username: str
    :param info: Strawberry GraphQL info object.
    :type info: strawberry.Info
    :rtype: AuthUser
    """
    accounts: AccountService = get_context_value(info, ContextEnum.ACCOUNT_SERVICE)
    current = await require_user(info)
    return AuthUser.from_service(await accounts.change_username(current.id, username))
