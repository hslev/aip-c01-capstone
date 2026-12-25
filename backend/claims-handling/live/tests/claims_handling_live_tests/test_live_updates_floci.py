"""The WebSocket as deployed, on Floci: from the pipeline's event to an open page.

The real zip behind the stack's routes, authorizer, table and rule. A bucket plays the
user pool: it holds the key document, at an address that Floci's Lambdas can reach.
"""

import asyncio
import io
import json
import time
import zipfile
from http import HTTPStatus
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit
from uuid import UUID

import boto3
import pytest
from websockets.exceptions import InvalidStatus
from websockets.sync.client import connect as open_socket
from websockets.typing import Subprotocol

from claims_handling.adapters.claim_events import (
    DETAIL_TYPE,
    SOURCE,
    EventBridgeClaimEvents,
    connect_to_event_bus,
)
from claims_handling.application import (
    AdjusterId,
    ClaimId,
    ClaimState,
    ClaimStateChanged,
)
from contracts.claims_handling.live import SUBPROTOCOL

from .id_tokens import POOL_KEY, SOMEONE_ELSES_KEY, id_token, published

if TYPE_CHECKING:
    from collections.abc import Generator

    from websockets.sync.client import ClientConnection

# Five cold starts.
pytestmark = [pytest.mark.integration, pytest.mark.timeout(120)]

_ZIP = Path(__file__).resolve().parents[2] / "dist/claims-handling-live-local.zip"
_ROLE = "arn:aws:iam::000000000000:role/floci-does-not-check"
_STAGE = "ws"
_CLIENT = "web-client"
_CLAIM = ClaimId(UUID("0199a1b2-0000-7000-8000-000000000001"))
_PROBE = """
import os

def handler(event, context):
    return os.environ["AWS_ENDPOINT_URL"]
"""


class _Live:
    """The deployed WebSocket, and the user pool whose tokens open it."""

    def __init__(self, *, url: str, issuer: str, table: str) -> None:
        self._url = url
        self._issuer = issuer
        self._table = table

    def open_page(self, adjuster: str) -> ClientConnection:
        """Connect as the web app does."""
        return self.connect(id_token(iss=self._issuer, aud=_CLIENT, sub=adjuster))

    def forged_token(self) -> str:
        """Right in everything but the signature."""
        return id_token(SOMEONE_ELSES_KEY, iss=self._issuer, aud=_CLIENT)

    def connect(self, token: str) -> ClientConnection:
        """Offer ``token`` as the second subprotocol."""
        return open_socket(
            self._url,
            subprotocols=[Subprotocol(SUBPROTOCOL), Subprotocol(token)],
            open_timeout=60,
        )

    def connected(self) -> list[str]:
        """Whose connections the table holds."""
        items = boto3.session.Session().client("dynamodb").scan(TableName=self._table)
        return sorted(item["adjuster"]["S"] for item in items["Items"])

    def wait_until_nobody_is_connected(self) -> None:
        """A closed page is forgotten, a moment after it has gone."""
        deadline = time.monotonic() + 30
        while still_there := self.connected():
            assert time.monotonic() < deadline, still_there
            time.sleep(0.2)


@pytest.fixture
def live(floci: str, resource_name: str) -> Generator[_Live]:
    """The live updates as infra/stacks/claims-handling/live.tf sets them up."""
    session = boto3.session.Session()
    functions = session.client("lambda")
    names: list[str] = []

    def create(name: str, *, handler: str, code: bytes, **settings: str) -> str:
        name = f"{resource_name}-{name}"
        created = functions.create_function(
            FunctionName=name,
            Runtime="python3.14",
            Role=_ROLE,
            Handler=handler,
            Code={"ZipFile": code},
            Timeout=60,
            MemorySize=512,
            Environment={"Variables": settings},
        )
        names.append(name)
        return created["FunctionArn"]

    try:
        probe = create("probe", handler="probe.handler", code=_probe_zip())
        # Where Floci is for its own Lambdas, which is another address than ours.
        inside = json.loads(
            functions.invoke(FunctionName=probe)["Payload"].read()
        ).rstrip("/")
        issuer = f"{inside}/{resource_name}"
        _publish_keys(resource_name)
        _create_table(resource_name)
        gateway = session.client("apigatewayv2")
        api = gateway.create_api(
            Name=resource_name,
            ProtocolType="WEBSOCKET",
            RouteSelectionExpression="$request.body.action",
        )["ApiId"]
        arns = {
            name: create(
                name,
                handler=f"claims_handling_live.{name}.handler",
                code=_ZIP.read_bytes(),
                CLAIMS_HANDLING_TOKEN_ISSUER=issuer,
                CLAIMS_HANDLING_TOKEN_AUDIENCES=json.dumps([_CLIENT]),
                CLAIMS_HANDLING_CONNECTIONS_TABLE=resource_name,
                CLAIMS_HANDLING_SOCKET_ENDPOINT=f"{inside}/execute-api/{api}/{_STAGE}",
            )
            for name in ("authorizer", "connect", "disconnect", "notifier")
        }
        _serve(api, arns)
        _notify_of_changes(resource_name, arns["notifier"])
        yield _Live(
            url=f"ws://{urlsplit(floci).netloc}/ws/{api}/{_STAGE}",
            issuer=issuer,
            table=resource_name,
        )
    finally:
        # The bus is shared, and each function keeps a container until it goes.
        _forget_changes(resource_name)
        for name in names:
            functions.delete_function(FunctionName=name)


