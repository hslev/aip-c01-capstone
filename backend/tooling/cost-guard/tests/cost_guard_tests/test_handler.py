"""The Lambda handler wires settings to the kill switch (on moto, warm calls too)."""

import json
from typing import TYPE_CHECKING

import boto3
import pytest

from cost_guard.entrypoints import CostGuardHandler, InvalidSettingsError

if TYPE_CHECKING:
    from collections.abc import Iterator

pytestmark = [
    pytest.mark.usefixtures("moto"),
    # Building a botocore IAM client (model + endpoint rules) per test takes
    # seconds under a full parallel `check`; the 5 s moto budget flaked here.
    pytest.mark.timeout(30),
]

_ENV = {
    "COST_GUARD_PROJECT": "capstone",
    "COST_GUARD_EXCLUDED_ROLES": json.dumps(["gha-apply", "cost-guard"]),
}
_BUDGET_ALARM = {
    "Records": [
        {"EventSource": "aws:sns", "Sns": {"Message": "AWS Budget Notification"}}
    ]
}


@pytest.fixture
def handler() -> Iterator[CostGuardHandler]:
    """A handler built the way the Lambda builds it, closed after the test."""
    handler = CostGuardHandler(env=_ENV)
    yield handler
    handler.close()


def _project_role(name: str) -> None:
    boto3.session.Session().client("iam").create_role(
        RoleName=name,
        AssumeRolePolicyDocument=json.dumps({"Version": "2012-10-17", "Statement": []}),
        Tags=[{"Key": "Project", "Value": "capstone"}],
    )


def _denied(name: str) -> bool:
    iam = boto3.session.Session().client("iam")
    return "cost-guard-deny-all" in iam.list_role_policies(RoleName=name)["PolicyNames"]


def test_budget_alarm_denies_project_roles_but_not_excluded_ones(
    handler: CostGuardHandler,
) -> None:
    """The SNS budget alarm engages the switch; excluded roles come from settings."""
    for name in ("claims-intake", "gha-apply", "cost-guard"):
        _project_role(name)

    result = handler(_BUDGET_ALARM, None)

    assert result == {"action": "engage", "changed": ["claims-intake"], "failed": []}
    assert _denied("claims-intake")
    assert not _denied("gha-apply")
    assert not _denied("cost-guard")


def test_reset_after_engage_works_on_the_same_warm_handler(
    handler: CostGuardHandler,
) -> None:
    """A second invocation reuses the loop and clients (no "Event loop is closed")."""
    _project_role("claims-intake")
    handler(_BUDGET_ALARM, None)

    result = handler({"action": "reset"}, None)

    assert result["action"] == "reset"
    assert not _denied("claims-intake")


def test_unknown_events_are_rejected(handler: CostGuardHandler) -> None:
    """Only a budget alarm or an explicit reset may change IAM."""
    with pytest.raises(ValueError, match="unrecognised event"):
        handler({"action": "engage-everything"}, None)


@pytest.mark.parametrize("excluded", ["[]", "not json", '["ok", 3]'])
def test_settings_require_a_non_empty_list_of_excluded_role_names(
    excluded: str,
) -> None:
    """Without excluded roles the guard would lock out its own reset path."""
    with pytest.raises(InvalidSettingsError):
        CostGuardHandler(env={**_ENV, "COST_GUARD_EXCLUDED_ROLES": excluded})
