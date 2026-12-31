"""The figures and clauses the calculation uses, against the Policy's own text."""

import pytest

from claims_handling.adapters.policy import PackedPolicyText
from claims_handling.application.ports import UnknownClauseError
from claims_handling.domain import PayoutRule


# By name: two rules with the same clause and words would be one member otherwise.
@pytest.mark.parametrize("name", list(PayoutRule.__members__))
def test_the_policy_says_what_a_payout_rule_calculates_with(name: str) -> None:
    """A new edition, or a typo in a figure, would otherwise pay the wrong amount."""
    rule = PayoutRule[name]
    try:
        text = PackedPolicyText().clause(rule.clause).text
    except UnknownClauseError:
        pytest.fail(f"{name}: the Policy has no clause {rule.clause}")

    assert rule.words in text, f"{name}: {rule.clause} doesn't say {rule.words!r}"
