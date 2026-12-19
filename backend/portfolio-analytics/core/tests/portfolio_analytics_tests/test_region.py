"""Region: reading a US state code typed by a user."""

import pytest

from portfolio_analytics.application import ReadRegion, RegionInput
from portfolio_analytics.domain import InvalidInput, Region


async def test_region_typed_in_lower_case_with_spaces_is_read() -> None:
    """Staff type codes loosely; the Region is still the canonical one."""
    result = await ReadRegion()(RegionInput(raw="  tx "))

    assert result.region == Region(code="TX")


@pytest.mark.parametrize("raw", ["", "T", "TEX", "T1"])
async def test_region_that_is_not_a_state_code_is_rejected(raw: str) -> None:
    """Bad input surfaces as InvalidInput, which the API maps to 422."""
    with pytest.raises(InvalidInput, match="two-letter state code"):
        await ReadRegion()(RegionInput(raw=raw))
