"""The IAM adapter sends the requests the kill switch relies on (checked on moto)."""

import asyncio
import json
from typing import TYPE_CHECKING, cast

import boto3
import pytest

from cost_guard.adapters import IamRoles
from cost_guard.application import UpstreamError

if TYPE_CHECKING:
    from types_boto3_iam import IAMClient
    from types_boto3_iam.type_defs import TagTypeDef

pytestmark = [
    pytest.mark.usefixtures("moto"),
    # Building a botocore IAM client (model + endpoint rules) per test takes
    # seconds under a full parallel `check`; the 5 s moto budget flaked here.
    pytest.mark.timeout(30),
]


def _client() -> IAMClient:
    return boto3.session.Session().client("iam")


def _adapter(client: IAMClient) -> IamRoles:
    return IamRoles(
        client=client,
        tag_key="Project",
        tag_value="capstone",
        policy_name="cost-guard-deny-all",
        limit=asyncio.Semaphore(2),
    )


def _create_role(client: IAMClient, name: str, *, project: str | None) -> None:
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
    tags: list[TagTypeDef] = (
        [] if project is None else [{"Key": "Project", "Value": project}]
    )
    client.create_role(
        RoleName=name, AssumeRolePolicyDocument=json.dumps(trust), Tags=tags
    )


async def test_lists_only_roles_tagged_with_this_project() -> None:
    """Untagged roles and other projects' roles are never touched."""
    client = _client()
    _create_role(client, "claims-intake", project="capstone")
    _create_role(client, "portfolio-query", project="capstone")
    _create_role(client, "someone-else", project="other")
    _create_role(client, "untagged", project=None)

    roles = await _adapter(client).list_project_roles()

    assert sorted(roles) == ["claims-intake", "portfolio-query"]


async def test_attach_puts_a_deny_all_inline_policy() -> None:
    """The deny is an explicit Deny on every action, which overrides any Allow."""
    client = _client()
    _create_role(client, "claims-intake", project="capstone")

    await _adapter(client).attach("claims-intake")

    # The stubs say str, but boto3 decodes the URL-encoded JSON into a dict.
    policy = cast(
        "dict[str, object]",
        client.get_role_policy(
            RoleName="claims-intake", PolicyName="cost-guard-deny-all"
        )["PolicyDocument"],
    )
    assert policy["Statement"] == [{"Effect": "Deny", "Action": "*", "Resource": "*"}]


async def test_detach_removes_the_policy_and_repeating_it_is_harmless() -> None:
    """A reset run twice (or on a role never denied) succeeds."""
    client = _client()
    _create_role(client, "claims-intake", project="capstone")
    adapter = _adapter(client)
    await adapter.attach("claims-intake")

    await adapter.detach("claims-intake")
    await adapter.detach("claims-intake")

    assert client.list_role_policies(RoleName="claims-intake")["PolicyNames"] == []


async def test_iam_failures_surface_as_upstream_errors() -> None:
    """Raw botocore errors never reach the use case; they become UpstreamError."""
    adapter = _adapter(_client())

    with pytest.raises(UpstreamError) as caught:
        await adapter.attach("no-such-role")

    assert caught.value.role == "no-such-role"
