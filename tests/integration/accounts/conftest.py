"""
Account journeys run over real HTTP: httpx2 + ASGITransport against the app's GraphQL
route, so the session cookie really travels — Set-Cookie on login, the cookie on every
later request, each "device" an AsyncClient with its own cookie jar.

The route's context is the integration context with one key replaced: who the request
is from is read by the real ``get_request_auth`` from the request's own cookie.
"""

from collections.abc import AsyncGenerator, Callable
from contextlib import AsyncExitStack
from typing import Any

import httpx2
import pytest
import pytest_asyncio
from fastapi import Depends, FastAPI
from strawberry.fastapi import GraphQLRouter

from src.config import Settings
from src.context import ContextEnum, get_request_auth, get_session_store, get_settings
from src.features.accounts.services.request_auth import RequestAuth
from src.features.accounts.services.session_store import SessionStore
from src.schema.strawberry_schema import schema


@pytest.fixture(autouse=True)
def _database(init_db):
    """Every account journey reads and writes users."""


@pytest.fixture
def graphql_http_app(
    integration_context: dict, integration_settings: Settings, real_session_store: SessionStore
) -> FastAPI:
    async def context_of_this_request(auth: RequestAuth = Depends(get_request_auth)) -> dict:
        return {**integration_context, ContextEnum.REQUEST_AUTH: auth}

    app = FastAPI()
    app.include_router(GraphQLRouter(schema, context_getter=context_of_this_request), prefix="/graphql")
    app.dependency_overrides[get_settings] = lambda: integration_settings
    app.dependency_overrides[get_session_store] = lambda: real_session_store
    return app


class Device:
    """One browser: its own cookie jar, talking to the app over HTTP."""

    def __init__(self, client: httpx2.AsyncClient):
        self.client = client

    async def gql(self, query: str, variables: dict | None = None) -> dict[str, Any]:
        response = await self.client.post("/graphql", json={"query": query, "variables": variables or {}})
        assert response.status_code == 200, response.text
        return response.json()

    def cookie(self, name: str) -> str | None:
        return self.client.cookies.get(name)


@pytest_asyncio.fixture
async def new_device(graphql_http_app: FastAPI) -> AsyncGenerator[Callable[[], Device], None]:
    async with AsyncExitStack() as stack:
        def _new() -> Device:
            client = httpx2.AsyncClient(transport=httpx2.ASGITransport(app=graphql_http_app), base_url="http://test")
            stack.push_async_callback(client.aclose)
            return Device(client)
        yield _new
