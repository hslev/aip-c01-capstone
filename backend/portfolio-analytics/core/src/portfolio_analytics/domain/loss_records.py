"""Loss Records: the totals that prove a load copied every one of them."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping
    from datetime import datetime
    from decimal import Decimal


@dataclass(frozen=True, slots=True, kw_only=True)
class LossRecordTotals:
    """What a set of Loss Records adds up to.

    Two sets with equal totals are taken to hold the same records: a dropped or
    doubled row changes the counts, and a misread decimal changes a sum. The
    as-of dates are None for an empty set.
    """

    row_count: int
    as_of_min: datetime | None
    as_of_max: datetime | None
    rows_by_year: Mapping[int, int]
    # Exact sum per decimal column, by lower-case column name.
    decimal_sums: Mapping[str, Decimal]

    def differences_from(self, expected: LossRecordTotals) -> tuple[str, ...]:
        """Name every total that isn't exactly the expected one; empty if none."""
        pairs: list[tuple[str, object, object]] = [
            ("row count", expected.row_count, self.row_count),
            ("earliest asofdate", expected.as_of_min, self.as_of_min),
            ("latest asofdate", expected.as_of_max, self.as_of_max),
        ]
        pairs += [
            (
                f"rows in {year}",
                expected.rows_by_year.get(year),
                self.rows_by_year.get(year),
            )
            for year in sorted(expected.rows_by_year.keys() | self.rows_by_year.keys())
        ]
        pairs += [
            (
                f"sum of {name}",
                expected.decimal_sums.get(name),
                self.decimal_sums.get(name),
            )
            for name in sorted(expected.decimal_sums.keys() | self.decimal_sums.keys())
        ]
        return tuple(
            f"{name}: expected {want}, got {got}"
            for name, want, got in pairs
            if want != got
        )


__all__ = ["LossRecordTotals"]
