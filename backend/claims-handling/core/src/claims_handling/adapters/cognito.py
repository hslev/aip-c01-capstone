"""The staff user pool, which the foundation stack owns."""

import asyncio
from functools import partial
from typing import TYPE_CHECKING

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from claims_handling.adapters.aws_errors import code_of, translated
from claims_handling.application import (
    AdjusterId,
    StaffUsersFailedError,
    StaffUsersUnavailableError,
)

if TYPE_CHECKING:
    from types_boto3_cognito_idp import CognitoIdentityProviderClient

_DEPENDENCY = "cognito"
_translated = partial(
    translated,
    _DEPENDENCY,
    unavailable=StaffUsersUnavailableError,
    failed=StaffUsersFailedError,
)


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
        with _translated():
            try:
                user = await asyncio.to_thread(
                    self._client.admin_get_user,
                    UserPoolId=self._user_pool_id,
                    Username=username,
                )
            except ClientError as error:
                if code_of(error) == "UserNotFoundException":
                    return None
                raise
        # Cognito gives every user a sub.
        return AdjusterId(
            next(
                attribute.get("Value", "")
                for attribute in user.get("UserAttributes", [])
                if attribute["Name"] == "sub"
            )
        )
