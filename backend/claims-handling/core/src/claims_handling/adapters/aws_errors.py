"""Which AWS answers mean "not now" and which mean "no"."""

from http import HTTPStatus
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from botocore.exceptions import ClientError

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


def is_transient(error: ClientError) -> bool:
    """Whether the same request may work in a moment."""
    status = error.response["ResponseMetadata"]["HTTPStatusCode"]
    return (
        error.response["Error"].get("Code") in _NOT_NOW
        or status >= HTTPStatus.INTERNAL_SERVER_ERROR
    )
