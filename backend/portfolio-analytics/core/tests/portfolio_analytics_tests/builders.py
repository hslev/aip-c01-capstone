"""Test data builders: valid defaults, overridden by keyword."""

from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING

from portfolio_analytics.application import (
    LossRecordTotals,
    PinnedRefresh,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

AS_OF = datetime(2026, 11, 16, tzinfo=UTC)


def totals(
    *,
    row_count: int = 3,
    as_of_min: datetime | None = AS_OF,
    as_of_max: datetime | None = AS_OF,
    rows_by_year: Mapping[int, int] | None = None,
    decimal_sums: Mapping[str, Decimal] | None = None,
) -> LossRecordTotals:
    """Totals of three Loss Records over two years."""
    return LossRecordTotals(
        row_count=row_count,
        as_of_min=as_of_min,
        as_of_max=as_of_max,
        rows_by_year={2005: 2, 2012: 1} if rows_by_year is None else rows_by_year,
        decimal_sums={"amountpaidonbuildingclaim": Decimal("1500.25")}
        if decimal_sums is None
        else decimal_sums,
    )


def refresh(
    *,
    file: Path = Path("NfipClaimsV3.parquet"),
    refreshed_on: date = date(2026, 11, 16),
    md5: str = "900150983cd24fb0d6963f7d28e17f72",
) -> PinnedRefresh:
    """A pinned refresh; the default MD5 is that of the bytes ``abc``."""
    return PinnedRefresh(file=file, refreshed_on=refreshed_on, md5=md5)
