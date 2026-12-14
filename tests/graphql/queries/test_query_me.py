"""``me``: the one query an anonymous client may send, to learn whether it is logged in."""

import pytest

from src.context import ContextEnum
from src.features.accounts.models.user_model import Role
from tests.graphql.helpers import ME, assert_no_errors

pytestmark = pytest.mark.query


async def test_anonymous_me_is_null_without_errors(graphql_context, request_auth_for, execute_gql):
    """
    Given an anonymous request
    When `me` is queried
    Then it is null
    And there are no errors
    """
    graphql_context[ContextEnum.REQUEST_AUTH] = request_auth_for(None)

    result = await execute_gql(ME)

    assert_no_errors(result)
    assert result.data == {"me": None}


async def test_logged_in_me_is_the_current_user(
    graphql_context, request_auth_for, account_service, session_store, execute_gql
):
    """
    Given a request authenticated as admin "root"
    When `me { id username role }` is queried
    Then it returns root's id, "root" and ADMIN
    """
    root = await account_service.create_user("root", "correct-horse", Role.ADMIN)
    token = await session_store.create(str(root.id), Role.ADMIN, remember=False)
    graphql_context[ContextEnum.REQUEST_AUTH] = request_auth_for(token)

    result = await execute_gql(ME)

    assert_no_errors(result)
    assert result.data == {"me": {"id": str(root.id), "username": "root", "role": "ADMIN"}}
