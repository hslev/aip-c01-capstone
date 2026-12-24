"""Messages to open pages, through API Gateway's connection endpoint."""

import asyncio
from typing import TYPE_CHECKING

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from claims_handling.adapters.aws_errors import is_transient
from claims_handling.application import SocketsFailedError, SocketsUnavailableError
from contracts import ClaimChangedV1

if TYPE_CHECKING:
    from types_boto3_apigatewaymanagementapi import ApiGatewayManagementApiClient

    from claims_handling.application import ClaimStateChanged, ConnectionId

_DEPENDENCY = "api-gateway"


def connect_to_sockets(*, region: str, endpoint: str) -> ApiGatewayManagementApiClient:
    """Build the one client of a cold start, for the stage at ``endpoint``."""
    return boto3.session.Session().client(
        "apigatewaymanagementapi",
        region_name=region,
        endpoint_url=endpoint,
        config=Config(
            connect_timeout=1,
            read_timeout=2,
            retries={"mode": "standard", "total_max_attempts": 2},
        ),
    )


class ApiGatewaySockets:
    """Implements ``Sockets`` for the connections of one WebSocket API."""

    def __init__(self, *, client: ApiGatewayManagementApiClient) -> None:
        """Take the client; its endpoint names the API."""
        self._client = client

    async def send(self, connection: ConnectionId, event: ClaimStateChanged) -> bool:
        """Post the published message: the Claim's id and its state, nothing else."""
        message = ClaimChangedV1(
            type="claim.changed", claim_id=event.claim_id, state=event.state.value
        )
        try:
            await asyncio.to_thread(
                self._client.post_to_connection,
                ConnectionId=connection,
                Data=message.model_dump_json().encode(),
            )
        except ClientError as error:
            if error.response["Error"].get("Code") == "GoneException":
                return False
            if is_transient(error):
                raise SocketsUnavailableError(dependency=_DEPENDENCY) from error
            raise SocketsFailedError(dependency=_DEPENDENCY) from error
        except BotoCoreError as error:
            raise SocketsUnavailableError(dependency=_DEPENDENCY) from error
        return True
