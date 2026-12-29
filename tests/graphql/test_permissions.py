"""What anonymous clients, ordinary users and admins get from a protected field."""

import pytest

from src.config import RedisConfig
from src.context import ContextEnum
from src.features.accounts.services.request_auth import RequestAuth
from src.features.accounts.services.session_store import SessionStore
from src.features.accounts.models.user_model import Role
from src.platform.redis.redis_service import RedisService
from tests.graphql.helpers import (
    GET_MIGRATION_TASKS,
    GET_TOP_TAGS,
    LIST_SUBDIRECTORIES,
    MIGRATION_PROGRESS,
    assert_no_errors,
    make_relative_path_input,
)
from tests.unit.platform.redis.conftest import UNREACHABLE_REDIS_URL

pytestmark = pytest.mark.graphql

USER_ID = "b1b1b1b1b1b1b1b1b1b1b1b1"
MIGRATION_TASKS_INPUT = {"input": {"statusFilter": [], "page": 1, "pageSize": 10}}


def _codes(result) -> list[str | None]:
    return [(e.extensions or {}).get("code") for e in result.errors or []]


@pytest.fixture
def as_anonymous(graphql_context, request_auth_for):
    graphql_context[ContextEnum.REQUEST_AUTH] = request_auth_for(None)


@pytest.fixture
async def as_user(graphql_context, request_auth_for, session_store):
    token = await session_store.create(USER_ID, Role.USER, remember=False)
    graphql_context[ContextEnum.REQUEST_AUTH] = request_auth_for(token)


async def test_anonymous_request_to_a_user_field_is_unauthenticated(as_anonymous, execute_gql):
    """
    Given an anonymous request
    When `getTopTags` is queried
    Then it fails with extensions.code UNAUTHENTICATED
    """
    result = await execute_gql(GET_TOP_TAGS)

    assert _codes(result) == ["UNAUTHENTICATED"]


async def test_ordinary_user_may_call_a_user_field(as_user, execute_gql):
    """
    Given a request authenticated as user "alice"
    When `getTopTags` is queried
    Then it succeeds
    """
    result = await execute_gql(GET_TOP_TAGS)

    assert_no_errors(result)
    assert result.data["getTopTags"] == []


async def test_ordinary_user_on_an_admin_field_is_forbidden(as_user, execute_gql):
    """
    Given a request authenticated as user "alice"
    When `getMigrationTasks` is queried
    Then it fails with extensions.code FORBIDDEN
    """
    result = await execute_gql(GET_MIGRATION_TASKS, MIGRATION_TASKS_INPUT)

    assert _codes(result) == ["FORBIDDEN"]


async def test_admin_may_call_an_admin_field(execute_gql):
    """
    Given a request authenticated as an admin (the default context)
    When `getMigrationTasks` is queried
    Then it succeeds
    """
    result = await execute_gql(GET_MIGRATION_TASKS, MIGRATION_TASKS_INPUT)

    assert_no_errors(result)


async def test_anonymous_request_to_an_admin_field_is_unauthenticated(as_anonymous, execute_gql):
    """
    Given an anonymous request
    When `getMigrationTasks` is queried
    Then it fails with extensions.code UNAUTHENTICATED, not FORBIDDEN
    So the client is sent to log in rather than told it lacks a role
    """
    result = await execute_gql(GET_MIGRATION_TASKS, MIGRATION_TASKS_INPUT)

    assert _codes(result) == ["UNAUTHENTICATED"]


async def test_only_an_admin_may_list_subdirectories(
    graphql_context, request_auth_for, session_store, execute_gql,
):
    """
    Given a request from user "alice", then an anonymous one
    When `listSubdirectories` is queried
    Then it fails with FORBIDDEN and UNAUTHENTICATED respectively
    """
    variables = {"input": make_relative_path_input("Test-category/Test-resource")}
    token = await session_store.create(USER_ID, Role.USER, remember=False)

    graphql_context[ContextEnum.REQUEST_AUTH] = request_auth_for(token)
    assert _codes(await execute_gql(LIST_SUBDIRECTORIES, variables)) == ["FORBIDDEN"]

    graphql_context[ContextEnum.REQUEST_AUTH] = request_auth_for(None)
    assert _codes(await execute_gql(LIST_SUBDIRECTORIES, variables)) == ["UNAUTHENTICATED"]


async def test_unreachable_session_store_is_auth_unavailable(graphql_context, test_settings, http_response, execute_gql):
    """
    Given a request carrying a session cookie, and a Redis that does not answer
    When `getTopTags` is queried
    Then it fails with extensions.code AUTH_UNAVAILABLE
    """
    redis = RedisService(RedisConfig(url=UNREACHABLE_REDIS_URL, socket_timeout=0.2))
    try:
        store = SessionStore(redis, test_settings.auth)
        graphql_context[ContextEnum.REQUEST_AUTH] = RequestAuth(
            store, test_settings.auth, "some-token", http_response, reuse_answer=True
        )

        result = await execute_gql(GET_TOP_TAGS)
    finally:
        await redis.aclose()

    assert _codes(result) == ["AUTH_UNAVAILABLE"]


async def test_anonymous_subscription_is_refused(as_anonymous, subscribe_gql):
    """
    Given an anonymous request
    When `migrationProgress` is subscribed to
    Then the only event is an error with extensions.code UNAUTHENTICATED
    """
    events = await subscribe_gql(
        MIGRATION_PROGRESS, {"input": {"migrationId": "c0c0c0c0c0c0c0c0c0c0c0c0"}}
    )

    assert len(events) == 1
    assert _codes(events[0]) == ["UNAUTHENTICATED"]


async def test_typename_needs_no_login(as_anonymous, execute_gql):
    """
    Given an anonymous request
    When `{ __typename }` is queried
    Then it succeeds
    So the e2e backend health check keeps working
    """
    result = await execute_gql("{ __typename }")

    assert_no_errors(result)
    assert result.data == {"__typename": "Query"}
