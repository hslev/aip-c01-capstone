"""The committed pin: which NFIP refresh we use and what it must add up to."""

from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING, Annotated, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, HttpUrl, PositiveInt

from portfolio_analytics.application import LossRecordTotals

if TYPE_CHECKING:
    from pathlib import Path


class PinnedTotals(BaseModel):
    """``LossRecordTotals`` as JSON; decimals are strings, so they stay exact."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    row_count: PositiveInt
    as_of_min: AwareDatetime
    as_of_max: AwareDatetime
    rows_by_year: dict[int, PositiveInt]
    decimal_sums: dict[str, Decimal]


class NfipPin(BaseModel):
    """One refresh of FEMA's file. Only ``bump`` writes it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    url: HttpUrl
    refreshed_on: date
    # What every copy is verified against.
    sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    # S3's ETag of the snapshot, which `load` compares.
    md5: Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
    size_bytes: PositiveInt
    totals: PinnedTotals

    @classmethod
    def read(cls, path: Path) -> Self:
        """Read the committed pin."""
        return cls.model_validate_json(path.read_bytes())

    def write(self, path: Path) -> None:
        """Replace the committed pin."""
        path.write_text(self.model_dump_json(indent=2) + "\n", encoding="utf-8")

    def expected(self) -> LossRecordTotals:
        """What a load of this refresh must add up to."""
        return LossRecordTotals(**self.totals.model_dump())


__all__ = ["NfipPin", "PinnedTotals"]
