"""What only the real adapter decides: the deny policy's document (on moto).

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


async def test_attach_puts_a_deny_all_inline_policy() -> None:
    """The deny is an explicit Deny on every action, which overrides any Allow."""
    client: IAMClient = boto3.session.Session().client("iam")
    create_role(client, "claims-intake", tags={"Project": "capstone"})
    adapter = IamRoles(
        client=client,
        tag_key="Project",
        tag_value="capstone",
        policy_name=DEFAULT_POLICY_NAME,
        limit=asyncio.Semaphore(2),
    )

    await adapter.attach("claims-intake")

    # The stubs say str, but boto3 decodes the URL-encoded JSON into a dict.
    policy = cast(
        "dict[str, object]",
        client.get_role_policy(
            RoleName="claims-intake", PolicyName=DEFAULT_POLICY_NAME
        )["PolicyDocument"],
    )
    assert policy["Statement"] == [{"Effect": "Deny", "Action": "*", "Resource": "*"}]
