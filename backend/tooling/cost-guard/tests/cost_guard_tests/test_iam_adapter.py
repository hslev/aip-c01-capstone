"""What only the real adapter decides: the deny document and its mark (on moto).

Behaviour shared with the fake lives in ``test_iam_ports_contract.py``.
"""

import asyncio
from typing import TYPE_CHECKING, cast

import boto3
import pytest

from cost_guard.adapters import IamRoles
from cost_guard.entrypoints import DEFAULT_POLICY_NAME

from .iam_roles import create_role

if TYPE_CHECKING:
    from types_boto3_iam import IAMClient

# The root conftest gives every moto test its larger budget.
pytestmark = pytest.mark.usefixtures("moto")

# Infra's ci_policies.tf denies the apply role any change to a role with this tag.
_MARK = "CostGuardDenied"


def _adapter(client: IAMClient) -> IamRoles:
    return IamRoles(
        client=client,
        tag_key="Project",
        tag_value="capstone",
        policy_name=DEFAULT_POLICY_NAME,
        denied_tag_key=_MARK,
        limit=asyncio.Semaphore(2),
    )


def _tags(client: IAMClient, role: str) -> dict[str, str]:
    return {t["Key"]: t["Value"] for t in client.list_role_tags(RoleName=role)["Tags"]}


async def test_attach_puts_a_deny_all_inline_policy() -> None:
    """The deny is an explicit Deny on every action, which overrides any Allow."""
    client: IAMClient = boto3.session.Session().client("iam")
    create_role(client, "claims-intake", tags={"Project": "capstone"})

    await _adapter(client).attach("claims-intake")

    # The stubs say str, but boto3 decodes the URL-encoded JSON into a dict.
    policy = cast(
        "dict[str, object]",
        client.get_role_policy(
            RoleName="claims-intake", PolicyName=DEFAULT_POLICY_NAME
        )["PolicyDocument"],
    )
    assert policy["Statement"] == [{"Effect": "Deny", "Action": "*", "Resource": "*"}]


async def test_a_denied_role_carries_the_mark_until_released() -> None:
    """The mark is what lets IAM keep the deploy role from lifting the deny."""
    client: IAMClient = boto3.session.Session().client("iam")
    create_role(client, "claims-intake", tags={"Project": "capstone"})
    adapter = _adapter(client)

    await adapter.attach("claims-intake")
    marked = _tags(client, "claims-intake")
    await adapter.detach("claims-intake")

    assert marked == {"Project": "capstone", _MARK: "true"}
    assert _tags(client, "claims-intake") == {"Project": "capstone"}
