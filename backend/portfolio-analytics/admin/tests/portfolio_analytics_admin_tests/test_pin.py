"""The committed pin is the refresh that was researched and decided on."""

from datetime import UTC, date, datetime

import pytest

from portfolio_analytics_admin.parquet import read_totals
from portfolio_analytics_admin.pin import NfipPin
from portfolio_analytics_admin.settings import Settings


def test_the_pin_is_the_refresh_of_november_2026() -> None:
    """These facts come from the research (#94), not from our own reader."""
    pin = NfipPin.read(Settings().pin_file)

    assert pin.refreshed_on == date(2026, 11, 16)
    assert pin.md5 == "baa19818ed64cdf2034fb7ae0c441876"
    # From the Git LFS pointer that named the file until #116 took it out.
    assert pin.sha256 == (
        "96a3e607e9d649811c7a863715af76a72bdb456c0372a9fa138be0d6cba6f43e"
    )
    assert (pin.size_bytes, pin.totals.row_count) == (107_977_813, 2_731_064)
    assert pin.totals.as_of_min == pin.totals.as_of_max
    assert pin.totals.as_of_max == datetime(2026, 11, 16, tzinfo=UTC)


def test_the_pinned_years_add_up_to_every_loss_record() -> None:
    """A year missing from the pin would let the load lose it unnoticed."""
    totals = NfipPin.read(Settings().pin_file).totals

    assert (min(totals.rows_by_year), max(totals.rows_by_year)) == (1978, 2026)
    assert sum(totals.rows_by_year.values()) == totals.row_count


# DuckDB's first query takes more than 1 s when every package's tests run at once.
@pytest.mark.timeout(30)
def test_the_pin_sums_every_decimal_column_of_the_sample() -> None:
    """The sample has FEMA's schema, so this catches a pin with a column missing."""
    settings = Settings()

    pinned = NfipPin.read(settings.pin_file).totals.decimal_sums
    assert pinned.keys() == read_totals(settings.sample).decimal_sums.keys()
