"""Region: reading a US state code typed by a user."""

import pytest

from portfolio_analytics.application import region_from_user_input
from portfolio_analytics.domain import Region


def test_region_typed_in_lower_case_with_spaces_is_read() -> None:
    """Case and surrounding spaces don't matter."""
    assert region_from_user_input("  tx ") == Region("TX")


@pytest.mark.parametrize("raw", ["", "T", "TEX", "T1"])
def test_region_that_is_not_a_state_code_is_rejected(raw: str) -> None:
    """Anything but two letters is rejected."""
    with pytest.raises(ValueError, match="two-letter state code"):
        region_from_user_input(raw)
