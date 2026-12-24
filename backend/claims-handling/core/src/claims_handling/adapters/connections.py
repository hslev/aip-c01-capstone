"""The open connections, in a DynamoDB table that forgets them by itself."""

import asyncio
from typing import TYPE_CHECKING

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from claims_handling.adapters.aws_errors import is_transient
from claims_handling.application import (
    ClaimsHandlingError,
    ConnectionId,
    ConnectionsFailedError,
    ConnectionsUnavailableError,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from datetime import datetime

    from types_boto3_dynamodb import DynamoDBClient

    from claims_handling.application import AdjusterId

# The stack gives the table this index and these attributes.
INDEX = "adjuster"
_DEPENDENCY = "dynamodb"


def connect_to_dynamodb(*, region: str) -> DynamoDBClient:
    """Build the one DynamoDB client of a cold start."""
    return boto3.session.Session().client(
        "dynamodb",
        region_name=region,
        config=Config(
            connect_timeout=1,
            read_timeout=2,
            retries={"mode": "standard", "total_max_attempts": 3},
        ),
    )


class DynamoDbConnections:
    """Implements ``Connections`` with one item per connection."""

    def __init__(self, *, client: DynamoDBClient, table: str) -> None:
        """Take the client and the table's name."""
        self._client = client
        self._table = table

    async def add(
        self, connection: ConnectionId, *, adjuster: AdjusterId, expires_at: datetime
    ) -> None:
        """Put the item; DynamoDB deletes it some time after ``expires_at``."""
        await _call(
            lambda: self._client.put_item(
                TableName=self._table,
                Item={
                    "connection_id": {"S": connection},
                    "adjuster": {"S": adjuster},
                    "expires_at": {"N": str(int(expires_at.timestamp()))},
                },
            )
        )

    async def remove(self, connection: ConnectionId) -> None:
        """Delete the item; a missing one is no error."""
        await _call(
            lambda: self._client.delete_item(
                TableName=self._table, Key={"connection_id": {"S": connection}}
            )
        )

    async def of(self, adjuster: AdjusterId) -> tuple[ConnectionId, ...]:
        """Ask the index, which lags the table by less than a second.

        One page holds thousands of ids, more than one person has tabs.
        """
        answer = await _call(
            lambda: self._client.query(
                TableName=self._table,
                IndexName=INDEX,
                KeyConditionExpression="adjuster = :adjuster",
                ExpressionAttributeValues={":adjuster": {"S": adjuster}},
            )
        )
        return tuple(
            ConnectionId(item["connection_id"]["S"]) for item in answer["Items"]
        )


async def _call[Answer](request: Callable[[], Answer]) -> Answer:
    try:
        return await asyncio.to_thread(request)
    except (ClientError, BotoCoreError) as error:
        raise _failure(error) from error


def _failure(error: ClientError | BotoCoreError) -> ClaimsHandlingError:
    if isinstance(error, ClientError) and not is_transient(error):
        return ConnectionsFailedError(dependency=_DEPENDENCY)
    return ConnectionsUnavailableError(dependency=_DEPENDENCY)
