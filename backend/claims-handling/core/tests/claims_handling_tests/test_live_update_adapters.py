"""The bus, the list of connections and the sockets, in memory and on AWS's APIs."""

import json
import uuid
from abc import ABC, abstractmethod
from datetime import UTC, datetime
from typing import TYPE_CHECKING, override

import boto3
import pytest
from botocore.config import Config
from botocore.exceptions import EndpointConnectionError

from claims_handling.adapters import (
    InMemoryClaimEvents,
    InMemoryConnections,
    InMemorySockets,
)
from claims_handling.adapters.claim_events import (
    EventBridgeClaimEvents,
    state_change_in,
)
from claims_handling.adapters.connections import DynamoDbConnections
from claims_handling.adapters.sockets import ApiGatewaySockets
from claims_handling.application import (
    AdjusterId,
    ClaimEventsFailedError,
    ClaimEventsUnavailableError,
    ClaimId,
    ClaimState,
    ClaimStateChanged,
    ConnectionId,
    ConnectionsFailedError,
    ConnectionsUnavailableError,
    SocketsFailedError,
    SocketsUnavailableError,
    Unavailable,
    UpstreamFailed,
)

from .refusals import raised, refusal, refusal_for

if TYPE_CHECKING:
    from types_boto3_dynamodb import DynamoDBClient

    from claims_handling.application import ClaimEvents, Connections, Sockets

    from .refusals import Failure

