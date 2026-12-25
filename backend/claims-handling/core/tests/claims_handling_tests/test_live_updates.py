"""Telling an Adjuster's open pages that one of their Claims has changed."""

import uuid
from datetime import timedelta
from typing import TYPE_CHECKING

import pytest

from claims_handling.adapters import (
    InMemoryClaimEvents,
    InMemoryClaims,
    InMemoryConnections,
    InMemoryMetrics,
    InMemorySockets,
    Uuid7Ids,
)
from claims_handling.application import (
    AdjusterId,
    AnnounceState,
    ClaimEventsFailedError,
    ClaimId,
    ClaimState,
    ClaimStateChanged,
    ClaimsUnavailableError,
    Connect,
    ConnectionId,
    Disconnect,
    NewConnection,
    NotifyAdjuster,
    OpenClaim,
    SocketsFailedError,
    SocketsUnavailableError,
)

from .builders import FixedClock, open_by_upload

if TYPE_CHECKING:
    from claims_handling.domain import Claim

DANA, SAM = AdjusterId("dana"), AdjusterId("sam")
CHANGE = ClaimStateChanged(
    claim_id=ClaimId(uuid.uuid7()), state=ClaimState.AWAITING_REVIEW, assignee=DANA
)


@pytest.fixture
def claims() -> InMemoryClaims:
    """No Claims yet."""
    return InMemoryClaims()


@pytest.fixture
async def claim(claims: InMemoryClaims) -> Claim:
    """A Claim that waits for its document."""
    opening = OpenClaim(claims=claims, clock=FixedClock(), ids=Uuid7Ids())
    return await opening(open_by_upload())


@pytest.fixture
async def connections() -> InMemoryConnections:
    """Dana has two pages open, Sam one."""
    connections = InMemoryConnections()
    connect = Connect(connections=connections, clock=FixedClock())
    for name, adjuster in (("d1", DANA), ("d2", DANA), ("s1", SAM)):
        await connect(NewConnection(id=ConnectionId(name), adjuster=adjuster))
    return connections


async def test_a_state_is_announced_with_whom_it_concerns(
    claims: InMemoryClaims, claim: Claim
) -> None:
    """The notifier can't read Claims, so the event has to name the Adjuster."""
    events = InMemoryClaimEvents()

    await AnnounceState(claims=claims, events=events)(claim.id)

    assert events.published == [
        ClaimStateChanged(
            claim_id=claim.id, state=ClaimState.OPENED, assignee=claim.assignee
        )
    ]


@pytest.mark.parametrize("broken", ["claims", "events"])
async def test_an_announcement_that_fails_is_logged_and_nothing_more(
    claims: InMemoryClaims,
    claim: Claim,
    broken: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The state is stored already, and the page asks again by itself."""
    if broken == "claims":
        claims.unavailable = ClaimsUnavailableError(dependency="memory")
    events = InMemoryClaimEvents(failure=ClaimEventsFailedError(dependency="memory"))

    await AnnounceState(claims=claims, events=events)(claim.id)

    (record,) = caplog.records
    assert vars(record)["claim_id"] == str(claim.id)
    assert vars(record)["error_leaf"] in {
        "ClaimsUnavailableError",
        "ClaimEventsFailedError",
    }


async def test_a_connection_is_forgotten_after_two_hours() -> None:
    """API Gateway closes every one by then, and may not say so."""
    connections = InMemoryConnections()

    await Connect(connections=connections, clock=FixedClock())(
        NewConnection(id=ConnectionId("d1"), adjuster=DANA)
    )

    (expiry,) = connections.expiries.values()
    assert expiry - FixedClock().now() == timedelta(hours=2)


async def test_only_the_assigned_adjusters_pages_hear_of_a_change(
    connections: InMemoryConnections,
) -> None:
    """Anyone else would learn that a Claim exists."""
    sockets = InMemorySockets()
    await Disconnect(connections=connections)(ConnectionId("d2"))

    await NotifyAdjuster(
        connections=connections, sockets=sockets, metrics=InMemoryMetrics()
    )(CHANGE)

    assert sockets.sent == [(ConnectionId("d1"), CHANGE)]


async def test_a_page_that_went_away_is_forgotten_and_is_no_failure(
    connections: InMemoryConnections,
) -> None:
    """A laptop that is shut never says goodbye."""
    sockets, metrics = InMemorySockets(gone={ConnectionId("d1")}), InMemoryMetrics()

    await NotifyAdjuster(connections=connections, sockets=sockets, metrics=metrics)(
        CHANGE
    )

    assert sockets.sent == [(ConnectionId("d2"), CHANGE)]
    assert await connections.of(DANA) == (ConnectionId("d2"),)
    assert metrics.failed_sends == 0


async def test_one_failed_send_keeps_no_other_page_from_its_message(
    connections: InMemoryConnections,
) -> None:
    """It fails the call in the end, so that the event is tried again."""
    sockets = InMemorySockets(
        failures={ConnectionId("d1"): SocketsFailedError(dependency="memory")}
    )
    metrics = InMemoryMetrics()
    notify = NotifyAdjuster(connections=connections, sockets=sockets, metrics=metrics)

    with pytest.raises(SocketsFailedError):
        await notify(CHANGE)

    assert sockets.sent == [(ConnectionId("d2"), CHANGE)]
    assert metrics.failed_sends == 1


async def test_every_failed_send_is_counted(connections: InMemoryConnections) -> None:
    """The dashboard shows how many pages missed a message."""
    down = SocketsUnavailableError(dependency="memory")
    sockets = InMemorySockets(
        failures={ConnectionId("d1"): down, ConnectionId("d2"): down}
    )
    metrics = InMemoryMetrics()

    with pytest.raises(SocketsUnavailableError):
        await NotifyAdjuster(connections=connections, sockets=sockets, metrics=metrics)(
            CHANGE
        )

    assert metrics.failed_sends == 2  # noqa: PLR2004 -- one per page (expires 2027-12-31)
