"""The Personas' passwords in SSM, and signing in to the Cognito user pool."""

from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from botocore.config import Config
from botocore.exceptions import ClientError, ConnectionError, HTTPClientError  # noqa: A004 -- botocore's name (expires 2027-12-31)

from persona_tokens.errors import BusyError, NotSetUpError

if TYPE_CHECKING:
    from collections.abc import Generator

    from boto3.session import Session
    from types_boto3_cognito_idp import CognitoIdentityProviderClient
    from types_boto3_ssm import SSMClient

# Two calls, each tried twice, stay below the function's 25 s.
_DEADLINES = Config(
    connect_timeout=1, read_timeout=4, retries={"total_max_attempts": 2}
)
_THROTTLED = frozenset({"ThrottlingException", "TooManyRequestsException"})
_SERVER_ERROR = 500
# What `users:personas` repairs. Cognito calls a wrong password NotAuthorized.
_NOT_SET_UP = frozenset(
    {
        "NotAuthorizedException",
        "ParameterNotFound",
        "PasswordResetRequiredException",
        "UserNotConfirmedException",
        "UserNotFoundException",
    }
)


def connect_to_ssm(session: Session) -> SSMClient:
    """The client with this service's deadlines."""
    return session.client("ssm", config=_DEADLINES)


def connect_to_cognito(session: Session) -> CognitoIdentityProviderClient:
    """The client with this service's deadlines."""
    return session.client("cognito-idp", config=_DEADLINES)


@dataclass(frozen=True, slots=True, kw_only=True)
class SsmPasswords:
    """The parameters ``<prefix>/<persona id>/password``."""

    client: SSMClient
    prefix: str

    def password_of(self, persona_id: str) -> str:
        """The password as it is now.

        Raises:
            NotSetUpError: there is none.
            BusyError: SSM can't answer right now.
        """
        with _classified():
            response = self.client.get_parameter(
                Name=f"{self.prefix}/{persona_id}/password", WithDecryption=True
            )
        return response["Parameter"].get("Value", "")


@dataclass(frozen=True, slots=True, kw_only=True)
class CognitoStaff:
    """The user pool, through the app client that machines sign in with."""

    client: CognitoIdentityProviderClient
    user_pool_id: str
    client_id: str

    def id_token_of(self, username: str, *, password: str) -> str:
        """Sign the user in and return the ID token alone.

        Raises:
            NotSetUpError: there is no such user, or the password isn't theirs for good.
            BusyError: Cognito can't answer right now.
        """
        with _classified():
            response = self.client.admin_initiate_auth(
                UserPoolId=self.user_pool_id,
                ClientId=self.client_id,
                AuthFlow="ADMIN_USER_PASSWORD_AUTH",
                AuthParameters={"USERNAME": username, "PASSWORD": password},
            )
        # The access and the refresh token end here.
        token = response.get("AuthenticationResult", {}).get("IdToken")
        if token is None:
            # A challenge, such as choosing a new password.
            raise NotSetUpError
        return token


@contextmanager
def _classified() -> Generator[None]:
    """Turn AWS's refusals into ours; any other one is a bug and stays as it is."""
    try:
        yield
    except (ConnectionError, HTTPClientError) as error:
        raise BusyError from error
    except ClientError as error:
        code = error.response.get("Error", {}).get("Code")
        status = error.response.get("ResponseMetadata", {}).get("HTTPStatusCode", 0)
        if code in _THROTTLED or status >= _SERVER_ERROR:
            raise BusyError from error
        if code in _NOT_SET_UP:
            raise NotSetUpError from error
        raise