EXPIRY = datetime(2026, 5, 4, 14, 0, tzinfo=UTC)
CHANGE = ClaimStateChanged(
    claim_id=ClaimId(uuid.uuid7()),
    state=ClaimState.EXTRACTING,
    assignee=AdjusterId("dana"),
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


class ClaimEventsContract(ABC):
    """What publishing a change promises."""

    @abstractmethod
    def events(self, failure: Failure | None = None) -> ClaimEvents:
        """The port; with ``failure``, one that raises it whatever it is asked."""

    async def test_the_same_change_may_be_published_again(self) -> None:
        """A step that is retried does."""
        events = self.events()

        await events.publish(CHANGE)
        await events.publish(CHANGE)

    @pytest.mark.parametrize(
        "failure", [ClaimEventsUnavailableError, ClaimEventsFailedError]
    )
    async def test_an_event_nobody_took_fails_with_the_ports_own_errors(
        self, failure: Failure
    ) -> None:
        """The step that announces a state goes on after these two only."""
        with pytest.raises(failure):
            await self.events(failure).publish(CHANGE)


class TestInMemoryClaimEvents(ClaimEventsContract):
    """The fake of the pipeline's tests."""

    @override
    def events(self, failure: Failure | None = None) -> ClaimEvents:
        """It raises what it is given."""
        return InMemoryClaimEvents(failure=raised(failure))


class TestEventBridgeClaimEvents(ClaimEventsContract):
    """The adapter, on a client that refuses as EventBridge does."""

    @override
    def events(self, failure: Failure | None = None) -> ClaimEvents:
        """Throttled, or not allowed."""
        return _events(_Aws(error=refusal_for(failure)))


class SocketsContract(ABC):
    """What sending to an open page promises."""

    @abstractmethod
    def sockets(
        self, failure: Failure | None = None, *, is_gone: bool = False
    ) -> Sockets:
        """The port, whose pages were closed or can't be reached if told so."""

    async def test_the_answer_tells_whether_anybody_is_there(self) -> None:
        """The notifier forgets a connection for this answer and for no error."""
        assert await self.sockets().send(ConnectionId("d1"), CHANGE)
        assert not await self.sockets(is_gone=True).send(ConnectionId("d1"), CHANGE)

    @pytest.mark.parametrize("failure", [SocketsUnavailableError, SocketsFailedError])
    async def test_a_lost_message_fails_with_the_ports_own_errors(
        self, failure: Failure
    ) -> None:
        """The other pages get theirs after these two only."""
        with pytest.raises(failure):
            await self.sockets(failure).send(ConnectionId("d1"), CHANGE)


class TestInMemorySockets(SocketsContract):
    """The fake of the notifier's tests."""

    @override
    def sockets(
        self, failure: Failure | None = None, *, is_gone: bool = False
    ) -> Sockets:
        """It knows one connection."""
        page, error = ConnectionId("d1"), raised(failure)
        return InMemorySockets(
            gone={page} if is_gone else (),
            failures=None if error is None else {page: error},
        )


class TestApiGatewaySockets(SocketsContract):
    """The adapter, on a client that refuses as API Gateway does."""

    @override
    def sockets(
        self, failure: Failure | None = None, *, is_gone: bool = False
    ) -> Sockets:
        """Gone, throttled, or not allowed."""
        gone = refusal("GoneException", 410) if is_gone else None
        return _sockets(_Aws(error=gone or refusal_for(failure)))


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


@pytest.mark.parametrize(
    ("error", "category"),
    [
        (refusal("LimitExceededException", 429), Unavailable),
        (refusal("InternalFailure", 500), Unavailable),
        (EndpointConnectionError(endpoint_url="aws"), Unavailable),
        (refusal("AccessDeniedException", 403), UpstreamFailed),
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


class ConnectionsContract(ABC):
    """What keeping track of the open pages promises."""

    @abstractmethod
    def connections(self, failure: Failure | None = None) -> Connections:
        """The port, empty; with ``failure``, one that raises it whatever is asked."""

    async def test_connections_are_found_by_their_adjuster_until_removed(self) -> None:
        """Both steps are safe to repeat, since API Gateway may ask twice."""
        connections = self.connections()
        dana, sam = AdjusterId("dana"), AdjusterId("sam")
        for name, adjuster in (("d1", dana), ("d2", dana), ("d2", dana), ("s1", sam)):
            await connections.add(
                ConnectionId(name), adjuster=adjuster, expires_at=EXPIRY
            )

        assert sorted(await connections.of(dana)) == ["d1", "d2"]

        await connections.remove(ConnectionId("d1"))
        await connections.remove(ConnectionId("d1"))

        assert await connections.of(dana) == ("d2",)
        assert await connections.of(AdjusterId("nobody")) == ()

    @pytest.mark.parametrize(
        "failure", [ConnectionsUnavailableError, ConnectionsFailedError]
    )
    async def test_every_call_fails_with_the_ports_own_errors(
        self, failure: Failure
    ) -> None:
        """An empty answer would look like nobody being there."""
        connections, page = self.connections(failure), ConnectionId("d1")

        with pytest.raises(failure):
            await connections.add(page, adjuster=AdjusterId("dana"), expires_at=EXPIRY)
        with pytest.raises(failure):
            await connections.remove(page)
        with pytest.raises(failure):
            await connections.of(AdjusterId("dana"))


def _unreachable_dynamodb() -> DynamoDBClient:
    return boto3.session.Session().client(
        "dynamodb",
        # Nothing listens on that port, so the first try is over at once.
        endpoint_url="http://127.0.0.1:9",
        config=Config(retries={"mode": "standard", "total_max_attempts": 1}),
    )


class TestInMemoryConnections(ConnectionsContract):
    """The fake of the live updates' tests."""

    @override
    def connections(self, failure: Failure | None = None) -> Connections:
        """It raises what it is given."""
        return InMemoryConnections(failure=raised(failure))


@pytest.mark.timeout(30)  # the first one starts moto
@pytest.mark.usefixtures("moto")
class TestDynamoDbConnections(ConnectionsContract):
    """The adapter, on a table like the stack's."""

    @override
    def connections(self, failure: Failure | None = None) -> Connections:
        """Without the table, or without anybody answering, if it has to fail."""
        client = boto3.session.Session().client("dynamodb")
        if failure is ConnectionsUnavailableError:
            client = _unreachable_dynamodb()
        elif failure is None:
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
