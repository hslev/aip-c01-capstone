"""The Lambda handler wires settings to the kill switch (on moto, warm calls too)."""

import json
from typing import TYPE_CHECKING

import boto3
import pytest

from cost_guard.entrypoints import (
    CostGuardHandler,
    InvalidSettingsError,
    load_settings,
)

from .iam_roles import create_role, is_denied

if TYPE_CHECKING:
    from collections.abc import Iterator

    from types_boto3_iam import IAMClient

# The root conftest gives every moto test its larger budget.
pytestmark = pytest.mark.usefixtures("moto")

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
def lambda_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """The ``COST_GUARD_*`` variables the bootstrap stack sets on the function."""
    for name, value in _ENV.items():
        monkeypatch.setenv(name, value)


@pytest.fixture
def handler(lambda_env: None) -> Iterator[CostGuardHandler]:  # noqa: ARG001 -- requested for its environment (expires 2027-12-31)
    """A handler built the way the Lambda builds it, closed after the test."""
    handler = CostGuardHandler(settings=load_settings())
    yield handler
    handler.close()


@pytest.fixture
def iam() -> IAMClient:
    """A client on the moto account the handler acts on."""
    return boto3.session.Session().client("iam")


def test_budget_alarm_denies_project_roles_but_not_excluded_ones(
    handler: CostGuardHandler, iam: IAMClient
) -> None:
    """The SNS budget alarm engages the switch; excluded roles come from settings."""
    for name in ("claims-intake", "gha-apply", "cost-guard"):
        create_role(iam, name, tags={"Project": "capstone"})

    result = handler(_BUDGET_ALARM, None)

    assert result == {"action": "engage", "changed": ["claims-intake"], "failed": []}
    assert is_denied(iam, "claims-intake")
    assert not is_denied(iam, "gha-apply")
    assert not is_denied(iam, "cost-guard")


def test_reset_after_engage_works_on_the_same_warm_handler(
    handler: CostGuardHandler, iam: IAMClient
) -> None:
    """A second invocation reuses the loop and clients (no "Event loop is closed")."""
    create_role(iam, "claims-intake", tags={"Project": "capstone"})
    handler(_BUDGET_ALARM, None)

    result = handler({"action": "reset"}, None)

    assert result["action"] == "reset"
    assert not is_denied(iam, "claims-intake")


def test_unknown_events_are_rejected(handler: CostGuardHandler) -> None:
    """Only a budget alarm or an explicit reset may change IAM."""
    with pytest.raises(ValueError, match="unrecognised event"):
        handler({"action": "engage-everything"}, None)


@pytest.mark.parametrize("excluded", ["[]", "not json", '["ok", ""]'])
@pytest.mark.usefixtures("lambda_env")
def test_settings_require_a_non_empty_list_of_excluded_role_names(
    excluded: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without excluded roles the guard would lock out its own reset path."""
    monkeypatch.setenv("COST_GUARD_EXCLUDED_ROLES", excluded)

    with pytest.raises(InvalidSettingsError, match="COST_GUARD_EXCLUDED_ROLES"):
        load_settings()


@pytest.mark.usefixtures("lambda_env")
def test_settings_reject_a_non_positive_concurrency(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Concurrency sizes a semaphore and a thread pool; zero would hang the guard."""
    monkeypatch.setenv("COST_GUARD_CONCURRENCY", "0")

    with pytest.raises(InvalidSettingsError, match="COST_GUARD_CONCURRENCY"):
        load_settings()
