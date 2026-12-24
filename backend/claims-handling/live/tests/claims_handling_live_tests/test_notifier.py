"""One event from the bus becomes one message per open page."""

import asyncio
import json
import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import pytest

from claims_handling.application import (
    AdjusterId,
    ConnectionId,
    ConnectionsUnavailableError,
)
from claims_handling_live.notifier import Notifier

if TYPE_CHECKING:
    import io

    from claims_handling.adapters import InMemoryConnections, InMemorySockets
    from claims_handling_live.route import Build

CLAIM_ID = str(uuid.uuid7())
# As EventBridge delivers it, with what it adds itself.
EVENT: dict[str, Any] = {
    "version": "0",
    "id": str(uuid.uuid4()),
    "source": "claims-handling",
    "detail-type": "ClaimStateChanged",
    "detail": {
        "claim_id": CLAIM_ID,
        "state": "awaiting_review",
        "assignee": "dana",
    },
}


def test_the_assigned_adjusters_page_is_told(
    build: Build,
    connections: InMemoryConnections,
    sockets: InMemorySockets,
    logs: io.StringIO,
) -> None:
    """Nobody else's."""
    for name in ("dana", "sam"):
        asyncio.run(
            connections.add(
                ConnectionId(name),
                adjuster=AdjusterId(name),
                expires_at=datetime(2026, 5, 4, tzinfo=UTC),
            )
        )

    Notifier(build=build)(EVENT, None)

    ((connection, change),) = sockets.sent
    assert (connection, str(change.claim_id), change.state) == (
        "dana",
        CLAIM_ID,
        "awaiting_review",
    )
    assert json.loads(logs.getvalue().splitlines()[-1])["claim_id"] == CLAIM_ID


def test_a_failure_leaves_the_function_by_its_category(
    build: Build, connections: InMemoryConnections, logs: io.StringIO
) -> None:
    """Lambda tries again, and in the end keeps the event for the operator."""
    connections.failure = ConnectionsUnavailableError(dependency="memory")

    with pytest.raises(Exception, match="ConnectionsUnavailableError") as caught:
        Notifier(build=build)(EVENT, None)

    assert caught.type.__name__ == "Unavailable"
    assert caught.value.__suppress_context__
    assert json.loads(logs.getvalue())["claim_id"] == CLAIM_ID


def test_an_event_nobody_can_read_fails_without_quoting_it(
    build: Build, logs: io.StringIO
) -> None:
    """Only a bug publishes one, and pydantic would repeat it."""
    with pytest.raises(Exception, match="ValidationError") as caught:
        Notifier(build=build)({"detail": {"claim_id": "planted"}}, None)

    assert caught.type.__name__ == "UpstreamFailed"
    assert "planted" not in logs.getvalue()
