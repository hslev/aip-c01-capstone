"""Drawing the anchors from an NFIP file."""

from collections import Counter
from datetime import date
from typing import TYPE_CHECKING

import duckdb
import pytest

from claimgen import NotEnoughAnchorsError, sample_anchors

if TYPE_CHECKING:
    from pathlib import Path

# A draw takes 0.04 s alone, but opens DuckDB anew: on a CI runner that tests every
# package at once, two of them ran out of the 1 s that a unit test has.
pytestmark = pytest.mark.timeout(10)

_COLUMNS = """
  i AS id, {state} AS state, '7' || lpad((i % 10000)::VARCHAR, 4, '0') AS reportedZipCode,
  {lost} AS dateOfLoss, {cause} AS causeOfDamage, 11::SMALLINT AS occupancyType,
  true AS primaryResidenceIndicator, false AS rentalPropertyIndicator,
  250000 AS totalBuildingInsuranceCoverage, 100000 AS totalContentsInsuranceCoverage,
  {deductible} AS buildingDeductibleCode, '1' AS contentsDeductibleCode,
  {damage} AS buildingDamageAmount, 20000 AS contentsDamageAmount,
  TIMESTAMPTZ '2026-11-16 00:00:00+00' AS asOfDate
"""  # noqa: E501 -- one column list, clearer unbroken (expires 2027-12-31)


def _rows(count: int, start: int, **changes: str) -> str:
    values = {
        "state": "'FL'",
        "lost": "DATE '2024-09-26'",
        "cause": "'1'",
        "deductible": "'F'",
        "damage": "50000",
        **changes,
    }
    columns = _COLUMNS.format(**values)
    return f"SELECT {columns} FROM range({start}, {start + count}) t(i)"  # noqa: S608 -- literals of this test (expires 2027-12-31)


def _nfip_file(path: Path, *selects: str) -> Path:
    duckdb.connect().sql(" UNION ALL ".join(selects)).write_parquet(str(path))
    return path


def _small_file(tmp_path: Path) -> Path:
    """Write just enough losses for a draw, so that a draw stays cheap."""
    return _nfip_file(
        tmp_path / "n.parquet",
        _rows(100, 0),
        _rows(9, 500, state="'DC'"),
        _rows(9, 600, state="'PR'"),
    )


def test_the_sample_is_the_same_for_a_seed(tmp_path: Path) -> None:
    """A second developer has to get the same anchors from the same refresh."""
    file = _small_file(tmp_path)

    first, again = (sample_anchors(file, seed=7) for _ in range(2))

    assert first == again
    assert first.refreshed_on == date(2026, 11, 16)


def test_the_sample_differs_between_seeds(tmp_path: Path) -> None:
    """A new seed is how one asks for other losses from the same refresh."""
    file = _small_file(tmp_path)

    first, other = (sample_anchors(file, seed=s) for s in (7, 8))

    assert first.anchors != other.anchors
    assert (first.seed, other.seed) == (7, 8)


def test_states_are_drawn_by_their_share_with_dc_and_puerto_rico_always_in(
    tmp_path: Path,
) -> None:
    """Three of four losses are in Florida here; the two small places still count."""
    file = _nfip_file(
        tmp_path / "n.parquet",
        _rows(3000, 0),
        _rows(1000, 3000, state="'LA'"),
        _rows(2, 5000, state="'DC'"),
        _rows(2, 6000, state="'PR'"),
    )

    states = Counter(anchor.state for anchor in sample_anchors(file, seed=1).anchors)

    assert states == {"FL": 24, "LA": 8, "DC": 1, "PR": 1}


def test_records_the_form_cannot_show_are_left_out(tmp_path: Path) -> None:
    """Each group below lacks something a field needs, or is too old."""
    file = _nfip_file(
        tmp_path / "n.parquet",
        _rows(40, 0),
        _rows(5, 1000, state="'DC'"),
        _rows(5, 2000, state="'PR'"),
        _rows(900, 3000, state="'UN'"),
        _rows(900, 4000, lost="DATE '2021-03-31'"),
        _rows(900, 5000, cause="'B'"),
        _rows(900, 6000, deductible="NULL"),
        _rows(900, 7000, damage="1000"),
    )

    usable = {str(i) for i in (*range(40), *range(1000, 1005), *range(2000, 2005))}
    assert {a.id for a in sample_anchors(file, seed=1).anchors} <= usable


def test_a_file_with_too_few_losses_is_refused(tmp_path: Path) -> None:
    """Better no anchors than a golden set with cases left out."""
    file = _nfip_file(tmp_path / "n.parquet", _rows(10, 0))

    with pytest.raises(NotEnoughAnchorsError):
        sample_anchors(file, seed=1)
