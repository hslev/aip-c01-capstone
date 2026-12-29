"""Which AWS answers mean "not now" and which mean "not set up"."""

from contextlib import contextmanager
from http import HTTPStatus
from typing import TYPE_CHECKING

from botocore.exceptions import ClientError, ConnectionError, HTTPClientError  # noqa: A004 -- botocore's name (expires 2027-12-31)

from persona_tokens.application import BusyError, NotSetUpError

if TYPE_CHECKING:
    from collections.abc import Generator

_THROTTLED = frozenset({"ThrottlingException", "TooManyRequestsException"})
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


@contextmanager
def translated(dependency: str) -> Generator[None]:
    """Turn AWS's refusals into ours; any other one is a bug and stays as it is.

    Raises:
        BusyError: the same request may work in a moment. No answer counts too.
        NotSetUpError: it won't, until someone runs `users:personas`.
    """
    try:
        yield
    except (ConnectionError, HTTPClientError) as error:
        raise BusyError(dependency=dependency) from error
    except ClientError as error:
        code = error.response.get("Error", {}).get("Code")
        status = error.response.get("ResponseMetadata", {}).get("HTTPStatusCode", 0)
        if code in _THROTTLED or status >= HTTPStatus.INTERNAL_SERVER_ERROR:
            raise BusyError(dependency=dependency) from error
        if code in _NOT_SET_UP:
            raise NotSetUpError(dependency=dependency) from error
        raise
