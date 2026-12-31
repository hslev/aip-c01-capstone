"""The deployed agent's Gateway: Cedar lets the agent's role in, and nobody else (#176).

Run it with `mise run //backend/claims-handling/pipeline:test:cloud`, after a deploy, as
the SSO admin. That role may reach the Gateway, so what stops it is Cedar and not IAM;
the CI test role would be stopped by IAM. It calls paid models, for well under a cent,
and touches no Claim. CI doesn't run it.

The agent isn't deployed here, only its role is assumed. AWS documents that Cedar sees
the role without the session's name, so a session of ours and one of AgentCore's should
be the same caller. These tests settle the first half: any session of the role gets in.
"""

import boto3
import pytest

from claims_handling.adapters.agent_gateway import GatewayPolicySearch
from claims_handling.application import PolicyQuestion, PolicySearchDeniedError

pytestmark = pytest.mark.cloud

_REGION = "us-east-1"
_ROLE = "aip-c01-capstone-dev-claims-handling-agent"
_QUESTION = PolicyQuestion(text="washing machine in the cellar")
_WASHERS_IN_A_BASEMENT = "III.B.5.b"


def _search_as(session: boto3.session.Session) -> GatewayPolicySearch:
    parameter = (
        boto3.session.Session(region_name=_REGION)
        .client("ssm")
        .get_parameter(Name="/aip-c01-capstone/dev/claims-handling/agent-gateway-url")
    )
    return GatewayPolicySearch(
        session=session, url=parameter["Parameter"].get("Value", "")
    )


def _agent(session_name: str) -> boto3.session.Session:
    sts = boto3.session.Session(region_name=_REGION).client("sts")
    account = sts.get_caller_identity()["Account"]
    credentials = sts.assume_role(
        RoleArn=f"arn:aws:iam::{account}:role/{_ROLE}", RoleSessionName=session_name
    )["Credentials"]
    return boto3.session.Session(
        aws_access_key_id=credentials["AccessKeyId"],
        aws_secret_access_key=credentials["SecretAccessKey"],
        aws_session_token=credentials["SessionToken"],
        region_name=_REGION,
    )


@pytest.mark.parametrize("session_name", ["cloud-test", "another-session"])
async def test_every_session_of_the_agents_role_gets_passages(
    session_name: str,
) -> None:
    """If Cedar compared the session's name too, the deployed agent would be denied."""
    found = await _search_as(_agent(session_name)).find(_QUESTION)

    clause_ids = {c for passage in found.passages for c in passage.clause_ids}
    assert _WASHERS_IN_A_BASEMENT in clause_ids


async def test_another_role_is_denied_by_cedar() -> None:
    """Even an administrator: only the agent's role is named in a policy."""
    admin = boto3.session.Session(region_name=_REGION)

    with pytest.raises(PolicySearchDeniedError) as caught:
        await _search_as(admin).find(_QUESTION)

    assert caught.value.denied_by == "cedar"
