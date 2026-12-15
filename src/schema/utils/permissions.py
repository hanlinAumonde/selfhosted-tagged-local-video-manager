from typing import Any

import strawberry
from graphql import GraphQLError
from strawberry.permission import BasePermission

from src.constants.accounts import AUTH_UNAVAILABLE, FORBIDDEN, UNAUTHENTICATED
from src.context import ContextEnum, get_context_value
from src.errors import AuthUnavailableError, NotAuthenticatedError, PermissionDeniedError
from src.features.accounts.services.request_auth import CurrentUser, RequestAuth
from src.features.accounts.models.user_model import Role


def coded_error(error: Exception, code: str) -> GraphQLError:
    """
    A GraphQL error carrying ``extensions.code``.

    :param error: The error whose message the client sees.
    :type error: Exception
    :param code: One of the codes in constants.accounts.
    :type code: str
    :rtype: GraphQLError
    """
    return GraphQLError(str(error), extensions={"code": code}, original_error=error)


async def require_user(info: strawberry.Info, admin: bool = False) -> CurrentUser:
    """
    The user a request is from, refusing anyone who is not allowed.

    An anonymous request to an admin field is UNAUTHENTICATED rather than FORBIDDEN: the
    client should send it to log in, not tell it that it lacks a role.

    :param info: The resolver's info, whose context holds the request's RequestAuth.
    :type info: strawberry.Info
    :param admin: Whether only an admin is allowed.
    :type admin: bool
    :raises GraphQLError: Coded UNAUTHENTICATED, FORBIDDEN or AUTH_UNAVAILABLE.
    :rtype: CurrentUser
    """
    auth: RequestAuth = get_context_value(info, ContextEnum.REQUEST_AUTH)
    try:
        user = await auth.user()
    except AuthUnavailableError as e:
        raise coded_error(e, AUTH_UNAVAILABLE)
    if user is None:
        raise coded_error(NotAuthenticatedError(), UNAUTHENTICATED)
    if admin and user.role != Role.ADMIN:
        raise coded_error(PermissionDeniedError(), FORBIDDEN)
    return user


class IsAuthenticated(BasePermission):
    """Any logged-in user, whatever the role."""

    async def has_permission(self, source: Any, info: strawberry.Info, **kwargs: Any) -> bool:
        await require_user(info)
        return True


class IsAdmin(BasePermission):
    """Only an admin."""

    async def has_permission(self, source: Any, info: strawberry.Info, **kwargs: Any) -> bool:
        await require_user(info, admin=True)
        return True
