"""The deployed kill switch works end to end (#42 story 67).

Budget topic -> cost-guard -> deny on a throwaway tagged role and a paused Macie,
then the reset.

On demand only: `mise run //backend/tooling/cost-guard:test:cloud` (env from
COST_GUARD_TEST_ENVIRONMENT, default dev).
Needs the applied bootstrap stack and credentials that may create, tag and
delete IAM roles, publish to the topic and invoke the guard: the owner's SSO
role, NOT the CI test-runner (it has no IAM writes).
Macie counts once the foundation stack has turned it on; before that the same run
proves that an account without Macie is no failure.

While it runs, the guard denies EVERY Project-tagged role in the account (that
is the real mechanism); the reset at the end lifts it again, also on failure.
Pausing Macie cancels any discovery job, so don't run `//infra:macie:verify-redacted`
beside it.
"""

import os
import secrets
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

import boto3
import pytest

from cost_guard.entrypoints.reset_cli import request_reset

from .iam_roles import create_role, is_denied

if TYPE_CHECKING:
    from collections.abc import Iterator

    from types_boto3_iam import IAMClient
    from types_boto3_lambda import LambdaClient
    from types_boto3_macie2 import Macie2Client

pytestmark = [pytest.mark.cloud, pytest.mark.timeout(600)]

PROJECT = os.environ.get("COST_GUARD_TEST_PROJECT", "aip-c01-capstone")
ENVIRONMENT = os.environ.get("COST_GUARD_TEST_ENVIRONMENT", "dev")
# Budget data and SNS -> Lambda are asynchronous; IAM listing is eventually
# consistent, so the alarm is re-sent until the deny shows up.
ENGAGE_DEADLINE_S = 300
REPUBLISH_EVERY_S = 60
POLL_EVERY_S = 5


@dataclass(frozen=True, slots=True)
class Deployed:
    """Names of the applied bootstrap stack's kill-switch resources."""

    topic_arn: str
    function_name: str
    deny_policy_arn: str


@pytest.fixture
def deployed() -> Deployed:
    """The bootstrap stack's topic and function, from its naming convention."""
    session = boto3.session.Session()
    account = session.client("sts").get_caller_identity()["Account"]
    prefix = f"{PROJECT}-{ENVIRONMENT}"
    return Deployed(
        topic_arn=f"arn:aws:sns:{session.region_name}:{account}:{prefix}-budget-alarm",
        function_name=f"{prefix}-cost-guard",
        deny_policy_arn=f"arn:aws:iam::{account}:policy/{prefix}-cost-guard-deny-all",
    )


def _lambda() -> LambdaClient:
    return boto3.session.Session().client("lambda")


def _macie_status(macie: Macie2Client) -> str | None:
    """``ENABLED`` or ``PAUSED``; None in an account that never turned Macie on."""
    try:
        return macie.get_macie_session().get("status")
    except macie.exceptions.AccessDeniedException as error:
        if "Macie is not enabled" in str(error):
            return None
        raise


@pytest.fixture
def throwaway_role(deployed: Deployed) -> Iterator[str]:
    """A Project-tagged role that only this run uses; reset and deleted afterwards."""
    iam: IAMClient = boto3.session.Session().client("iam")
    name = f"{PROJECT}-{ENVIRONMENT}-cloudtest-{secrets.token_hex(3)}"
    create_role(
        iam,
        name,
        tags={"Project": PROJECT, "CostGuardCloudTest": "true"},
        description="cost-guard cloud test; safe to delete",
    )
    try:
        yield name
    finally:
        # Never leave the account denied, whatever failed above.
        request_reset(_lambda(), deployed.function_name)
        attached = iam.list_attached_role_policies(RoleName=name)["AttachedPolicies"]
        for policy in attached:
            iam.detach_role_policy(RoleName=name, PolicyArn=policy["PolicyArn"])
        iam.delete_role(RoleName=name)


def test_budget_alarm_denies_tagged_roles_and_pauses_macie_until_reset(
    deployed: Deployed, throwaway_role: str
) -> None:
    """The kill switch must fire through SNS and be undone by the reset task's code."""
    session = boto3.session.Session()
    iam: IAMClient = session.client("iam")
    sns = session.client("sns")
    macie = session.client("macie2")
    has_macie = _macie_status(macie) is not None

    deadline = time.monotonic() + ENGAGE_DEADLINE_S
    next_publish = 0.0
    while not is_denied(iam, throwaway_role, deployed.deny_policy_arn):
        assert time.monotonic() < deadline, (
            f"no deny on {throwaway_role} after {ENGAGE_DEADLINE_S} s"
        )
        if time.monotonic() >= next_publish:
            sns.publish(
                TopicArn=deployed.topic_arn,
                Subject="cost-guard cloud test",
                Message="cloud test: simulated 100 % actual budget alarm",
            )
            next_publish = time.monotonic() + REPUBLISH_EVERY_S
        time.sleep(POLL_EVERY_S)

    # The guard pauses Macie after the last role, so a little later than this deny.
    while has_macie and _macie_status(macie) != "PAUSED":
        assert time.monotonic() < deadline, (
            f"Macie not paused after {ENGAGE_DEADLINE_S} s"
        )
        time.sleep(POLL_EVERY_S)

    result = request_reset(_lambda(), deployed.function_name)

    assert throwaway_role in result["changed"]
    assert not is_denied(iam, throwaway_role, deployed.deny_policy_arn)
    assert _macie_status(macie) == ("ENABLED" if has_macie else None)
