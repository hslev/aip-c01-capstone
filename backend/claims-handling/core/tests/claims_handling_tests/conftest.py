"""Fixtures shared by the Claims Handling core tests."""

import asyncio
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import boto3
import pytest

from capstone_platform.data_api import DataApi
from capstone_platform.migrations import apply_migrations, load_migrations
from claims_handling.adapters.postgres import MIGRATIONS

if TYPE_CHECKING:
    from conftest import AuroraDatabase


@pytest.fixture
async def claims_database(aurora_database: AuroraDatabase) -> DataApi:
    """This test's own database with every migration applied, as deployed."""
    database = DataApi(
        client=boto3.session.Session().client("rds-data"),
        cluster_arn=aurora_database.cluster_arn,
        secret_arn=aurora_database.secret_arn,
        database=aurora_database.name,
        limit=asyncio.Semaphore(4),
    )
    await apply_migrations(
        database, load_migrations(MIGRATIONS), now=lambda: datetime.now(UTC)
    )
    return database
