"""IAM role helpers shared by the moto and cloud tests."""

import json
from typing import TYPE_CHECKING

# The inline deny cost-guard wrote before #63; reset must not ignore it.
LEGACY_POLICY_NAME = "cost-guard-deny-all"
_DENY_ALL = json.dumps(
    {
        "Version": "2012-10-17",
        "Statement": [{"Effect": "Deny", "Action": "*", "Resource": "*"}],
    }
)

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


def create_deny_policy(client: IAMClient, name: str) -> str:
    """Create the managed deny-all policy the bootstrap stack owns; return its ARN."""
    return client.create_policy(PolicyName=name, PolicyDocument=_DENY_ALL)["Policy"][
        "Arn"
    ]


def put_legacy_deny(client: IAMClient, role: str) -> None:
    """Give ``role`` the inline deny an older cost-guard wrote."""
    client.put_role_policy(
        RoleName=role, PolicyName=LEGACY_POLICY_NAME, PolicyDocument=_DENY_ALL
    )


def is_denied(client: IAMClient, role: str, policy_arn: str) -> bool:
    """Whether ``role`` has the managed deny policy attached."""
    attached = client.list_attached_role_policies(RoleName=role)["AttachedPolicies"]
    return any(p["PolicyArn"] == policy_arn for p in attached)
