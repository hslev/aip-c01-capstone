"""``PolicySearch`` is the same in memory, on Bedrock and through the Gateway."""

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, override

import boto3
import pytest

from claims_handling.adapters import InMemoryPolicySearch
from claims_handling.adapters.agent_gateway import GatewayPolicySearch
from claims_handling.adapters.knowledge_base import (
    KnowledgeBasePolicySearch,
    Patience,
    connect_to_retrieval,
)
from claims_handling.adapters.policy import policy_clauses
from claims_handling.adapters.postgres import DatabaseAddress, connect
from claims_handling.application import (
    InvalidPolicyQuestionError,
    PolicyQuestion,
    PolicySearchFailedError,
    PolicySearchUnavailableError,
    PolicyTopic,
)
from claims_handling.domain import passages_of

from .agent_gateway_stand_in import (
    TOOL_FAILED,
    AgentGatewayStandIn,
    Answer,
    tool_result,
)
from .knowledge_base_stand_in import (
    ANY_ARN,
    KNOWLEDGE_BASE,
    RERANKER,
    KnowledgeBaseStandIn,
    Refusal,
)

if TYPE_CHECKING:
    from collections.abc import Generator

    from claims_handling.application import PolicySearch

PASSAGES = {passage.id: passage for passage in passages_of(policy_clauses())}
BEST = 5
# Its words are in more passages than that, and in some of every topic.
COMMON = "insured property covered by this policy"


class SearchIndex(ABC):
    """An implementation, and what its surroundings can do to it."""

    search: PolicySearch

    @abstractmethod
    def pause(self) -> None:
        """Let the next search find a database that needs a moment to wake."""

    @abstractmethod
    def pause_for_good(self) -> None:
        """Let every search find a database that never wakes."""

    @abstractmethod
    def go_down(self) -> None:
        """Answer nothing useful for now."""

    @abstractmethod
    def refuse(self) -> None:
        """Turn every search away."""


class PolicySearchContract(ABC):
    """What every implementation of ``PolicySearch`` does."""

    @abstractmethod
    @pytest.fixture
    def index(self) -> SearchIndex:
        """The implementation under test, over the whole Policy."""

    async def test_the_best_passages_come_back_as_the_policy_has_them(
        self, index: SearchIndex
    ) -> None:
        """Whole, with the ids of the clauses a recommendation may cite."""
        found = await index.search.find(
            PolicyQuestion(text="clothes washers and dryers in the basement")
        )

        assert len(found.passages) == BEST
        assert "III.B.5.b" in {
            clause_id for passage in found.passages for clause_id in passage.clause_ids
        }
        assert all(PASSAGES[passage.id] == passage for passage in found.passages)
        assert found.waited_ms == 0

    async def test_a_topic_narrows_the_search(self, index: SearchIndex) -> None:
        """The agent asks for exclusions when it looks for a reason to refuse."""
        found = await index.search.find(
            PolicyQuestion(text=COMMON, topic=PolicyTopic.EXCLUSIONS)
        )

        assert found.passages
        assert {passage.topic for passage in found.passages} == {PolicyTopic.EXCLUSIONS}

    @pytest.mark.parametrize(
        "topic", [PolicyTopic.GENERAL_TERMS, PolicyTopic.OTHER_COVERAGES]
    )
    async def test_what_is_left_out_of_searches_is_never_found(
        self, index: SearchIndex, topic: PolicyTopic
    ) -> None:
        """Not by asking for its topic either: that's an empty answer, no error."""
        found = await index.search.find(PolicyQuestion(text=COMMON, topic=topic))

        assert found.passages == ()

    async def test_nothing_found_is_an_answer(self, index: SearchIndex) -> None:
        """The agent then looks for other words; nothing has failed."""
        found = await index.search.find(PolicyQuestion(text="xylophone"))

        assert found.passages == ()

    async def test_a_paused_database_is_waited_for(self, index: SearchIndex) -> None:
        """And the wait is told, or it would look like a slow search."""
        index.pause()

        found = await index.search.find(PolicyQuestion(text=COMMON))

        assert found.passages
        assert found.waited_ms > 0

    async def test_a_database_that_never_wakes_is_an_outage(
        self, index: SearchIndex
    ) -> None:
        """The caller may ask again later."""
        index.pause_for_good()

        with pytest.raises(PolicySearchUnavailableError):
            await index.search.find(PolicyQuestion(text=COMMON))

    async def test_an_outage_says_ask_again(self, index: SearchIndex) -> None:
        """Unlike an empty answer, which says the Policy is silent."""
        index.go_down()

        with pytest.raises(PolicySearchUnavailableError):
            await index.search.find(PolicyQuestion(text=COMMON))

    async def test_a_refusal_says_do_not(self, index: SearchIndex) -> None:
        """A missing right won't appear by itself."""
        index.refuse()

        with pytest.raises(PolicySearchFailedError):
            await index.search.find(PolicyQuestion(text=COMMON))


