"""The Iceberg table of historical NFIP Loss Records, owned here in SQL (#102)."""

import asyncio
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from importlib.resources import files
from string import Template
from typing import TYPE_CHECKING, Any

from botocore.exceptions import BotoCoreError, ClientError

from portfolio_analytics.adapters.aws_errors import error_code, translated
from portfolio_analytics.adapters.s3_snapshots import snapshot_prefix
from portfolio_analytics.application import (
    LossRecordTableMissingError,
    LossRecordTotals,
)

if TYPE_CHECKING:
    from datetime import date

    from types_boto3_glue import GlueClient

    from portfolio_analytics.adapters.athena import AthenaQueries

_RAW = ("portfolio_raw", "nfip_claims_v3")
_LOSS_RECORDS = ("portfolio", "nfip_loss_records")
_SUM_PREFIX = "sum_"
# FEMA's required wording, verbatim; DATA_SOURCES.md carries it too.
_DISCLAIMER = (
    "This product uses the Federal Emergency Management Agency's OpenFEMA API, but is "
    "not endorsed by FEMA. The Federal Government or FEMA cannot vouch for the data or "
    "analyses derived from these data after the data have been retrieved from the "
    "Agency's website(s)."
)
# What UpdateTable accepts back from GetTable; the rest is read-only.
_TABLE_INPUT_KEYS = (
    "Name",
    "Owner",
    "LastAccessTime",
    "LastAnalyzedTime",
    "Retention",
    "StorageDescriptor",
    "PartitionKeys",
    "ViewOriginalText",
    "ViewExpandedText",
    "TableType",
    "Parameters",
)


@dataclass(frozen=True, slots=True, kw_only=True)
class AthenaNfipLossRecords:
    """Implements ``HistoricalLossRecords`` with Athena, and Glue for the comments.

    ``bucket`` is the lake bucket: ``raw/`` holds the snapshots, ``iceberg/`` the
    table's own files.
    """

    athena: AthenaQueries
    glue: GlueClient
    bucket: str

    async def rebuild(self, refreshed_on: date) -> None:
        """Drop both tables and create them again from the archived snapshot."""
        snapshot = f"s3://{self.bucket}/{snapshot_prefix(refreshed_on)}"
        # A new location each time: a CTAS that failed half-way leaves files
        # behind, and Athena refuses to create a table over them.
        location = f"s3://{self.bucket}/iceberg/nfip_loss_records/{uuid.uuid7()}/"
        await self.athena.run(f"DROP TABLE IF EXISTS {'.'.join(_RAW)}")
        await self.athena.run(_sql("create_raw_table", snapshot_location=snapshot))
        await self._comment(
            _RAW,
            f"OpenFEMA NFIP Redacted Claims v3, unchanged (refresh {refreshed_on})",
        )
        await self.athena.run(f"DROP TABLE IF EXISTS {'.'.join(_LOSS_RECORDS)}")
        await self.athena.run(_sql("ctas", table_location=location))
        await self._comment(
            _LOSS_RECORDS,
            f"Derived from OpenFEMA NFIP Redacted Claims v3 (refresh {refreshed_on})",
        )

    async def totals(self) -> LossRecordTotals:
        """Add up the table's per-year totals."""
        await asyncio.to_thread(self._get_table, _LOSS_RECORDS)
        years = await self.athena.query(_sql("totals"))
        return LossRecordTotals(
            row_count=sum(int(year["row_count"] or 0) for year in years),
            as_of_min=min(_utc(years, "as_of_min"), default=None),
            as_of_max=max(_utc(years, "as_of_max"), default=None),
            rows_by_year={
                int(year["yearofloss"] or 0): int(year["row_count"] or 0)
                for year in years
            },
            decimal_sums={
                name.removeprefix(_SUM_PREFIX): sum(
                    (Decimal(year[name] or 0) for year in years), Decimal(0)
                )
                for name in (years[0] if years else {})
                if name.startswith(_SUM_PREFIX)
            },
        )

    async def _comment(self, table: tuple[str, str], source: str) -> None:
        # Through Glue: Athena has no table comment for a CTAS or Iceberg table.
        await asyncio.to_thread(self._set_comment, table, f"{source}. {_DISCLAIMER}")

    def _set_comment(self, table: tuple[str, str], comment: str) -> None:
        current = self._get_table(table)
        table_input: Any = {
            key: current[key] for key in _TABLE_INPUT_KEYS if key in current
        }
        table_input["Description"] = comment
        table_input["Parameters"] = {
            **current.get("Parameters", {}),
            "comment": comment,
        }
        try:
            self.glue.update_table(DatabaseName=table[0], TableInput=table_input)
        except (ClientError, BotoCoreError) as exc:
            raise translated(exc, dependency="glue", operation="UpdateTable") from exc

    def _get_table(self, table: tuple[str, str]) -> dict[str, Any]:
        try:
            found = self.glue.get_table(DatabaseName=table[0], Name=table[1])
        except (ClientError, BotoCoreError) as exc:
            if isinstance(exc, ClientError) and (
                error_code(exc) == "EntityNotFoundException"
            ):
                raise LossRecordTableMissingError(table=".".join(table)) from exc
            raise translated(exc, dependency="glue", operation="GetTable") from exc
        return dict(found["Table"])


def _sql(name: str, **values: str) -> str:
    text = files("portfolio_analytics.adapters").joinpath("sql", f"{name}.sql")
    lines = text.read_text(encoding="utf-8").splitlines()
    # Athena's docs promise nothing about comments in DDL, so ours stay here.
    statement = "\n".join(line for line in lines if not line.startswith("--"))
    return Template(statement).substitute(values)


def _utc(years: list[dict[str, str | None]], column: str) -> list[datetime]:
    """Read a UTC timestamp column, which Athena prints without a zone."""
    return [
        datetime.fromisoformat(value).replace(tzinfo=UTC)
        for year in years
        if (value := year[column]) is not None
    ]


__all__ = ["AthenaNfipLossRecords"]
