"""The load's own SQL, run on the committed sample of real FEMA rows."""

from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from hashlib import md5
from typing import TYPE_CHECKING, cast

import boto3
import duckdb
import pytest

from portfolio_analytics.adapters import (
    AthenaNfipLossRecords,
    AthenaQueries,
    S3SnapshotArchive,
)
from portfolio_analytics.application import (
    CheckNfipHistory,
    LoadNfipHistory,
    LoadNfipHistoryCommand,
    LossRecordTableMissingError,
    PinnedRefresh,
    TotalsDifferError,
)
from portfolio_analytics_admin.parquet import SAMPLE_ROWS, read_totals
from portfolio_analytics_admin.settings import Settings

from .athena_on_duckdb import AthenaOnDuckDb

if TYPE_CHECKING:
    from pathlib import Path

    from types_boto3_athena import AthenaClient
    from types_boto3_glue import GlueClient

SAMPLE = Settings().sample
BUCKET = "capstone-dev-portfolio-lake"
REFRESHED_ON = date(2026, 11, 16)
FEMA_COLUMNS = 84
# OpenFEMA's terms and conditions ask for this wording.
DISCLAIMER = (
    "This product uses the Federal Emergency Management Agency's OpenFEMA API, but is "
    "not endorsed by FEMA. The Federal Government or FEMA cannot vouch for the data or "
    "analyses derived from these data after the data have been retrieved from the "
    "Agency's website(s)."
)


@dataclass(kw_only=True)
class Lake:
    """The load wired to DuckDB for SQL and moto for everything else."""

    athena: AthenaOnDuckDb
    glue: GlueClient
    table: AthenaNfipLossRecords
    load: LoadNfipHistory

    def comment(self, database: str, table: str) -> str:
        """Return the table's comment, which must be the same in both places."""
        found = self.glue.get_table(DatabaseName=database, Name=table)["Table"]
        assert found.get("Description") == found.get("Parameters", {}).get("comment")
        return found.get("Description", "")


@pytest.fixture
def lake(moto: str, tmp_path: Path) -> Lake:  # noqa: ARG001 -- points boto3 at moto (expires 2027-12-31)
    """An applied stack: an empty lake bucket and the two databases."""
    session = boto3.session.Session()
    s3, glue = session.client("s3"), session.client("glue")
    s3.create_bucket(Bucket=BUCKET)
    athena = AthenaOnDuckDb(s3=s3, glue=glue, folder=tmp_path)
    table = AthenaNfipLossRecords(
        athena=AthenaQueries(
            client=cast("AthenaClient", athena), workgroup="portfolio", poll_every_s=0
        ),
        glue=glue,
        bucket=BUCKET,
    )
    return Lake(
        athena=athena,
        glue=glue,
        table=table,
        load=LoadNfipHistory(
            snapshots=S3SnapshotArchive(client=s3, bucket=BUCKET),
            loss_records=table,
            check=CheckNfipHistory(loss_records=table),
        ),
    )


def _sample(file: Path = SAMPLE) -> LoadNfipHistoryCommand:
    return LoadNfipHistoryCommand(
        refresh=PinnedRefresh(
            file=file,
            refreshed_on=REFRESHED_ON,
            md5=md5(file.read_bytes(), usedforsecurity=False).hexdigest(),
        ),
        expected=read_totals(file),
    )


async def test_the_sample_loads_and_every_total_matches(lake: Lake) -> None:
    """The whole load works offline: archive, raw table, CTAS and the check."""
    result = await lake.load(_sample())

    assert lake.athena.failures == []
    assert result.row_count == SAMPLE_ROWS


async def test_loading_again_replaces_the_table(lake: Lake) -> None:
    """A rerun must neither fail on leftovers nor double the Loss Records."""
    await lake.load(_sample())

    result = await lake.load(_sample())

    assert lake.athena.failures == []
    assert result.row_count == SAMPLE_ROWS


async def test_the_table_has_every_fema_column_with_only_the_needed_casts(
    lake: Lake,
) -> None:
    """Dropping or reinterpreting a column would misrepresent FEMA's data."""
    await lake.load(_sample())

    published = duckdb.read_parquet(str(SAMPLE))
    loaded = lake.athena.db.table("portfolio.nfip_loss_records")
    needed = {"SMALLINT": "INTEGER", "TIMESTAMP WITH TIME ZONE": "TIMESTAMP"}
    assert len(loaded.columns) == FEMA_COLUMNS
    assert loaded.columns == [name.lower() for name in published.columns]
    assert [str(kind) for kind in loaded.types] == [
        needed.get(str(kind), str(kind)) for kind in published.types
    ]


async def test_every_value_is_the_one_fema_published(lake: Lake) -> None:
    """Totals can't see a changed text or date, so compare the rows themselves."""
    await lake.load(_sample())

    db = lake.athena.db
    db.execute("SET TimeZone = 'UTC'")
    published = db.read_parquet(str(SAMPLE))
    loaded = db.table("portfolio.nfip_loss_records")
    assert published.except_(loaded).fetchall() == []


async def test_the_table_is_partitioned_by_year_of_loss(lake: Lake) -> None:
    """Most questions name a year, and 49 partitions stay under CTAS's limit."""
    await lake.load(_sample())

    found = lake.glue.get_table(DatabaseName="portfolio", Name="nfip_loss_records")
    assert found["Table"].get("Parameters", {})["partitioning"] == "ARRAY['yearofloss']"


async def test_both_tables_carry_femas_attribution(lake: Lake) -> None:
    """FEMA's terms want it next to every copy, and changed data called derived."""
    await lake.load(_sample())

    assert lake.comment("portfolio", "nfip_loss_records") == (
        "Derived from OpenFEMA NFIP Redacted Claims v3 (refresh 2026-11-16). "
        + DISCLAIMER
    )
    assert lake.comment("portfolio_raw", "nfip_claims_v3").endswith(DISCLAIMER)


async def test_adding_the_comment_keeps_the_tables_iceberg_metadata(
    lake: Lake,
) -> None:
    """Glue replaces the whole entry; losing these would break the table."""
    await lake.load(_sample())

    found = lake.glue.get_table(DatabaseName="portfolio", Name="nfip_loss_records")
    assert found["Table"].get("Parameters", {})["table_type"] == "ICEBERG"
    assert found["Table"].get("TableType") == "EXTERNAL_TABLE"


async def test_a_cent_of_difference_fails_the_load(lake: Lake) -> None:
    """Misread decimals are the risk the pinned sums are there to catch."""
    command = _sample()
    paid = "amountpaidonbuildingclaim"
    sums = dict(command.expected.decimal_sums)
    sums[paid] += Decimal("0.01")

    with pytest.raises(TotalsDifferError, match=f"sum of {paid}"):
        await lake.load(
            replace(command, expected=replace(command.expected, decimal_sums=sums))
        )


async def test_totals_before_any_load_say_the_table_is_missing(lake: Lake) -> None:
    """A check against a fresh stack should name the missing table."""
    with pytest.raises(LossRecordTableMissingError, match="nfip_loss_records"):
        await lake.table.totals()
