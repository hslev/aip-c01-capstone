"""The bus, the list of connections and the sockets, on AWS's own APIs."""

import json
import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import boto3
import pytest
from botocore.exceptions import ClientError, EndpointConnectionError

from claims_handling.adapters import InMemoryConnections
from claims_handling.adapters.claim_events import (
    EventBridgeClaimEvents,
    state_change_in,
)
from claims_handling.adapters.connections import DynamoDbConnections
from claims_handling.adapters.sockets import ApiGatewaySockets
from claims_handling.application import (
    AdjusterId,
    ClaimEventsFailedError,
    ClaimId,
    ClaimState,
    ClaimStateChanged,
    ConnectionId,
    ConnectionsFailedError,
    Unavailable,
    UpstreamFailed,
)

if TYPE_CHECKING:
    from claims_handling.application import Connections

EXPIRY = datetime(2026, 5, 4, 14, 0, tzinfo=UTC)
CHANGE = ClaimStateChanged(
    claim_id=ClaimId(uuid.uuid7()),
    state=ClaimState.EXTRACTING,
    assignee=AdjusterId("dana"),
)


def _refusal(code: str, status: int = 400) -> ClientError:
    return ClientError(
        {
            "Error": {"Code": code, "Message": "planted"},
            "ResponseMetadata": {"HTTPStatusCode": status},
        },  # ty: ignore[invalid-argument-type] -- a real response has more metadata nobody reads (expires 2027-12-31)
        "AnyOperation",
    )


class _Aws:
    """The one call each adapter makes, where moto can't refuse or show it."""

    def __init__(self, *, error: Exception | None = None, failed: int = 0) -> None:
        self._error = error
        self._failed = failed
        self.asked: list[dict[str, object]] = []

    def _answer(self, **request: object) -> dict[str, object]:
        if self._error is not None:
            raise self._error
        self.asked.append(request)
        return {"FailedEntryCount": self._failed}

    put_events = post_to_connection = _answer


def _events(client: _Aws, header: str | None = None) -> EventBridgeClaimEvents:
    return EventBridgeClaimEvents(
        client=client,  # ty: ignore[invalid-argument-type] -- only the call it makes (expires 2027-12-31)
        trace_header=lambda: header,
    )


def _sockets(client: _Aws) -> ApiGatewaySockets:
    return ApiGatewaySockets(client=client)  # ty: ignore[invalid-argument-type] -- only the call it makes (expires 2027-12-31)


async def test_a_published_change_reads_the_same_on_the_other_side() -> None:
    """The rule matches source and type; nothing but ids and the state is in it."""
    aws = _Aws()

    await _events(aws, "Root=1-a-b").publish(CHANGE)

    ((entry,),) = [request["Entries"] for request in aws.asked]  # ty: ignore[not-iterable] -- one request with one entry (expires 2027-12-31)
    assert (entry["Source"], entry["DetailType"]) == (
        "claims-handling",
        "ClaimStateChanged",
    )
    assert entry["TraceHeader"] == "Root=1-a-b"
    detail = json.loads(entry["Detail"])
    assert detail.keys() == {"schema_version", "claim_id", "state", "assignee"}
    assert detail["schema_version"] == 1
    assert state_change_in({"detail": detail}) == CHANGE


def test_an_event_from_before_the_versions_is_one_of_the_first() -> None:
    """One may be in flight, or in the queue of undelivered ones, during a deploy."""
    detail = {"claim_id": str(CHANGE.claim_id), "state": "extracting"}

    assert state_change_in({"detail": {**detail, "assignee": "dana"}}) == CHANGE


def test_an_event_of_a_later_version_is_not_guessed_at() -> None:
    """Its fields may mean something else."""
    detail = {"claim_id": str(CHANGE.claim_id), "state": "extracting"}

    with pytest.raises(ValueError, match="schema_version"):
        state_change_in({"detail": {**detail, "assignee": "dana", "schema_version": 2}})


async def test_without_a_trace_the_event_has_no_header() -> None:
    """EventBridge refuses an empty one."""
    aws = _Aws()

    await _events(aws).publish(CHANGE)

    assert "TraceHeader" not in json.dumps(aws.asked)


async def test_an_entry_the_bus_did_not_take_is_a_failure() -> None:
    """The call itself answers 200 then."""
    with pytest.raises(ClaimEventsFailedError):
        await _events(_Aws(failed=1)).publish(CHANGE)


