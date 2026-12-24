"""The deployed table still holds exactly the pinned refresh, with its comment.

Needs the applied `portfolio-analytics` stack, a finished `mise run nfip:load`
and credentials that may query the `portfolio` workgroup. Read-only; one full
scan of the summed columns, well under a cent.
"""

import boto3
import pytest

from portfolio_analytics.application import CheckNfipHistoryCommand
from portfolio_analytics_admin.compose import compose
from portfolio_analytics_admin.pin import NfipPin
from portfolio_analytics_admin.settings import Settings

pytestmark = pytest.mark.cloud

FEMA_COLUMNS = 84


async def test_the_deployed_table_matches_the_pin() -> None:
    """Only real Athena shows how it reads FEMA's decimals and UTC dates."""
    settings = Settings()
    pin = NfipPin.read(settings.pin_file)

    result = await compose(settings).check(
        CheckNfipHistoryCommand(expected=pin.expected())
    )

    assert result.row_count == pin.totals.row_count


def test_the_deployed_table_shows_its_origin() -> None:
    """Whoever finds the table in the catalog must see FEMA's disclaimer."""
    settings = Settings()
    pin = NfipPin.read(settings.pin_file)
    glue = boto3.session.Session(region_name=settings.region).client("glue")

    table = glue.get_table(DatabaseName="portfolio", Name="nfip_loss_records")["Table"]

    comment = table.get("Description", "")
    assert comment.startswith(
        f"Derived from OpenFEMA NFIP Redacted Claims v3 (refresh {pin.refreshed_on})"
    )
    assert "not endorsed by FEMA" in comment
    columns = table.get("StorageDescriptor", {}).get("Columns", [])
    assert len(columns) == FEMA_COLUMNS
