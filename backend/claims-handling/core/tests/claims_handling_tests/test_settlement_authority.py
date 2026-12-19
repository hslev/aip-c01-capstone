"""Settlement authority: when a settlement needs supervisor approval."""

import pytest

from claims_handling.application import (
    CheckSettlementAuthority,
    SettlementAuthorityCheck,
)
from claims_handling.domain import InvalidInput, Money


async def test_settlement_above_settlement_authority_needs_supervisor_approval() -> (
    None
):
    """Pins the boundary: a single cent beyond the Adjuster's limit escalates."""
    result = await CheckSettlementAuthority()(
        SettlementAuthorityCheck(
            amount=Money(cents=10_001), settlement_authority=Money(cents=10_000)
        )
    )

    assert result.needs_supervisor_approval is True


async def test_settlement_at_settlement_authority_does_not_need_approval() -> None:
    """The limit is inclusive, so the Adjuster settles it alone."""
    result = await CheckSettlementAuthority()(
        SettlementAuthorityCheck(
            amount=Money(cents=10_000), settlement_authority=Money(cents=10_000)
        )
    )

    assert result.needs_supervisor_approval is False


def test_money_cannot_be_negative() -> None:
    """A negative amount is caller error, so it lands in the InvalidInput category."""
    with pytest.raises(InvalidInput, match="negative"):
        Money(cents=-1)