async def test_the_page_gets_the_published_message() -> None:
    """The web app checks it against the same schema."""
    aws = _Aws()

    assert await _sockets(aws).send(ConnectionId("d1"), CHANGE)

    (request,) = aws.asked
    assert request["ConnectionId"] == "d1"
    assert json.loads(request["Data"]) == {  # ty: ignore[invalid-argument-type] -- the bytes it sent (expires 2027-12-31)
        "type": "claim.changed",
        "claim_id": str(CHANGE.claim_id),
        "state": "extracting",
    }


async def test_a_closed_page_is_gone_not_broken() -> None:
    """API Gateway answers 410 for it."""
    sockets = _sockets(_Aws(error=_refusal("GoneException", 410)))

    assert not await sockets.send(ConnectionId("d1"), CHANGE)


@pytest.mark.parametrize(
    ("error", "category"),
    [
        (_refusal("LimitExceededException", 429), Unavailable),
        (_refusal("InternalFailure", 500), Unavailable),
        (EndpointConnectionError(endpoint_url="aws"), Unavailable),
        (_refusal("AccessDeniedException", 403), UpstreamFailed),
    ],
)
async def test_a_failure_says_whether_to_ask_again(
    error: Exception, category: type[Exception]
) -> None:
    """The same for the bus and the sockets, and AWS's own words stay out."""
    aws = _Aws(error=error)

    with pytest.raises(category) as bus:
        await _events(aws).publish(CHANGE)
    with pytest.raises(category) as socket:
        await _sockets(aws).send(ConnectionId("d1"), CHANGE)

    assert "planted" not in f"{bus.value} {socket.value}"


@pytest.fixture(params=["memory", "dynamodb"])
def connections(request: pytest.FixtureRequest) -> Connections:
    """The port, in memory and on a table like the stack's."""
    if request.param == "memory":
        return InMemoryConnections()
    request.getfixturevalue("moto")
    client = boto3.session.Session().client("dynamodb")
    client.create_table(
        TableName="connections",
        BillingMode="PAY_PER_REQUEST",
        AttributeDefinitions=[
            {"AttributeName": "connection_id", "AttributeType": "S"},
            {"AttributeName": "adjuster", "AttributeType": "S"},
        ],
        KeySchema=[{"AttributeName": "connection_id", "KeyType": "HASH"}],
        GlobalSecondaryIndexes=[
            {
                "IndexName": "adjuster",
                "KeySchema": [{"AttributeName": "adjuster", "KeyType": "HASH"}],
                "Projection": {"ProjectionType": "KEYS_ONLY"},
            }
        ],
    )
    return DynamoDbConnections(client=client, table="connections")


@pytest.mark.timeout(30)  # starts moto for one of the two
async def test_connections_are_found_by_their_adjuster_until_removed(
    connections: Connections,
) -> None:
    """Both steps are safe to repeat, since API Gateway may ask twice."""
    dana, sam = AdjusterId("dana"), AdjusterId("sam")
    for name, adjuster in (("d1", dana), ("d2", dana), ("d2", dana), ("s1", sam)):
        await connections.add(ConnectionId(name), adjuster=adjuster, expires_at=EXPIRY)

    assert sorted(await connections.of(dana)) == ["d1", "d2"]

    await connections.remove(ConnectionId("d1"))
    await connections.remove(ConnectionId("d1"))

    assert await connections.of(dana) == ("d2",)
    assert await connections.of(AdjusterId("nobody")) == ()


@pytest.mark.usefixtures("moto")
async def test_an_item_carries_the_second_it_expires() -> None:
    """DynamoDB deletes by a number of seconds, and ignores anything else."""
    client = boto3.session.Session().client("dynamodb")
    client.create_table(
        TableName="connections",
        BillingMode="PAY_PER_REQUEST",
        AttributeDefinitions=[{"AttributeName": "connection_id", "AttributeType": "S"}],
        KeySchema=[{"AttributeName": "connection_id", "KeyType": "HASH"}],
    )

    await DynamoDbConnections(client=client, table="connections").add(
        ConnectionId("d1"), adjuster=AdjusterId("dana"), expires_at=EXPIRY
    )

    (item,) = client.scan(TableName="connections")["Items"]
    assert item["expires_at"] == {"N": "1777903200"}


@pytest.mark.usefixtures("moto")
async def test_a_missing_table_is_not_worth_another_try() -> None:
    """Only a deploy repairs it."""
    client = boto3.session.Session().client("dynamodb")

    with pytest.raises(ConnectionsFailedError):
        await DynamoDbConnections(client=client, table="none").of(AdjusterId("dana"))
