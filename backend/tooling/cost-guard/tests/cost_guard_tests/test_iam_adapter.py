"""What only the real adapter decides: which policy it attaches, its mark, the quota.

Behaviour shared with the fake lives in ``test_iam_ports_contract.py``.
"""

import asyncio
from typing import TYPE_CHECKING

import boto3
import pytest
from botocore.stub import Stubber

from cost_guard.adapters import IamRoles
from cost_guard.application import DenyBlockedError

from .iam_roles import create_deny_policy, create_role

if TYPE_CHECKING:
    from types_boto3_iam import IAMClient

# Shows the operator why the role is denied.
_MARK = "CostGuardDenied"


def _adapter(client: IAMClient, deny_policy_arn: str) -> IamRoles:
    return IamRoles(
        client=client,
        tag_key="Project",
        tag_value="capstone",
        deny_policy_arn=deny_policy_arn,
        denied_tag_key=_MARK,
        limit=asyncio.Semaphore(2),
    )


def _tags(client: IAMClient, role: str) -> dict[str, str]:
    return {t["Key"]: t["Value"] for t in client.list_role_tags(RoleName=role)["Tags"]}


@pytest.mark.usefixtures("moto")
async def test_attach_attaches_the_deny_policy_and_writes_no_inline_one() -> None:
    """The guard's IAM rights allow attaching that one ARN and no policy writes."""
    client: IAMClient = boto3.session.Session().client("iam")
    create_role(client, "claims-intake", tags={"Project": "capstone"})
    arn = create_deny_policy(client, "capstone-dev-cost-guard-deny-all")

    await _adapter(client, arn).attach("claims-intake")

    attached = client.list_attached_role_policies(RoleName="claims-intake")
    assert [p["PolicyArn"] for p in attached["AttachedPolicies"]] == [arn]
    assert client.list_role_policies(RoleName="claims-intake")["PolicyNames"] == []


@pytest.mark.usefixtures("moto")
async def test_a_denied_role_carries_the_mark_until_released() -> None:
    """The mark tells a person why the role stopped working."""
    client: IAMClient = boto3.session.Session().client("iam")
    create_role(client, "claims-intake", tags={"Project": "capstone"})
    adapter = _adapter(client, create_deny_policy(client, "deny-all"))

    await adapter.attach("claims-intake")
    marked = _tags(client, "claims-intake")
    await adapter.detach("claims-intake")

    assert marked == {"Project": "capstone", _MARK: "true"}
    assert _tags(client, "claims-intake") == {"Project": "capstone"}


# moto doesn't enforce the managed-policy quota, so IAM's answer is stubbed: the
# error code and status come from the AttachRolePolicy API reference
# (LimitExceeded, HTTP 409). Stubber validates the request against the model.
# No moto server here, but building a botocore client takes seconds under a
# full parallel `check`: the moto tests' budget, set explicitly.
@pytest.mark.timeout(30)
async def test_a_role_at_its_managed_policy_quota_is_blocked_and_left_unmarked() -> (
    None
):
    """A retry can't help a full role, and a mark would claim a deny it lacks."""
    client: IAMClient = boto3.session.Session().client("iam", region_name="us-east-1")
    arn = "arn:aws:iam::123456789012:policy/capstone-dev-cost-guard-deny-all"
    stubber = Stubber(client)
    # Only the attach is expected: a tag_role call would fail the Stubber.
    stubber.add_client_error(
        "attach_role_policy",
        service_error_code="LimitExceeded",
        service_message="Cannot exceed quota for PoliciesPerRole: 10",
        http_status_code=409,
        expected_params={"RoleName": "claims-intake", "PolicyArn": arn},
    )

    with stubber, pytest.raises(DenyBlockedError) as caught:
        await _adapter(client, arn).attach("claims-intake")

    assert (caught.value.role, caught.value.reason) == (
        "claims-intake",
        "policy-quota-full",
    )
    stubber.assert_no_pending_responses()
