"""Turn a raw botocore failure into the port error its callers handle."""

from botocore.exceptions import (
    BotoCoreError,
    ClientError,
    HTTPClientError,
)
from botocore.exceptions import ConnectionError as BotoConnectionError

from portfolio_analytics.application import (
    DependencyFailedError,
    DependencyUnavailableError,
)

_RETRYABLE_CODES = frozenset(
    {
        "InternalServerException",
        "InternalServiceException",
        "RequestTimeout",
        "SlowDown",
        "Throttling",
        "ThrottlingException",
        "TooManyRequestsException",
    }
)
_SERVER_ERROR = 500


def error_code(exc: ClientError) -> str:
    """Return the service's error code, or ``Unknown``."""
    return exc.response.get("Error", {}).get("Code", "Unknown")


def translated(
    exc: ClientError | BotoCoreError, *, dependency: str, operation: str
) -> DependencyUnavailableError | DependencyFailedError:
    """Classify by whether a retry may help (ADR 0003)."""
    unavailable = DependencyUnavailableError(dependency=dependency, operation=operation)
    if isinstance(exc, ClientError):
        code = error_code(exc)
        status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode", 0)
        if code in _RETRYABLE_CODES or status >= _SERVER_ERROR:
            return unavailable
        return DependencyFailedError(
            dependency=dependency, operation=operation, code=code
        )
    if isinstance(exc, (BotoConnectionError, HTTPClientError)):
        return unavailable
    # Expired SSO, no credentials, no region: the operator has to act.
    return DependencyFailedError(
        dependency=dependency, operation=operation, code=type(exc).__name__
    )


__all__ = ["error_code", "translated"]
