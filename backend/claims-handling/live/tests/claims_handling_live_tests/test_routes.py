"""Opening and closing the WebSocket, as API Gateway sees it."""

import json
from contextlib import closing
from typing import TYPE_CHECKING, Any

import pytest

from claims_handling.application import ConnectionsUnavailableError
from claims_handling_live.connect import connect
from claims_handling_live.disconnect import disconnect
from claims_handling_live.route import RouteHandler
from claims_handling_live.route import build as build_as_deployed

if TYPE_CHECKING:
    import io

    from claims_handling.adapters import InMemoryConnections
    from claims_handling_live.route import Build

TOKEN = "header.payload.signature"  # noqa: S105 -- stands for one (expires 2027-12-31)
EVENT: dict[str, Any] = {
    "headers": {"Sec-WebSocket-Protocol": f"capstone.v1, {TOKEN}"},
    "requestContext": {
        "connectionId": "c-1",
        "authorizer": {"principalId": "dana-sub", "sub": "dana-sub"},
    },
}


def test_a_new_page_is_remembered_and_its_subprotocol_confirmed(
    build: Build, connections: InMemoryConnections
) -> None:
    """The browser drops the connection without it; the token isn't echoed."""
    answer = RouteHandler("connect", connect, build=build)(EVENT, None)

    assert answer == {
        "statusCode": 200,
        "headers": {"Sec-WebSocket-Protocol": "capstone.v1"},
    }
    assert list(connections.expiries) == ["c-1"]


def test_a_closed_page_is_forgotten(
    build: Build, connections: InMemoryConnections
) -> None:
    """Its event has no token, and needs none."""
    RouteHandler("connect", connect, build=build)(EVENT, None)
    event = {"requestContext": {"connectionId": "c-1"}}

    answer = RouteHandler("disconnect", disconnect, build=build)(event, None)

    assert answer == {"statusCode": 200}
    assert connections.expiries == {}


def test_a_page_that_cannot_be_remembered_is_refused(
    build: Build, connections: InMemoryConnections, logs: io.StringIO
) -> None:
    """It would wait for messages that never come; now it tries again."""
    connections.failure = ConnectionsUnavailableError(dependency="memory")

    answer = RouteHandler("connect", connect, build=build)(EVENT, None)

    assert answer == {"statusCode": 500}
    line = json.loads(logs.getvalue())
    assert (line["operation"], line["error_leaf"]) == (
        "connect",
        "ConnectionsUnavailableError",
    )
    assert TOKEN not in logs.getvalue()


@pytest.mark.usefixtures("moto")
def test_the_functions_wire_themselves_from_the_stacks_settings(
    monkeypatch: pytest.MonkeyPatch, logs: io.StringIO
) -> None:
    """The table is missing here, so the wiring got as far as asking for it."""
    monkeypatch.setenv("CLAIMS_HANDLING_TOKEN_ISSUER", "https://issuer.invalid")
    monkeypatch.setenv("CLAIMS_HANDLING_TOKEN_AUDIENCES", '["web", "machine"]')
    monkeypatch.setenv("CLAIMS_HANDLING_CONNECTIONS_TABLE", "none")
    monkeypatch.setenv("CLAIMS_HANDLING_SOCKET_ENDPOINT", "https://api.invalid/ws")

    use_cases, runner = build_as_deployed()
    with closing(runner):
        answer = RouteHandler("connect", connect, build=lambda: (use_cases, runner))(
            EVENT, None
        )

    assert answer == {"statusCode": 500}
    assert json.loads(logs.getvalue().splitlines()[-1])["error_leaf"] == (
        "ConnectionsFailedError"
    )
