"""Settlement authority: when a settlement needs supervisor approval."""

import pytest

from claims_handling.application import needs_supervisor_approval
from claims_handling.domain import Money


def test_settlement_above_settlement_authority_needs_supervisor_approval() -> None:
    """One cent over the authority needs a supervisor."""
    assert needs_supervisor_approval(Money(10_001), Money(10_000)) is True


def test_settlement_at_settlement_authority_does_not_need_approval() -> None:
    """Exactly at the authority is within the adjuster's own limit."""
    assert needs_supervisor_approval(Money(10_000), Money(10_000)) is False


def test_money_cannot_be_negative() -> None:
    """Money is never below zero."""
    with pytest.raises(ValueError, match="negative"):
        Money(-1)
