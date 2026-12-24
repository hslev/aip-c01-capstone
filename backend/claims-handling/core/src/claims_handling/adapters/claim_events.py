"""Claim events on the account's default event bus, written and read here."""

import asyncio
import json
from typing import TYPE_CHECKING, Any
from uuid import UUID

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from pydantic import BaseModel, ConfigDict

from claims_handling.adapters.aws_errors import is_transient
from claims_handling.application import (
    AdjusterId,
    ClaimEventsFailedError,
    ClaimEventsUnavailableError,
    ClaimId,
    ClaimState,
    ClaimStateChanged,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from types_boto3_events import EventBridgeClient
    from types_boto3_events.type_defs import PutEventsRequestEntryTypeDef

# The stack's rule matches both.
SOURCE = "claims-handling"
DETAIL_TYPE = "ClaimStateChanged"
_DEPENDENCY = "eventbridge"


class _Detail(BaseModel):
    """Ids and a state, never a field's value: EventBridge may keep it for a day."""

    model_config = ConfigDict(frozen=True, extra="ignore", hide_input_in_errors=True)

    claim_id: UUID
    state: ClaimState
    assignee: str


def connect_to_event_bus(*, region: str) -> EventBridgeClient:
    """Build the one EventBridge client of a cold start.

    It gives up soon: the pipeline step that publishes has its real work done.
    """
    return boto3.session.Session().client(
        "events",
        region_name=region,
        config=Config(
            connect_timeout=1,
            read_timeout=2,
            retries={"mode": "standard", "total_max_attempts": 2},
        ),
    )


class EventBridgeClaimEvents:
    """Implements ``ClaimEvents`` on the default bus."""

    def __init__(
        self, *, client: EventBridgeClient, trace_header: Callable[[], str | None]
    ) -> None:
        """Take the client, and what names the trace that an event belongs to."""
        self._client = client
        self._trace_header = trace_header

    async def publish(self, event: ClaimStateChanged) -> None:
        """Put the one event."""
        detail = _Detail(
            claim_id=event.claim_id, state=event.state, assignee=event.assignee
        )
        entry: PutEventsRequestEntryTypeDef = {
            "Source": SOURCE,
            "DetailType": DETAIL_TYPE,
            "Detail": json.dumps(detail.model_dump(mode="json")),
        }
        if (header := self._trace_header()) is not None:
            entry["TraceHeader"] = header
        try:
            answer = await asyncio.to_thread(self._client.put_events, Entries=[entry])
        except ClientError as error:
            if is_transient(error):
                raise ClaimEventsUnavailableError(dependency=_DEPENDENCY) from error
            raise ClaimEventsFailedError(dependency=_DEPENDENCY) from error
        except BotoCoreError as error:
            raise ClaimEventsUnavailableError(dependency=_DEPENDENCY) from error
        # The call succeeds even when the bus takes none of its entries.
        if answer["FailedEntryCount"]:
            raise ClaimEventsFailedError(dependency=_DEPENDENCY)


def state_change_in(event: Mapping[str, Any]) -> ClaimStateChanged:
    """What an event that the rule let through says."""
    detail = _Detail.model_validate(event["detail"])
    return ClaimStateChanged(
        claim_id=ClaimId(detail.claim_id),
        state=detail.state,
        assignee=AdjusterId(detail.assignee),
    )
