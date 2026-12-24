"""What boto raises when an AWS service says no, and what a port makes of it."""

from botocore.exceptions import ClientError

from claims_handling.application import Unavailable, UpstreamFailed

# One of the two errors that every port on an AWS service has.
type Failure = type[Unavailable | UpstreamFailed]


def refusal(code: str, status: int = 400) -> ClientError:
    """An error whose message must never leave the adapter."""
    return ClientError(
        {
            "Error": {"Code": code, "Message": "planted"},
            "ResponseMetadata": {"HTTPStatusCode": status},
        },  # ty: ignore[invalid-argument-type] -- a real response has more metadata nobody reads (expires 2027-12-31)
        "AnyOperation",
    )


def refusal_for(failure: Failure | None) -> ClientError | None:
    """What AWS says when the adapter has to raise ``failure``."""
    if failure is None:
        return None
    if issubclass(failure, Unavailable):
        return refusal("ThrottlingException")
    return refusal("AccessDeniedException", 403)


def raised(failure: Failure | None) -> Exception | None:
    """What a fake is told to raise."""
    return None if failure is None else failure(dependency="memory")
