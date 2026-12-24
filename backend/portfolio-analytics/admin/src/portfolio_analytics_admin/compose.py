"""The one composition root: settings in, wired use cases out."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from portfolio_analytics.adapters import (
    AthenaNfipLossRecords,
    AthenaQueries,
    S3SnapshotArchive,
)
from portfolio_analytics.application import (
    CheckNfipHistory,
    DependencyFailedError,
    LoadNfipHistory,
)

if TYPE_CHECKING:
    from portfolio_analytics.application import SnapshotArchive
    from portfolio_analytics_admin.settings import Settings


@dataclass(frozen=True, slots=True, kw_only=True)
class UseCases:
    """What the CLI and the cloud tests run against AWS."""

    load: LoadNfipHistory
    check: CheckNfipHistory
    # For `fetch`, whose fallback only reads one file back.
    snapshots: SnapshotArchive


def compose(settings: Settings) -> UseCases:
    """Wire the use cases to the deployed ``portfolio-analytics`` stack.

    Raises:
        DependencyFailedError: there are no usable AWS credentials.
    """
    session = boto3.session.Session(region_name=settings.region)
    # Long reads: S3 answers the 108 MB upload only once it has all of it.
    config = Config(
        connect_timeout=5,
        read_timeout=120,
        retries={"mode": "standard", "total_max_attempts": 3},
    )
    try:
        account = session.client("sts", config=config).get_caller_identity()["Account"]
    except (ClientError, BotoCoreError) as exc:
        # An expired SSO session is by far the likeliest cause.
        raise DependencyFailedError(
            dependency="sts",
            operation="GetCallerIdentity",
            code=f"{type(exc).__name__}: sign in with `aws sso login`",
        ) from exc
    bucket = f"{settings.project}-{settings.environment}-portfolio-lake-{account}"
    loss_records = AthenaNfipLossRecords(
        athena=AthenaQueries(
            client=session.client("athena", config=config),
            workgroup=settings.workgroup,
        ),
        glue=session.client("glue", config=config),
        bucket=bucket,
    )
    snapshots = S3SnapshotArchive(
        client=session.client("s3", config=config), bucket=bucket
    )
    check = CheckNfipHistory(loss_records=loss_records)
    return UseCases(
        check=check,
        load=LoadNfipHistory(
            snapshots=snapshots, loss_records=loss_records, check=check
        ),
        snapshots=snapshots,
    )


__all__ = ["UseCases", "compose"]
