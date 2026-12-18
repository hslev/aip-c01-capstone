"""Every inline suppression names its rule, says why and expires (#32)."""

import datetime as dt

from repo_checks.repo import repo_root
from repo_checks.suppression_guard import suppression_violations


def test_every_suppression_in_the_repo_names_a_rule_a_reason_and_a_future_expiry() -> (
    None
):
    """A clean repo has no reasonless, ruleless or expired suppressions."""
    today = dt.datetime.now(tz=dt.UTC).date()

    assert suppression_violations(repo_root(), today=today) == []