class InMemoryIndex(SearchIndex):
    """The fake; what happens around it is said, not simulated."""

    def __init__(self) -> None:
        """Start awake."""
        self._fake = InMemoryPolicySearch()
        self.search = self._fake

    @override
    def pause(self) -> None:
        self._fake.waited_ms = 12_000

    @override
    def pause_for_good(self) -> None:
        self.go_down()

    @override
    def go_down(self) -> None:
        self._fake.failure = PolicySearchUnavailableError(dependency="memory")

    @override
    def refuse(self) -> None:
        self._fake.failure = PolicySearchFailedError(dependency="memory")


class TestInMemoryPolicySearch(PolicySearchContract):
    """The fake that other tests search with."""

    @override
    @pytest.fixture
    def index(self) -> SearchIndex:
        """Every passage, ranked by the words it shares with the question."""
        return InMemoryIndex()


class KnowledgeBaseIndex(SearchIndex):
    """The real adapter, with a stand-in for Bedrock and the database."""

    def __init__(self, stand_in: KnowledgeBaseStandIn) -> None:
        """Reach both as botocore itself allows."""
        self.stand_in = stand_in
        session = boto3.session.Session(region_name="us-east-1")
        self.search = KnowledgeBasePolicySearch(
            client=connect_to_retrieval(session),
            database=connect(
                session,
                DatabaseAddress(cluster_arn=ANY_ARN, secret_arn=ANY_ARN, name="claims"),
                concurrency=1,
            ),
            knowledge_base_id=KNOWLEDGE_BASE,
            reranker_arn=RERANKER,
            patience=Patience(timeout_s=0.3, pause_s=0.02),
        )

    @override
    def pause(self) -> None:
        self.stand_in.database_pauses = 2

    @override
    def pause_for_good(self) -> None:
        self.stand_in.database_pauses = 1_000

    @override
    def go_down(self) -> None:
        self.stand_in.refusal = Refusal(status=400, code="ThrottlingException")

    @override
    def refuse(self) -> None:
        self.stand_in.refusal = Refusal(status=403, code="AccessDeniedException")


