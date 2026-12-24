"""How every Claims Handling Lambda reaches the database."""

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

from botocore.config import Config

from capstone_platform.data_api import DataApi

if TYPE_CHECKING:
    from boto3.session import Session


@dataclass(frozen=True, slots=True, kw_only=True)
class DatabaseAddress:
    """Which database, and the secret with its user's password."""

    cluster_arn: str
    secret_arn: str
    name: str


def connect(
    session: Session,
    address: DatabaseAddress,
    *,
    concurrency: int,
    read_timeout_s: int = 10,
) -> DataApi:
    """Build the one Data API client of a cold start, on the runner's loop.

    ``concurrency`` sizes the semaphore and the connection pool; the caller sizes
    its executor with the same number. The default deadline leaves a request
    handler time to answer for itself before API Gateway gives up at 29 s.
    """
    config = Config(
        max_pool_connections=concurrency,
        connect_timeout=2,
        read_timeout=read_timeout_s,
        # No retry: a statement that timed out may still have run, and running it
        # again in the same transaction would skip a Claim Number.
        retries={"mode": "standard", "total_max_attempts": 1},
    )
    return DataApi(
        client=session.client("rds-data", config=config),
        cluster_arn=address.cluster_arn,
        secret_arn=address.secret_arn,
        database=address.name,
        limit=asyncio.Semaphore(concurrency),
    )
