"""Anchors: the real losses the synthetic Proofs of Loss follow.

Dates, places, coverage and damage come from NFIP records, so the documents are as
spread out as real claims are. The records are drawn once and committed; only a new
draw needs FEMA's file.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING, Self, override

import duckdb
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

if TYPE_CHECKING:
    from pathlib import Path

    from duckdb import DuckDBPyRelation

# Two of the 36 cases repeat another case's loss, so 34 are enough.
ANCHOR_COUNT = 34
# Each gets one anchor: a district and a territory are Regions too, but too small
# to be drawn by their share.
_ALWAYS_IN = ("DC", "PR")
# The form's current edition is of March 2021. The codes are those the form has an
# option for; a claim that stays under the deductible would be a page of zeros.
_USABLE = """
  dateOfLoss >= DATE '2021-04-01'
  AND state <> 'UN'
  AND reportedZipCode IS NOT NULL
  AND causeOfDamage IN ('1', '2', '3', 'A', '4', '7', '8', '9')
  AND occupancyType IN (1, 11, 2, 12, 3, 13, 15, 16, 4, 6, 18, 19)
  AND primaryResidenceIndicator IS NOT NULL
  AND rentalPropertyIndicator IS NOT NULL
  AND totalBuildingInsuranceCoverage > 0
  AND totalContentsInsuranceCoverage > 0
"""
DEDUCTIBLES = {
    "0": 500,
    "1": 1000,
    "2": 2000,
    "3": 3000,
    "4": 4000,
    "5": 5000,
    "9": 750,
    "A": 10000,
    "B": 15000,
    "C": 20000,
    "D": 25000,
    "E": 50000,
    "F": 1250,
    "G": 1500,
    "H": 200,
}


class Anchor(BaseModel):
    """The columns of one NFIP record that a Proof of Loss needs, as FEMA names them."""

    model_config = ConfigDict(
        frozen=True, extra="forbid", alias_generator=to_camel, validate_by_name=True
    )

    id: str
    state: str
    reported_zip_code: str
    date_of_loss: date
    cause_of_damage: str
    occupancy_type: int
    primary_residence_indicator: bool
    rental_property_indicator: bool
    # Whole dollars, and codes for deductibles.
    total_building_insurance_coverage: int
    total_contents_insurance_coverage: int
    building_deductible_code: str
    contents_deductible_code: str
    building_damage_amount: int
    contents_damage_amount: int


_COLUMNS = tuple(field.alias or name for name, field in Anchor.model_fields.items())


class Anchors(BaseModel):
    """One draw: the records, and what they were drawn from."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    # Of FEMA's file.
    refreshed_on: date
    seed: int
    # In the order the cases take them.
    anchors: tuple[Anchor, ...]

    @classmethod
    def load(cls, golden: Path) -> Self:
        """Read the committed draw of a golden set."""
        return cls.model_validate_json((golden / "anchors.json").read_bytes())

    def save(self, golden: Path) -> None:
        """Make this draw the golden set's own."""
        text = self.model_dump_json(indent=2, by_alias=True) + "\n"
        (golden / "anchors.json").write_text(text)


@dataclass(kw_only=True)
class NotEnoughAnchorsError(ValueError):
    """The file has too few losses that fit the form."""

    found: int

    @override
    def __str__(self) -> str:
        return f"only {self.found} of {ANCHOR_COUNT} anchors found in the NFIP file"


def sample_anchors(file: Path, seed: int) -> Anchors:
    """Draw anchors from FEMA's file, by each state's share of the losses.

    The order is a hash of seed and record id. Unlike DuckDB's own REPEATABLE
    sampling it doesn't depend on the number of threads or on DuckDB's version.

    Raises:
        NotEnoughAnchorsError: too few records fit, or none of DC or Puerto Rico.
    """
    with duckdb.connect() as db:
        claims = db.read_parquet(str(file))
        ((epoch_us,),) = claims.aggregate("epoch_us(max(asOfDate))").fetchall()
        usable = claims.filter(_USABLE).filter(
            " AND ".join(
                f"{part}DamageAmount > {_deductible_sql(f'{part}DeductibleCode')}"
                for part in ("building", "contents")
            )
        )
        shares = dict(usable.aggregate("state, count(*)", "state").fetchall())
        anchors = [
            anchor
            for state, count in _allocation(shares).items()
            for anchor in _draw(usable, state, count, seed)
        ]
    if len(anchors) != ANCHOR_COUNT:
        raise NotEnoughAnchorsError(found=len(anchors))
    # A stable mix of states, not one state after the other.
    anchors.sort(key=lambda pair: pair[0])
    return Anchors(
        refreshed_on=datetime.fromtimestamp(epoch_us / 1_000_000, UTC).date(),
        seed=seed,
        anchors=tuple(anchor for _, anchor in anchors),
    )


def _deductible_sql(column: str) -> str:
    cases = " ".join(f"WHEN '{code}' THEN {usd}" for code, usd in DEDUCTIBLES.items())
    # An unknown code gives NULL, which no comparison accepts.
    return f"(CASE {column} {cases} END)"


def _allocation(shares: dict[str, int]) -> dict[str, int]:
    """How many anchors each state gives: largest remainder, plus the fixed ones."""
    fixed = {state: 1 for state in _ALWAYS_IN if state in shares}
    others = {state: n for state, n in shares.items() if state not in _ALWAYS_IN}
    seats, total = ANCHOR_COUNT - len(_ALWAYS_IN), sum(others.values())
    counts = {state: n * seats // total for state, n in others.items()}
    left = seats - sum(counts.values())
    by_remainder = sorted(others, key=lambda s: (-(others[s] * seats % total), s))
    for state in by_remainder[:left]:
        counts[state] += 1
    return fixed | {state: n for state, n in counts.items() if n}


def _draw(
    usable: DuckDBPyRelation, state: str, count: int, seed: int
) -> list[tuple[str, Anchor]]:
    place = f"md5('{seed}:' || id::VARCHAR)"
    columns = ", ".join(
        "id::VARCHAR AS id" if name == "id" else name for name in _COLUMNS
    )
    rows = (
        usable.filter(f"state = '{state}'")
        .project(f"{place} AS place, {columns}")
        .order("place")
        .limit(count)
        .fetchall()
    )
    return [
        (row[0], Anchor.model_validate(dict(zip(_COLUMNS, row[1:], strict=True))))
        for row in rows
    ]


__all__ = [
    "ANCHOR_COUNT",
    "DEDUCTIBLES",
    "Anchor",
    "Anchors",
    "NotEnoughAnchorsError",
    "sample_anchors",
]
