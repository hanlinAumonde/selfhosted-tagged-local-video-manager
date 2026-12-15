"""The GraphQL WebSocket handshake refuses pages from other sites (cross-site WebSocket hijacking)."""

from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from strawberry.fastapi import GraphQLRouter
from strawberry.subscriptions import GRAPHQL_TRANSPORT_WS_PROTOCOL

from src import context
from src.context import get_context, websocket_origin_allowed
from src.features.accounts.services.session_store import SessionStore
from src.schema.strawberry_schema import schema

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(("origin", "host", "allowed"), [
    ("http://192.168.1.5:8080", "192.168.1.5", True),     # nginx forwards $host without the port
    ("http://localhost:4200", "localhost:4200", True),    # ng serve proxy keeps the port
    ("http://localhost:4200", "localhost:12000", True),   # only the host name is compared
    ("http://evil.example", "192.168.1.5", False),
    ("http://192.168.1.5.evil.example", "192.168.1.5", False),
    ("null", "192.168.1.5", False),
    (None, "192.168.1.5", True),                          # non-browser clients send no Origin
])
def test_origin_must_name_the_requested_host(origin, host, allowed):
    """
    Given a WebSocket handshake with Origin <origin> and Host <host>
    When the origin check runs
    Then it is allowed exactly when the Origin's host name equals the Host's host name
    """
    assert websocket_origin_allowed(origin, host) is allowed


@pytest.fixture
def graphql_app(test_settings) -> FastAPI:
    """The app's GraphQL route with the real context getter; only the task infrastructure,
    which needs a running lifespan, is replaced."""
    app = FastAPI()
    app.include_router(
        GraphQLRouter(schema, subscription_protocols=[GRAPHQL_TRANSPORT_WS_PROTOCOL], context_getter=get_context),
        prefix="/graphql",
    )
    for provider in (context.get_migration_dispatcher, context.get_progress_bus, context.get_progress_publisher):
        app.dependency_overrides[provider] = lambda: MagicMock()
    app.dependency_overrides[context.get_session_store] = lambda: MagicMock(spec=SessionStore)
    return app


def _handshake(app: FastAPI, origin: str):
    with TestClient(app) as client:
        with client.websocket_connect(
            "/graphql",
            subprotocols=[GRAPHQL_TRANSPORT_WS_PROTOCOL],
            headers={"origin": origin, "host": "localhost"},
        ) as ws:
            ws.send_json({"type": "connection_init"})
            return ws.receive_json()


def test_cross_site_handshake_is_rejected_by_the_app(graphql_app):
    """
    Given the app's GraphQL route
    When a WebSocket handshake arrives with Origin http://evil.example and Host localhost
    Then the connection is closed before any subscription message is accepted
    """
    with pytest.raises(WebSocketDisconnect) as closed:
        _handshake(graphql_app, "http://evil.example")

    assert closed.value.code == 1008


def test_same_site_handshake_is_accepted_by_the_app(graphql_app):
    """
    Given the app's GraphQL route
    When a WebSocket handshake arrives with Origin http://localhost:4200 and Host localhost
    Then the connection is acknowledged
    """
    assert _handshake(graphql_app, "http://localhost:4200") == {"type": "connection_ack"}
