"""The Policy search suite's way into dev, before a whole Eval Run is paid for (#173).

Run it with `mise run //backend/tooling/evals:test:cloud`, after a deploy, as the SSO
admin or the CI test role. It searches once, for a fraction of a cent, and touches no
Claim. CI doesn't run it.
"""

import pytest

from evals.policy_search.deployed import DeployedSearch
from evals.policy_search.questions import load_questions

pytestmark = pytest.mark.cloud


def test_this_checkout_can_search_as_the_deployed_function() -> None:
    """The role's trust policy, its rights and the published settings all fit."""
    (found,) = DeployedSearch("dev").search([load_questions().questions[0].question])

    assert found.failed is None
    assert found.passages
