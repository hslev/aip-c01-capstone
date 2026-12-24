"""The staff user pool, which the foundation stack owns."""

import asyncio
from typing import TYPE_CHECKING

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from claims_handling.adapters.aws_errors import is_transient
from claims_handling.application import (
    AdjusterId,
    StaffUsersFailedError,
    StaffUsersUnavailableError,
)

if TYPE_CHECKING:
    from types_boto3_cognito_idp import CognitoIdentityProviderClient

_DEPENDENCY = "cognito"


def connect_to_cognito(*, region: str) -> CognitoIdentityProviderClient:
    """Build the one Cognito client of a cold start."""
    return boto3.session.Session().client(
        "cognito-idp",
        region_name=region,
        config=Config(
            connect_timeout=2,
            read_timeout=10,
            retries={"mode": "standard", "total_max_attempts": 3},
        ),
    )


class CognitoStaffUsers:
    """Implements ``StaffUsers``."""

    def __init__(
        self, *, client: CognitoIdentityProviderClient, user_pool_id: str
    ) -> None:
        """Take the client and the pool."""
        self._client = client
        self._user_pool_id = user_pool_id

    async def find(self, username: str) -> AdjusterId | None:
        """Ask for exactly that user; a search could match somebody else too."""
        try:
            user = await asyncio.to_thread(
                self._client.admin_get_user,
                UserPoolId=self._user_pool_id,
                Username=username,
            )
        except ClientError as error:
            if error.response["Error"].get("Code") == "UserNotFoundException":
                return None
            if is_transient(error):
                raise StaffUsersUnavailableError(dependency=_DEPENDENCY) from error
            raise StaffUsersFailedError(dependency=_DEPENDENCY) from error
        except BotoCoreError as error:
            raise StaffUsersUnavailableError(dependency=_DEPENDENCY) from error
        # Cognito gives every user a sub.
        return AdjusterId(
            next(
                attribute.get("Value", "")
                for attribute in user.get("UserAttributes", [])
                if attribute["Name"] == "sub"
            )
        )
