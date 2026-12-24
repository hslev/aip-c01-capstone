"""The one composition root: settings in, what the handlers call out."""

from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING

import boto3

from claims_handling.adapters import IngestCounters, SystemClock
from claims_handling.adapters.connections import (
    DynamoDbConnections,
    connect_to_dynamodb,
)
from claims_handling.adapters.sockets import ApiGatewaySockets, connect_to_sockets
from claims_handling.application import Connect, Disconnect, NotifyAdjuster
from claims_handling_live.telemetry import metrics
from claims_handling_live.tokens import IdTokens, fetch_keys

if TYPE_CHECKING:
    from claims_handling_live.settings import Settings


@dataclass(frozen=True, slots=True, kw_only=True)
class UseCases:
    """What the functions behind the authorizer do."""

    connect: Connect
    disconnect: Disconnect
    notify_adjuster: NotifyAdjuster


def compose_tokens(settings: Settings) -> IdTokens:
    """Build what the authorizer needs, and none of the AWS clients."""
    return IdTokens(
        issuer=settings.token_issuer,
        audiences=settings.token_audiences,
        fetch_keys=partial(fetch_keys, settings.token_issuer),
    )


def compose(settings: Settings) -> UseCases:
    """Build every client and use case once per cold start."""
    session = boto3.session.Session(region_name=settings.region)
    connections = DynamoDbConnections(
        client=connect_to_dynamodb(session),
        table=settings.connections_table,
    )
    return UseCases(
        connect=Connect(connections=connections, clock=SystemClock()),
        disconnect=Disconnect(connections=connections),
        notify_adjuster=NotifyAdjuster(
            connections=connections,
            sockets=ApiGatewaySockets(
                client=connect_to_sockets(session, endpoint=settings.socket_endpoint)
            ),
            metrics=IngestCounters(metrics),
        ),
    )
