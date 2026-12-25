"""Read FEMA's Parquet file with DuckDB: its totals, and a small sample.

This is the independent half of the load's check. The columns come from the
file's own schema, never from the load's SQL, so a decimal column the SQL
forgets shows up as a difference.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, override

import duckdb

from portfolio_analytics.application import InvalidInput, LossRecordTotals

if TYPE_CHECKING:
    from pathlib import Path

SAMPLE_ROWS = 1000


@dataclass(kw_only=True)
class NotAnNfipFileError(InvalidInput):
    """The file can't be read as FEMA's NFIP claims export."""

    file: Path

    @override
    def __str__(self) -> str:
        """Name the file."""
        return f"{self.file} isn't a complete NFIP claims Parquet file"


def read_totals(file: Path) -> LossRecordTotals:
    """Add up the whole file.

    Raises:
        NotAnNfipFileError: it isn't Parquet, or lacks FEMA's columns or any rows.
    """
    try:
        with duckdb.connect() as db:
            claims = db.read_parquet(str(file))
            decimals = [
                name
                for name, kind in zip(claims.columns, claims.types, strict=True)
                if str(kind).startswith("DECIMAL")
            ]
            # epoch_us: DuckDB needs pytz to return a timestamp with a zone.
            row_count, first, last, *sums = claims.aggregate(
                "count(*), epoch_us(min(asOfDate)), epoch_us(max(asOfDate)), "
                + ", ".join(f'coalesce(sum("{name}"), 0)' for name in decimals)
            ).fetchall()[0]
            rows_by_year = dict(
                claims.aggregate("yearOfLoss, count(*)", "yearOfLoss")
                .order("yearOfLoss")
                .fetchall()
            )
    except duckdb.Error as exc:
        raise NotAnNfipFileError(file=file) from exc
    if not row_count:
        raise NotAnNfipFileError(file=file)
    return LossRecordTotals(
        row_count=row_count,
        as_of_min=_utc(first),
        as_of_max=_utc(last),
        rows_by_year=rows_by_year,
        decimal_sums={
            name.lower(): total for name, total in zip(decimals, sums, strict=True)
        },
    )


def write_sample(file: Path, target: Path) -> None:
    """Write the test sample: 1,000 whole rows, always the same ones.

    Ordering by a hash of the ID spreads the rows over years and states. Every
    column, type and value stays as FEMA published it.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        with duckdb.connect() as db:
            db.read_parquet(str(file)).order("md5(id::VARCHAR)").limit(
                SAMPLE_ROWS
            ).write_parquet(str(target), compression="zstd")
    except duckdb.Error as exc:
        raise NotAnNfipFileError(file=file) from exc


def _utc(epoch_us: int) -> datetime:
    return datetime.fromtimestamp(epoch_us / 1_000_000, UTC)


__all__ = ["SAMPLE_ROWS", "NotAnNfipFileError", "read_totals", "write_sample"]
