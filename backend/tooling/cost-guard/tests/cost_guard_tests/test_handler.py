"""The Lambda handler wires settings to the kill switch (on moto, warm calls too)."""

import json
from typing import TYPE_CHECKING

import boto3
import pytest

from cost_guard.entrypoints import (
    CostGuardHandler,
    InvalidSettingsError,
    KillSwitchIncompleteError,
    load_settings,
)

from .iam_roles import create_deny_policy, create_role, is_denied, put_legacy_deny
from .macie_api import MacieApi, serve_macie

if TYPE_CHECKING:
    from collections.abc import Iterator

    from types_boto3_iam import IAMClient

# The root conftest gives every moto test its larger budget.
pytestmark = pytest.mark.usefixtures("moto")

_DENY_POLICY = "capstone-dev-cost-guard-deny-all"
# moto's default account; the bootstrap stack creates the policy (cost_guard.tf).
_DENY_POLICY_ARN = f"arn:aws:iam::123456789012:policy/{_DENY_POLICY}"
_ENV = {
    "COST_GUARD_PROJECT": "capstone",
    "COST_GUARD_EXCLUDED_ROLES": json.dumps(["gha-apply", "cost-guard"]),
    "COST_GUARD_DENY_POLICY_ARN": _DENY_POLICY_ARN,
}
_BUDGET_ALARM = {
    "Records": [
        {"EventSource": "aws:sns", "Sns": {"Message": "AWS Budget Notification"}}
    ]
}


@pytest.fixture(autouse=True)
def macie(monkeypatch: pytest.MonkeyPatch, moto: str) -> Iterator[MacieApi]:  # noqa: ARG001 -- moto sets the endpoints this one overrides (expires 2027-12-31)
    """The account's Macie; moto has no call that pauses it."""
    with serve_macie() as api:
        monkeypatch.setenv("AWS_ENDPOINT_URL_MACIE2", api.url)
        yield api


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
    """A client on the moto account the handler acts on, with the deny policy."""
    client: IAMClient = boto3.session.Session().client("iam")
    assert create_deny_policy(client, _DENY_POLICY) == _DENY_POLICY_ARN
    return client


def test_budget_alarm_denies_project_roles_but_not_excluded_ones(
    handler: CostGuardHandler, iam: IAMClient
) -> None:
    """The SNS budget alarm engages the switch; excluded roles come from settings."""
    for name in ("claims-intake", "gha-apply", "cost-guard"):
        create_role(iam, name, tags={"Project": "capstone"})

    result = handler(_BUDGET_ALARM, None)

    assert result == {"action": "engage", "changed": ["claims-intake"], "failed": []}
    assert is_denied(iam, "claims-intake", _DENY_POLICY_ARN)
    assert not is_denied(iam, "gha-apply", _DENY_POLICY_ARN)
    assert not is_denied(iam, "cost-guard", _DENY_POLICY_ARN)


def test_reset_after_engage_works_on_the_same_warm_handler(
    handler: CostGuardHandler, iam: IAMClient
) -> None:
    """A second invocation reuses the loop and clients (no "Event loop is closed")."""
    create_role(iam, "claims-intake", tags={"Project": "capstone"})
    handler(_BUDGET_ALARM, None)

    result = handler({"action": "reset"}, None)

    assert result["action"] == "reset"
    assert not is_denied(iam, "claims-intake", _DENY_POLICY_ARN)


def test_the_alarm_pauses_macie_and_the_reset_resumes_it(
    handler: CostGuardHandler, macie: MacieApi
) -> None:
    """Macie bills by the day whatever the roles may do, so the cap covers it too."""
    handler(_BUDGET_ALARM, None)
    after_the_alarm = macie.status

    handler({"action": "reset"}, None)

    assert (after_the_alarm, macie.status) == ("PAUSED", "ENABLED")


def test_a_failed_pause_fails_the_run_after_the_roles_are_denied(
    handler: CostGuardHandler, iam: IAMClient, macie: MacieApi
) -> None:
    """Lambda retries a run that raises; the operator learns it was only Macie."""
    create_role(iam, "claims-intake", tags={"Project": "capstone"})
    macie.behaviour = "no-right"

    with pytest.raises(
        KillSwitchIncompleteError, match=r"^cost-guard engage left undone: Macie$"
    ):
        handler(_BUDGET_ALARM, None)

    assert is_denied(iam, "claims-intake", _DENY_POLICY_ARN)


def test_a_blocked_role_fails_the_run_naming_the_role_and_why(
    handler: CostGuardHandler, iam: IAMClient
) -> None:
    """The operator must learn that a person has to act, not just that it failed."""
    create_role(iam, "claims-intake", tags={"Project": "capstone"})
    put_legacy_deny(iam, "claims-intake")

    with pytest.raises(
        KillSwitchIncompleteError, match=r"claims-intake \(legacy-inline-deny\)"
    ):
        handler({"action": "reset"}, None)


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


@pytest.mark.parametrize(
    "arn",
    [
        "",
        "arn:aws:iam::123456789012:role/capstone-dev-cost-guard",
        "arn:aws:iam::aws:policy/AdministratorAccess",
    ],
)
@pytest.mark.usefixtures("lambda_env")
def test_settings_require_a_customer_managed_deny_policy_arn(
    arn: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The guard's rights name one policy ARN; anything else can't be attached."""
    monkeypatch.setenv("COST_GUARD_DENY_POLICY_ARN", arn)

    with pytest.raises(InvalidSettingsError, match="COST_GUARD_DENY_POLICY_ARN"):
        load_settings()


@pytest.mark.usefixtures("lambda_env")
def test_settings_reject_a_non_positive_concurrency(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Concurrency sizes a semaphore and a thread pool; zero would hang the guard."""
    monkeypatch.setenv("COST_GUARD_CONCURRENCY", "0")

    with pytest.raises(InvalidSettingsError, match="COST_GUARD_CONCURRENCY"):
        load_settings()
