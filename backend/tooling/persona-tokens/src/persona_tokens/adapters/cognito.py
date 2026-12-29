"""Signing in to the Cognito user pool."""

import asyncio
import base64
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from persona_tokens.adapters.aws_errors import translated
from persona_tokens.adapters.deadlines import DEADLINES
from persona_tokens.application import NotSetUpError, PersonaToken

if TYPE_CHECKING:
    from boto3.session import Session
    from types_boto3_cognito_idp import CognitoIdentityProviderClient

_DEPENDENCY = "cognito"


def connect_to_cognito(session: Session) -> CognitoIdentityProviderClient:
    """The client with this service's deadlines."""
    return session.client("cognito-idp", config=DEADLINES)


@dataclass(frozen=True, slots=True, kw_only=True)
class CognitoStaff:
    """The user pool, through the app client that machines sign in with."""

    client: CognitoIdentityProviderClient
    user_pool_id: str
    client_id: str

    async def token_of(self, username: str, *, password: str) -> PersonaToken:
        """Sign the user in; only the ID token comes back.

        Raises:
            NotSetUpError: there is no such user, or the password isn't theirs for good.
            BusyError: Cognito can't answer right now.
        """
        with translated(_DEPENDENCY):
            response = await asyncio.to_thread(
                self.client.admin_initiate_auth,
                UserPoolId=self.user_pool_id,
                ClientId=self.client_id,
                AuthFlow="ADMIN_USER_PASSWORD_AUTH",
                AuthParameters={"USERNAME": username, "PASSWORD": password},
            )
        # The access and the refresh token end here.
        id_token = response.get("AuthenticationResult", {}).get("IdToken")
        if id_token is None:
            # A challenge, such as choosing a new password.
            raise NotSetUpError(dependency=_DEPENDENCY)
        return PersonaToken(id_token=id_token, expires_at=_expiry_of(id_token))


def _expiry_of(token: str) -> datetime:
    # From the token itself: Cognito's `ExpiresIn` is about the access token. The
    # signature needs no check, because the token came from Cognito a moment ago.
    payload = token.split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    return datetime.fromtimestamp(claims["exp"], UTC)
