"""IAM role helpers shared by the moto and cloud tests."""

import json
from typing import TYPE_CHECKING

from cost_guard.entrypoints import DEFAULT_POLICY_NAME

if TYPE_CHECKING:
    from collections.abc import Mapping

    from types_boto3_iam import IAMClient

# Who may assume the role is irrelevant to the guard; Lambda is a plausible one.
_TRUST_POLICY = json.dumps(
    {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": {"Service": "lambda.amazonaws.com"},
                "Action": "sts:AssumeRole",
            }
        ],
    }
)


def create_role(
    client: IAMClient,
    name: str,
    *,
    tags: Mapping[str, str],
    description: str = "cost-guard test role",
) -> None:
    """Create a role carrying ``tags``."""
    client.create_role(
        RoleName=name,
        AssumeRolePolicyDocument=_TRUST_POLICY,
        Description=description,
        Tags=[{"Key": key, "Value": value} for key, value in tags.items()],
    )


def is_denied(client: IAMClient, role: str) -> bool:
    """Whether ``role`` carries the guard's deny-all inline policy."""
    policies = client.list_role_policies(RoleName=role)["PolicyNames"]
    return DEFAULT_POLICY_NAME in policies
