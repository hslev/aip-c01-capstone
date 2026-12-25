"""Which AWS answers mean "not now" and which mean "no"."""

from contextlib import contextmanager
from http import HTTPStatus
from typing import TYPE_CHECKING

from botocore.exceptions import BotoCoreError, ClientError

if TYPE_CHECKING:
    from collections.abc import Generator

    from claims_handling.application import Unavailable, UpstreamFailed

_NOT_NOW = frozenset(
    {
        "LimitExceededException",  # how API Gateway says too many messages
        "RequestTimeout",
        "ServiceQuotaExceededException",  # too many jobs at once
        "SlowDown",
        "ThrottlingException",
        "TooManyRequestsException",
    }
)


@contextmanager
def translated(
    dependency: str,
    *,
    unavailable: type[Unavailable],
    failed: type[UpstreamFailed],
) -> Generator[None]:
    """Turn boto's errors into a port's two, by what they mean to a caller.

    Each adapter binds its own dependency and errors once, with ``partial``.

    Raises:
        Unavailable: the same request may work in a moment. No answer counts too.
        UpstreamFailed: it won't.
    """
    try:
        yield
    except ClientError as error:
        if _is_transient(error):
            raise unavailable(dependency=dependency) from error
        raise failed(dependency=dependency) from error
    except BotoCoreError as error:
        raise unavailable(dependency=dependency) from error


def code_of(error: ClientError) -> str | None:
    """What AWS calls the error."""
    return error.response["Error"].get("Code")


def _is_transient(error: ClientError) -> bool:
    status = error.response["ResponseMetadata"]["HTTPStatusCode"]
    return code_of(error) in _NOT_NOW or status >= HTTPStatus.INTERNAL_SERVER_ERROR