def _probe_zip() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("probe.py", _PROBE)
    return buffer.getvalue()


def _publish_keys(bucket: str) -> None:
    s3 = boto3.session.Session().client("s3")
    s3.create_bucket(Bucket=bucket)
    s3.put_object(
        Bucket=bucket,
        Key=".well-known/jwks.json",
        Body=json.dumps(published(POOL_KEY)).encode(),
    )


def _create_table(name: str) -> None:
    boto3.session.Session().client("dynamodb").create_table(
        TableName=name,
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


def _serve(api: str, arns: dict[str, str]) -> None:
    gateway = boto3.session.Session().client("apigatewayv2")

    def invocations(name: str) -> str:
        return (
            "arn:aws:apigateway:us-east-1:lambda:path/2015-03-31/functions/"
            f"{arns[name]}/invocations"
        )

    authorizer = gateway.create_authorizer(
        ApiId=api,
        Name="cognito-id-token",
        AuthorizerType="REQUEST",
        AuthorizerUri=invocations("authorizer"),
        IdentitySource=["route.request.header.Sec-WebSocket-Protocol"],
    )["AuthorizerId"]
    targets = {
        name: gateway.create_integration(
            ApiId=api,
            IntegrationType="AWS_PROXY",
            IntegrationMethod="POST",
            IntegrationUri=invocations(name),
        )["IntegrationId"]
        for name in ("connect", "disconnect")
    }
    gateway.create_route(
        ApiId=api,
        RouteKey="$connect",
        Target=f"integrations/{targets['connect']}",
        AuthorizationType="CUSTOM",
        AuthorizerId=authorizer,
    )
    gateway.create_route(
        ApiId=api,
        RouteKey="$disconnect",
        Target=f"integrations/{targets['disconnect']}",
    )
    deployment = gateway.create_deployment(ApiId=api)["DeploymentId"]
    gateway.create_stage(ApiId=api, StageName=_STAGE, DeploymentId=deployment)


def _notify_of_changes(rule: str, notifier_arn: str) -> None:
    events = boto3.session.Session().client("events")
    events.put_rule(
        Name=rule,
        EventPattern=json.dumps({"source": [SOURCE], "detail-type": [DETAIL_TYPE]}),
    )
    events.put_targets(Rule=rule, Targets=[{"Id": "notifier", "Arn": notifier_arn}])


def _forget_changes(rule: str) -> None:
    events = boto3.session.Session().client("events")
    if events.list_rules(NamePrefix=rule)["Rules"]:
        events.remove_targets(Rule=rule, Ids=["notifier"])
        events.delete_rule(Name=rule)


def _announce(assignee: str) -> None:
    """Put the event on the bus as the pipeline's steps do."""
    events = EventBridgeClaimEvents(
        client=connect_to_event_bus(boto3.session.Session(region_name="us-east-1")),
        trace_header=lambda: None,
    )
    asyncio.run(
        events.publish(
            ClaimStateChanged(
                claim_id=_CLAIM,
                state=ClaimState.AWAITING_REVIEW,
                assignee=AdjusterId(assignee),
            )
        )
    )


def test_only_the_assigned_adjusters_pages_hear_of_a_changed_claim(live: _Live) -> None:
    """Event in, message out; and who may not connect doesn't."""
    with pytest.raises(InvalidStatus) as refused:
        live.connect(live.forged_token())
    assert refused.value.response.status_code == HTTPStatus.FORBIDDEN

    with live.open_page("lee") as other, live.open_page("dana") as page:
        assert page.subprotocol == SUBPROTOCOL
        assert live.connected() == ["dana", "lee"]

        _announce("dana")

        assert json.loads(page.recv(timeout=60)) == {
            "type": "claim.changed",
            "claim_id": str(_CLAIM),
            "state": "awaiting_review",
        }
        with pytest.raises(TimeoutError):
            other.recv(timeout=2)

    live.wait_until_nobody_is_connected()
