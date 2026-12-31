"""The deployed Policy search: Bedrock, Aurora and the reranker together (#172).

Run it with `mise run //backend/claims-handling/pipeline:test:cloud`, after a deploy. It
needs credentials that may invoke the two functions, ask the Knowledge Base, and read
one SSM parameter and one CloudWatch metric. It calls paid models, for well under a
cent, and touches no Claim. CI doesn't run it.

Floci has no Knowledge Bases, so only this shows whether Aurora can do a hybrid search
and what Bedrock says while the database wakes.
"""

import json
import time
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import TYPE_CHECKING, Any

import boto3
import pytest
from botocore.config import Config

from claims_handling.adapters.policy import passage_files

if TYPE_CHECKING:
    from types_boto3_bedrock_agent_runtime.literals import SearchTypeType

pytestmark = pytest.mark.cloud

_STACK = "aip-c01-capstone-dev-claims-handling"
_QUESTION = "washing machine in the cellar"
_WASHERS_IN_A_BASEMENT = "III.B.5.b"
_KEPT = 5
_PATIENCE_MS = 60_000
# The cluster pauses after 5 idle minutes; the metric is a few minutes late.
_PAUSED_WITHIN_S = 1_200


def _invoke(function: str, event: dict[str, object]) -> dict[str, Any]:
    client = boto3.session.Session().client(
        "lambda",
        # Longer than the functions' own timeouts, and never started twice.
        config=Config(read_timeout=620, retries={"total_max_attempts": 1}),
    )
    response = client.invoke(
        FunctionName=f"{_STACK}-{function}", Payload=json.dumps(event)
    )
    answer = json.loads(response["Payload"].read())
    assert response["StatusCode"] == HTTPStatus.OK
    assert "FunctionError" not in response, answer
    return answer


def _retrieve(search_type: SearchTypeType) -> list[object]:
    """The 20 best passages before any reranking, best first."""
    session = boto3.session.Session()
    parameter = session.client("ssm").get_parameter(
        Name="/aip-c01-capstone/dev/claims-handling/knowledge-base-id"
    )
    found = session.client("bedrock-agent-runtime").retrieve(
        knowledgeBaseId=parameter["Parameter"].get("Value", ""),
        retrievalQuery={"text": _QUESTION},
        retrievalConfiguration={
            "vectorSearchConfiguration": {
                "numberOfResults": 20,
                "overrideSearchType": search_type,
            }
        },
    )
    return [
        result.get("metadata", {}).get("passage_id")
        for result in found["retrievalResults"]
    ]


@pytest.mark.timeout(660)
def test_every_passage_is_indexed() -> None:
    """What a deploy runs; safe to repeat."""
    assert _invoke("index-policy", {}) == {"indexed": len(passage_files())}


def test_the_five_best_passages_come_with_their_clause_ids() -> None:
    """The reranker leaves five of the twenty."""
    found = _invoke("search-policy", {"question": _QUESTION})

    assert len(found["passages"]) == _KEPT
    clause_ids = [c for passage in found["passages"] for c in passage["clause_ids"]]
    assert _WASHERS_IN_A_BASEMENT in clause_ids


def test_a_topic_leaves_the_other_topics_out() -> None:
    """The best passage for this question is in another topic."""
    found = _invoke("search-policy", {"question": _QUESTION, "topic": "exclusions"})

    assert found["passages"]
    assert {passage["topic"] for passage in found["passages"]} == {"exclusions"}


def test_hybrid_search_works_on_aurora() -> None:
    """A store that can't do it silently gets a semantic search, so compare the two.

    The answer belongs in the context's ADR 0003.

    If it fails, set the one constant in ``knowledge_base/search.py`` to ``SEMANTIC``.
    """
    _invoke("search-policy", {"question": _QUESTION})  # wakes the database

    hybrid = _retrieve("HYBRID")

    assert hybrid
    assert hybrid != _retrieve("SEMANTIC"), "the words made no difference"


@pytest.mark.timeout(_PAUSED_WITHIN_S + 200)
def test_a_search_wakes_a_paused_database() -> None:
    """Takes minutes, and fails when something else keeps the database awake."""
    deadline = time.monotonic() + _PAUSED_WITHIN_S
    while not _is_paused():
        assert time.monotonic() < deadline, "the database never paused"
        time.sleep(30)

    found = _invoke("search-policy", {"question": _QUESTION})

    assert len(found["passages"]) == _KEPT
    assert 0 < found["waited_ms"] <= _PATIENCE_MS


def _is_paused() -> bool:
    now = datetime.now(UTC)
    answer = (
        boto3.session.Session()
        .client("cloudwatch")
        .get_metric_statistics(
            Namespace="AWS/RDS",
            MetricName="ServerlessDatabaseCapacity",
            Dimensions=[{"Name": "DBClusterIdentifier", "Value": _STACK}],
            StartTime=now - timedelta(minutes=5),
            EndTime=now,
            Period=60,
            Statistics=["Maximum"],
        )
    )
    points = sorted(answer["Datapoints"], key=lambda p: p.get("Timestamp", now))
    return bool(points) and points[-1].get("Maximum") == 0
