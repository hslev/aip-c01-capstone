"""The helper and the runner against a real Postgres behind Floci's Data API."""

import asyncio
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any
from uuid import UUID

import boto3
import pytest

from capstone_platform.data_api import (
    DataApi,
    Json,
    StatementFailedError,
    UniqueViolationError,
)
from capstone_platform.migrations import Migration, apply_migrations

if TYPE_CHECKING:
    from conftest import AuroraDatabase

pytestmark = pytest.mark.integration

MIGRATIONS_TABLE = (
    "CREATE TABLE schema_migrations"
    " (version text PRIMARY KEY, checksum text, applied_at timestamptz)"
)


@pytest.fixture
def database(aurora_database: AuroraDatabase) -> DataApi:
    """A client for this test's own empty database."""
    return DataApi(
        client=boto3.session.Session().client("rds-data"),
        cluster_arn=aurora_database.cluster_arn,
        secret_arn=aurora_database.secret_arn,
        database=aurora_database.name,
        limit=asyncio.Semaphore(4),
    )


async def test_values_survive_a_round_trip_through_postgres(database: DataApi) -> None:
    """Pins the type hints and the parsing against each other, for every type."""
    columns = {
        "id": ("uuid", UUID("0190163d-8694-739b-aea5-966c26f8ad91")),
        "day": ("date", date(2025, 9, 28)),
        "at": ("timestamptz", datetime(2026, 1, 2, 3, 4, 5, 120000, tzinfo=UTC)),
        "score": ("numeric(4,3)", Decimal("0.987")),
        "boxes": ("jsonb", [{"page": 1}]),
        "n": ("bigint", 7),
        "flag": ("boolean", True),
        "note": ("text", None),
    }
    spec = ", ".join(f"{name} {kind}" for name, (kind, _) in columns.items())
    await database.execute(f"CREATE TABLE t ({spec})")
    values: dict[str, Any] = {name: value for name, (_, value) in columns.items()}

    await database.execute(
        f"INSERT INTO t VALUES ({', '.join(f':{name}' for name in columns)})",  # noqa: S608 -- names from this test (expires 2027-12-31)
        values | {"boxes": Json(value=values["boxes"])},
    )

    assert await database.execute("SELECT * FROM t") == [values]


async def test_a_repeated_key_is_told_apart_from_other_refusals(
    database: DataApi,
) -> None:
    """Adapters turn the first into a Conflict; the second is a bug."""
    await database.execute("CREATE TABLE t (id int PRIMARY KEY)")
    await database.execute("INSERT INTO t VALUES (1)")

    with pytest.raises(UniqueViolationError):
        await database.execute("INSERT INTO t VALUES (1)")
    with pytest.raises(StatementFailedError):
        await database.execute("SELECT missing FROM t")


async def test_concurrent_runners_apply_each_migration_once(database: DataApi) -> None:
    """Two applies can overlap, and a second CREATE TABLE would fail."""
    migrations = [
        Migration(name="1", checksum="a", statements=(MIGRATIONS_TABLE,)),
        Migration(name="2", checksum="b", statements=("CREATE TABLE t (id int)",)),
    ]

    async def run() -> list[str]:
        return await apply_migrations(
            database, migrations, now=lambda: datetime(2026, 1, 2, tzinfo=UTC)
        )

    async with asyncio.TaskGroup() as tg:
        runs = [tg.create_task(run()) for _ in range(2)]

    assert sorted(name for r in runs for name in r.result()) == ["1", "2"]
    assert await run() == []


async def test_a_failing_migration_leaves_no_trace(database: DataApi) -> None:
    """DDL is transactional in Postgres, so a retry starts from a clean file."""
    broken = Migration(
        name="1",
        checksum="a",
        statements=(MIGRATIONS_TABLE, "CREATE TABLE t (id no_such_type)"),
    )

    with pytest.raises(StatementFailedError):
        await apply_migrations(
            database, [broken], now=lambda: datetime(2026, 1, 2, tzinfo=UTC)
        )

    (row,) = await database.execute(
        "SELECT to_regclass('schema_migrations') IS NULL AS gone"
    )
    assert row["gone"] is True
