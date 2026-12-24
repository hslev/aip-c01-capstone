"""How every Claims Handling Lambda reaches the database."""

import asyncio

import boto3
from botocore.config import Config

from capstone_platform.data_api import DataApi


def connect(
    *,
    cluster_arn: str,
    secret_arn: str,
    database: str,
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
        client=boto3.session.Session().client("rds-data", config=config),
        cluster_arn=cluster_arn,
        secret_arn=secret_arn,
        database=database,
        limit=asyncio.Semaphore(concurrency),
    )
