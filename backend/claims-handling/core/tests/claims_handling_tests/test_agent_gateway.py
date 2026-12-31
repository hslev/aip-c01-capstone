"""What the agent hears from its Gateway: denied, failed and "nothing found" differ."""

import json
from typing import TYPE_CHECKING

import boto3
import pytest

from claims_handling.adapters.agent_gateway import GatewayPolicySearch
from claims_handling.application import (
    PolicyQuestion,
    PolicySearchDeniedError,
    PolicySearchFailedError,
    PolicySearchUnavailableError,
    PolicyTopic,
)

from .agent_gateway_stand_in import (
    DENIED,
    TOOL_FAILED,
    AgentGatewayStandIn,
    Answer,
    tool_result,
)

if TYPE_CHECKING:
    from collections.abc import Generator

QUESTION = PolicyQuestion(text="planted question")


@pytest.fixture
def gateway(
    moto: str,  # noqa: ARG001 -- dummy credentials to sign with (expires 2027-12-31)
) -> Generator[AgentGatewayStandIn]:
    """A Gateway that lets the caller in until a test says otherwise."""
    stand_in = AgentGatewayStandIn()
    yield stand_in
    stand_in.stop()


@pytest.fixture
def search(gateway: AgentGatewayStandIn) -> GatewayPolicySearch:
    """The adapter, pointed at the stand-in."""
    return GatewayPolicySearch(
        session=boto3.session.Session(region_name="us-east-1"), url=gateway.url
    )


@pytest.mark.parametrize(
    ("answer", "denied_by"),
    [
        (tool_result(DENIED, is_error=True), "cedar"),
        (Answer(status=403, body='{"message": "planted"}'), "iam"),
    ],
)
async def test_a_denied_call_says_who_denied_it(
    gateway: AgentGatewayStandIn,
    search: GatewayPolicySearch,
    answer: Answer,
    denied_by: str,
) -> None:
    """Other words won't help the caller, and nothing is broken either."""
    gateway.answer = answer

    with pytest.raises(PolicySearchDeniedError) as caught:
        await search.find(QUESTION)

    assert caught.value.denied_by == denied_by


async def test_nothing_found_is_neither(search: GatewayPolicySearch) -> None:
    """The Policy is silent on it, which the agent may say."""
    found = await search.find(PolicyQuestion(text="xylophone"))

    assert found.passages == ()


@pytest.mark.parametrize(
    "answer",
    [
        tool_result(TOOL_FAILED, is_error=True),
        Answer(status=500, body="planted"),
        Answer(status=503, body=""),
    ],
)
async def test_a_failure_that_may_pass_says_ask_again(
    gateway: AgentGatewayStandIn, search: GatewayPolicySearch, answer: Answer
) -> None:
    """The Gateway hides why a tool failed, and its own words are "retry later"."""
    gateway.answer = answer

    with pytest.raises(PolicySearchUnavailableError):
        await search.find(QUESTION)


async def test_a_gateway_that_is_gone_is_an_outage(
    gateway: AgentGatewayStandIn, search: GatewayPolicySearch
) -> None:
    """No answer counts as "not now"."""
    gateway.stop()

    with pytest.raises(PolicySearchUnavailableError):
        await search.find(QUESTION)


@pytest.mark.parametrize(
    "answer",
    [
        tool_result("InternalServerException - planted", is_error=True),
        tool_result("planted", is_error=False),
        tool_result('{"passages": [{"id": "I"}], "waited_ms": 0}', is_error=False),
        tool_result(
            '{"passages": [{"id": "I", "topic": "definitions", "clause_ids": "I",'
            ' "text": "planted"}], "waited_ms": 0}',
            is_error=False,
        ),
        tool_result('{"passages": []}', is_error=False),
        Answer(body='{"jsonrpc": "2.0", "id": 1, "error": {"code": -32602}}'),
        Answer(body='{"jsonrpc": "2.0", "id": 1, "result": {"content": []}}'),
        Answer(body="<html>planted</html>"),
        Answer(body="[]"),
        Answer(status=400, body="{}"),
    ],
)
async def test_an_answer_we_cannot_read_is_a_failure(
    gateway: AgentGatewayStandIn, search: GatewayPolicySearch, answer: Answer
) -> None:
    """Never an empty result: the agent would take it for a silent Policy."""
    gateway.answer = answer

    with pytest.raises(PolicySearchFailedError) as caught:
        await search.find(QUESTION)

    assert "planted" not in str(caught.value)


async def test_the_tool_is_called_by_its_name_in_the_gateway(
    gateway: AgentGatewayStandIn, search: GatewayPolicySearch
) -> None:
    """The tool's schema knows no null, so a topic that isn't there isn't sent."""
    await search.find(QUESTION)
    await search.find(PolicyQuestion(text="cellar", topic=PolicyTopic.EXCLUSIONS))

    assert [(call["method"], call["params"]) for call in gateway.calls] == [
        (
            "tools/call",
            {
                "name": "search-policy___search_policy",
                "arguments": {"question": "planted question"},
            },
        ),
        (
            "tools/call",
            {
                "name": "search-policy___search_policy",
                "arguments": {"question": "cellar", "topic": "exclusions"},
            },
        ),
    ]


async def test_each_call_is_signed_and_names_the_protocol(
    gateway: AgentGatewayStandIn, search: GatewayPolicySearch
) -> None:
    """IAM lets no unsigned call in; the version is the one the Gateway offers."""
    await search.find(QUESTION)

    headers = gateway.headers[0]
    assert "/us-east-1/bedrock-agentcore/aws4_request" in headers["Authorization"]
    assert headers["MCP-Protocol-Version"] == "2025-11-25"
    assert json.dumps(QUESTION.text) not in json.dumps(dict(headers))