@pytest.fixture
def knowledge_base(
    moto: str,  # noqa: ARG001 -- dummy credentials, and time to build a client (expires 2027-12-31)
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[KnowledgeBaseIndex]:
    """A Knowledge Base with the whole Policy in it."""
    stand_in = KnowledgeBaseStandIn(tuple(PASSAGES.values()))
    monkeypatch.setenv("AWS_ENDPOINT_URL_RDS_DATA", stand_in.url)
    monkeypatch.setenv("AWS_ENDPOINT_URL_BEDROCK_AGENT_RUNTIME", stand_in.url)
    yield KnowledgeBaseIndex(stand_in)
    stand_in.stop()


class TestKnowledgeBasePolicySearch(PolicySearchContract):
    """The search that the Lambda does."""

    @override
    @pytest.fixture
    def index(self, knowledge_base: KnowledgeBaseIndex) -> SearchIndex:
        """Every passage, behind Retrieve."""
        return knowledge_base


class GatewayIndex(SearchIndex):
    """The agent's adapter, with a stand-in for the Gateway and the Lambda behind it."""

    def __init__(self, stand_in: AgentGatewayStandIn) -> None:
        """Reach it by its address, as the agent does."""
        self._stand_in = stand_in
        self.search = GatewayPolicySearch(
            session=boto3.session.Session(region_name="us-east-1"), url=stand_in.url
        )

    @override
    def pause(self) -> None:
        self._stand_in.search.waited_ms = 12_000

    @override
    def pause_for_good(self) -> None:
        self._stand_in.answer = tool_result(TOOL_FAILED, is_error=True)

    @override
    def go_down(self) -> None:
        self._stand_in.answer = Answer(status=429, body="{}")

    @override
    def refuse(self) -> None:
        self._stand_in.answer = Answer(status=404, body="{}")


class TestGatewayPolicySearch(PolicySearchContract):
    """The search that the agent does."""

    @override
    @pytest.fixture
    def index(
        self,
        moto: str,
    ) -> Generator[SearchIndex]:
        """Every passage, behind the Gateway; ``moto`` gives credentials."""
        stand_in = AgentGatewayStandIn()
        yield GatewayIndex(stand_in)
        stand_in.stop()


async def test_twenty_are_fetched_by_meaning_and_words_and_five_kept(
    knowledge_base: KnowledgeBaseIndex,
) -> None:
    """The settings the map decided on, with no score that cuts a passage off."""
    await knowledge_base.search.find(PolicyQuestion(text="cellar"))

    assert knowledge_base.stand_in.searches == [
        {
            "retrievalQuery": {"text": "cellar"},
            "retrievalConfiguration": {
                "vectorSearchConfiguration": {
                    "numberOfResults": 20,
                    "overrideSearchType": "HYBRID",
                    "filter": {"equals": {"key": "searchable", "value": True}},
                    "rerankingConfiguration": {
                        "type": "BEDROCK_RERANKING_MODEL",
                        "bedrockRerankingConfiguration": {
                            "modelConfiguration": {"modelArn": RERANKER},
                            "numberOfRerankedResults": 5,
                        },
                    },
                }
            },
        }
    ]


async def test_a_database_that_pauses_right_after_it_answered_is_waited_for(
    knowledge_base: KnowledgeBaseIndex,
) -> None:
    """Bedrock calls that a validation error; only its message tells it apart."""
    knowledge_base.stand_in.retrieve_pauses = 1

    found = await knowledge_base.search.find(PolicyQuestion(text=COMMON))

    assert found.passages
    assert found.waited_ms > 0


@pytest.mark.parametrize(
    "result",
    [
        {"content": {"text": "[I] Agreement"}},
        {"content": {}, "metadata": {"passage_id": "I", "topic": "definitions"}},
        {
            "content": {"text": "[I] Agreement"},
            "metadata": {"passage_id": "I", "topic": "planted", "clause_ids": ["I"]},
        },
        {
            "content": {"text": "[I] Agreement"},
            "metadata": {"passage_id": "I", "topic": "definitions", "clause_ids": "I"},
        },
    ],
)
async def test_a_result_without_its_clause_ids_is_a_failure(
    knowledge_base: KnowledgeBaseIndex, result: dict[str, object]
) -> None:
    """A passage that can't be cited is no use, and says the index is broken."""
    knowledge_base.stand_in.results = [result]

    with pytest.raises(PolicySearchFailedError) as caught:
        await knowledge_base.search.find(PolicyQuestion(text=COMMON))

    assert "planted" not in str(caught.value)


@pytest.mark.parametrize("text", ["", "  \n", "w" * 1_001])
def test_a_question_has_words_and_an_end(text: str) -> None:
    """A model writes it, so it's checked before it costs a search."""
    with pytest.raises(InvalidPolicyQuestionError) as caught:
        PolicyQuestion(text=text)

    assert text.strip() == "" or text not in str(caught.value)
