"""The values a Claim is described by: Claim Number, policy number and Region."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from claims_handling.domain import (
    REGION_CODES,
    ClaimNumber,
    MalformedClaimNumberError,
    PolicyNumber,
    Region,
)


@given(year=st.integers(2020, 9999), sequence=st.integers(1, 999_999))
def test_claim_number_survives_being_written_down(year: int, sequence: int) -> None:
    """The database stores the text, so reading it back must give the same number."""
    number = ClaimNumber(year=year, sequence=sequence)

    assert ClaimNumber.parse(str(number)) == number


@pytest.mark.parametrize("text", ["CLM-2026-1", "CLM-2026-0000001", "CLM-2026-000000"])
def test_text_that_is_no_claim_number_is_refused(text: str) -> None:
    """Six digits always: anything else would sort and read wrongly."""
    with pytest.raises(MalformedClaimNumberError, match="CLM-YYYY-NNNNNN"):
        ClaimNumber.parse(text)


@given(
    letters=st.text("ABCXYZ", min_size=2, max_size=2),
    digits=st.text("0123456789", min_size=8, max_size=8),
    separators=st.lists(st.sampled_from(["", " ", "-", " - "]), min_size=9),
)
def test_policy_number_reads_the_same_however_it_is_spaced(
    letters: str, digits: str, separators: list[str]
) -> None:
    """Otherwise one policy written two ways would hide a Likely Duplicate."""
    canonical = letters + digits
    typed = "".join(
        char + gap
        for char, gap in zip(canonical.lower(), [*separators, ""], strict=False)
    )

    assert PolicyNumber.parse(typed + canonical[len(separators) + 1 :]) == PolicyNumber(
        value=canonical
    )


def test_every_state_dc_and_territory_is_a_region() -> None:
    """Flood policies are sold in all of them: 50 states, DC and 5 territories."""
    assert len(REGION_CODES) == 50 + 1 + 5
    assert str(Region.parse(" pr ")) == "PR"
