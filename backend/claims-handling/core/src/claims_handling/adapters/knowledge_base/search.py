"""Searching the Policy with Bedrock's Retrieve."""

from functools import partial
from typing import TYPE_CHECKING, Any, Final, cast

from botocore.config import Config

from claims_handling.adapters.knowledge_base.waking import (
    BEDROCK,
    failures_as,
    once_awake,
)
from claims_handling.application import (
    PolicyFindings,
    PolicySearchFailedError,
    PolicySearchUnavailableError,
)
from claims_handling.domain import ClauseId, Passage, PolicyTopic

if TYPE_CHECKING:
    from collections.abc import Mapping

    from boto3.session import Session
    from types_boto3_bedrock_agent_runtime import AgentsforBedrockRuntimeClient
    from types_boto3_bedrock_agent_runtime.literals import SearchTypeType
    from types_boto3_bedrock_agent_runtime.type_defs import (
        KnowledgeBaseRetrievalResultTypeDef,
        RetrieveRequestTypeDef,
    )

    from capstone_platform.data_api import SqlExecutor
    from claims_handling.adapters.knowledge_base.waking import Patience
    from claims_handling.application import PolicyQuestion

# Meaning and words together. If the `cloud` tests show that Aurora can't, "SEMANTIC"
# is the only change here; record it in Claims Handling ADR 0003.
_SEARCH_TYPE: Final[SearchTypeType] = "HYBRID"
_FETCHED = 20
_KEPT = 5


def connect_to_retrieval(session: Session) -> AgentsforBedrockRuntimeClient:
    """Build the one Retrieve client of a cold start.

    One call embeds the question, searches and reranks, so it gets more time than
    our other calls.
    """
    return session.client(
        "bedrock-agent-runtime",
        config=Config(
            connect_timeout=2,
            read_timeout=20,
            retries={"mode": "standard", "total_max_attempts": 2},
        ),
    )


class KnowledgeBasePolicySearch:
    """Implements ``PolicySearch``: fetch 20, let the reranker keep the best 5.

    No guardrail runs on it: Retrieve returns our own passages, and no model writes
    any text here.
    """

    def __init__(
        self,
        *,
        client: AgentsforBedrockRuntimeClient,
        database: SqlExecutor,
        knowledge_base_id: str,
        reranker_arn: str,
        patience: Patience,
    ) -> None:
        """Take the client, the index's own database login and what to search."""
        self._client = client
        self._database = database
        self._knowledge_base_id = knowledge_base_id
        self._reranker_arn = reranker_arn
        self._patience = patience

    async def find(self, question: PolicyQuestion) -> PolicyFindings:
        """Search once the database is awake."""
        if question.topic is not None and not question.topic.searchable:
            return PolicyFindings(passages=(), waited_ms=0)
        with failures_as(
            unavailable=PolicySearchUnavailableError, failed=PolicySearchFailedError
        ):
            answer, waited_s = await once_awake(
                self._database,
                partial(self._client.retrieve, **self._request(question)),
                patience=self._patience,
            )
        try:
            passages = tuple(_passage(result) for result in answer["retrievalResults"])
        except (KeyError, TypeError, ValueError) as error:
            raise PolicySearchFailedError(dependency=BEDROCK) from error
        return PolicyFindings(passages=passages, waited_ms=round(waited_s * 1000))

    def _request(self, question: PolicyQuestion) -> RetrieveRequestTypeDef:
        # Topics that searches leave out are refused above, so one condition will do.
        # AWS takes any JSON value here; the stubs only know objects.
        wanted: Any = (
            {"key": "searchable", "value": True}
            if question.topic is None
            else {"key": "topic", "value": question.topic.value}
        )
        return {
            "knowledgeBaseId": self._knowledge_base_id,
            "retrievalQuery": {"text": question.text},
            "retrievalConfiguration": {
                "vectorSearchConfiguration": {
                    "numberOfResults": _FETCHED,
                    "overrideSearchType": _SEARCH_TYPE,
                    "filter": {"equals": wanted},
                    "rerankingConfiguration": {
                        "type": "BEDROCK_RERANKING_MODEL",
                        "bedrockRerankingConfiguration": {
                            "modelConfiguration": {"modelArn": self._reranker_arn},
                            "numberOfRerankedResults": _KEPT,
                        },
                    },
                }
            },
        }


def _passage(result: KnowledgeBaseRetrievalResultTypeDef) -> Passage:
    metadata = cast("Mapping[str, Any]", result["metadata"])
    clause_ids = metadata["clause_ids"]
    if not isinstance(clause_ids, list):
        raise TypeError
    return Passage(
        id=metadata["passage_id"],
        topic=PolicyTopic(metadata["topic"]),
        clause_ids=tuple(ClauseId(clause_id) for clause_id in clause_ids),
        text=result["content"]["text"],
    )
