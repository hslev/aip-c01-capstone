"""The deployed kill switch works end to end (#42 story 67).

Budget topic -> cost-guard -> deny on a throwaway tagged role, then the reset.

On demand only: `mise run //backend/tooling/cost-guard:test:cloud` (env from
COST_GUARD_TEST_ENVIRONMENT, default dev).
Needs the applied bootstrap stack and credentials that may create, tag and
delete IAM roles, publish to the topic and invoke the guard: the owner's SSO
role, NOT the CI test-runner (it has no IAM writes).

While it runs, the guard denies EVERY Project-tagged role in the account (that
is the real mechanism); the reset at the end lifts it again, also on failure.
"""

import json
import os
import secrets
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

import boto3
import pytest

from cost_guard.entrypoints.reset_cli import LambdaInvoker, request_reset

if TYPE_CHECKING:
    from collections.abc import Iterator

    from types_boto3_iam import IAMClient

pytestmark = [pytest.mark.cloud, pytest.mark.timeout(600)]

PROJECT = os.environ.get("COST_GUARD_TEST_PROJECT", "aip-c01-capstone")
ENVIRONMENT = os.environ.get("COST_GUARD_TEST_ENVIRONMENT", "dev")
DENY_POLICY = "cost-guard-deny-all"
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


@pytest.fixture
def deployed() -> Deployed:
    """The bootstrap stack's topic and function, from its naming convention."""
    session = boto3.session.Session()
    account = session.client("sts").get_caller_identity()["Account"]
    prefix = f"{PROJECT}-{ENVIRONMENT}"
    return Deployed(
        topic_arn=f"arn:aws:sns:{session.region_name}:{account}:{prefix}-budget-alarm",
        function_name=f"{prefix}-cost-guard",
    )


def _lambda() -> LambdaInvoker:
    # No Lambda type stubs are installed; the real client has this invoke().
    return cast("LambdaInvoker", boto3.session.Session().client("lambda"))


@pytest.fixture
def throwaway_role(deployed: Deployed) -> Iterator[str]:
    """A Project-tagged role that only this run uses; reset and deleted afterwards."""
    iam: IAMClient = boto3.session.Session().client("iam")
    name = f"{PROJECT}-{ENVIRONMENT}-cloudtest-{secrets.token_hex(3)}"
    trust = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": {"Service": "lambda.amazonaws.com"},
                "Action": "sts:AssumeRole",
            }
        ],
    }
    iam.create_role(
        RoleName=name,
        AssumeRolePolicyDocument=json.dumps(trust),
        Description="cost-guard cloud test; safe to delete",
        Tags=[
            {"Key": "Project", "Value": PROJECT},
            {"Key": "CostGuardCloudTest", "Value": "true"},
        ],
    )
    try:
        yield name
    finally:
        # Never leave the account denied, whatever failed above.
        request_reset(_lambda(), deployed.function_name)
        for policy in iam.list_role_policies(RoleName=name)["PolicyNames"]:
            iam.delete_role_policy(RoleName=name, PolicyName=policy)
        iam.delete_role(RoleName=name)


def _is_denied(iam: IAMClient, role: str) -> bool:
    return DENY_POLICY in iam.list_role_policies(RoleName=role)["PolicyNames"]


def test_budget_alarm_denies_tagged_roles_until_reset(
    deployed: Deployed, throwaway_role: str
) -> None:
    """The kill switch must fire through SNS and be undone by the reset task's code."""
    session = boto3.session.Session()
    iam: IAMClient = session.client("iam")
    sns = session.client("sns")

    deadline = time.monotonic() + ENGAGE_DEADLINE_S
    next_publish = 0.0
    while not _is_denied(iam, throwaway_role):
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

    result = request_reset(_lambda(), deployed.function_name)

    assert throwaway_role in result["changed"]
    assert not _is_denied(iam, throwaway_role)
