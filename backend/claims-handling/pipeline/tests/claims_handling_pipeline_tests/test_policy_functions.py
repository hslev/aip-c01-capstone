"""The Lambdas that search the Policy and that index it, as their callers see them."""

import json
from typing import TYPE_CHECKING

import pytest

from capstone_platform import HandlerRunner
from claims_handling.adapters import InMemoryPolicySearch
from claims_handling.adapters.knowledge_base import PassagesNotIndexedError
from claims_handling.application import PolicySearchUnavailableError
from claims_handling_pipeline.compose import PolicyIndex, compose_policy_index
from claims_handling_pipeline.index_policy import index_policy
from claims_handling_pipeline.search_policy import search_policy
from claims_handling_pipeline.settings import PolicyIndexSettings
from claims_handling_pipeline.task import Handler

if TYPE_CHECKING:
    import io
    from collections.abc import Callable, Iterator

    from claims_handling_pipeline.task import Payload

    type Run = Callable[[Payload], dict[str, object]]


WAITED_MS = 14_000


class Index:
    """The part that indexes, without a Knowledge Base."""

    def __init__(self) -> None:
        """Index all 78, until a test sets ``failure``."""
        self.failure: Exception | None = None

    async def __call__(self) -> int:
        """Count, or fail."""
        if self.failure is not None:
            raise self.failure
        return 78


@pytest.fixture
def fake_search() -> InMemoryPolicySearch:
    """The search behind the function."""
    return InMemoryPolicySearch()


@pytest.fixture
def fake_index() -> Index:
    """The indexing behind the function."""
    return Index()


@pytest.fixture
def functions(
    fake_search: InMemoryPolicySearch, fake_index: Index
) -> Iterator[tuple[Run, Run]]:
    """Both handlers: the search and the indexing."""
    runner = HandlerRunner(max_workers=1)
    wired = PolicyIndex(search=fake_search, replace_passages=fake_index)
    search = Handler("search_policy", search_policy, build=lambda: (wired, runner))
    index = Handler("index_policy", index_policy, build=lambda: (wired, runner))
    yield lambda event: search(event, None), lambda event: index(event, None)
    runner.close()


@pytest.fixture
def search(functions: tuple[Run, Run]) -> Run:
    """The handler that the agent's tool will call."""
    return functions[0]


@pytest.fixture
def index(functions: tuple[Run, Run]) -> Run:
    """The handler that a deploy calls."""
    return functions[1]


def test_a_question_gets_passages_with_the_clauses_to_cite(search: Run) -> None:
    """Plain JSON, which the agent's model reads as it is."""
    answer = search({"question": "clothes washers and dryers in the basement"})

    assert answer["waited_ms"] == 0
    passages = json.loads(json.dumps(answer["passages"]))
    (washers,) = [found for found in passages if "III.B.5.b" in found["clause_ids"]]
    assert washers.keys() == {"id", "topic", "clause_ids", "text"}
    assert washers["topic"] == "contents_coverage"
    assert "[III.B.5.b] Clothes washers and dryers" in washers["text"]


def test_a_topic_is_named_as_the_policy_search_names_it(search: Run) -> None:
    """``null`` is what a model sends for a value it leaves out."""
    narrow = search({"question": "covered property", "topic": "exclusions"})
    wide = search({"question": "covered property", "topic": None})

    assert {found["topic"] for found in narrow["passages"]} == {"exclusions"}  # ty: ignore[not-iterable] -- plain JSON (expires 2027-12-31)
    assert wide["passages"] != narrow["passages"]


@pytest.mark.parametrize(
    ("event", "leaf"),
    [
        ({}, "InvalidPolicyQuestionError"),
        ({"question": " "}, "InvalidPolicyQuestionError"),
        ({"question": 7}, "InvalidPolicyQuestionError"),
        ({"question": "planted", "topic": "planted"}, "UnknownPolicyTopicError"),
    ],
)
def test_a_question_nobody_can_answer_is_the_callers_to_change(
    search: Run, logs: io.StringIO, event: Payload, leaf: str
) -> None:
    """The model can correct itself, so it's told apart from an outage."""
    with pytest.raises(Exception, match=leaf) as caught:
        search(event)

    assert caught.type.__name__ == "InvalidInput"
    assert "planted" not in str(caught.value) + logs.getvalue()


def test_the_wait_for_the_database_is_logged_and_the_question_is_not(
    search: Run, fake_search: InMemoryPolicySearch, logs: io.StringIO
) -> None:
    """A question may repeat what is on a Claim."""
    fake_search.waited_ms = WAITED_MS

    assert search({"question": "planted flood"})["waited_ms"] == WAITED_MS

    lines = [json.loads(line) for line in logs.getvalue().splitlines()]
    (told,) = [line for line in lines if "waited_ms" in line]
    assert told["waited_ms"] == WAITED_MS
    assert "planted" not in logs.getvalue()


def test_an_outage_is_named_as_one(
    search: Run, fake_search: InMemoryPolicySearch
) -> None:
    """An empty answer would say that the Policy is silent."""
    fake_search.failure = PolicySearchUnavailableError(dependency="aurora")

    with pytest.raises(Exception, match="PolicySearchUnavailableError") as caught:
        search({"question": "flood"})

    assert caught.type.__name__ == "Unavailable"


def test_indexing_says_how_many_passages_a_search_can_find(index: Run) -> None:
    """The deploy's own log then shows it."""
    assert index({}) == {"indexed": 78}


def test_a_missing_passage_fails_the_deploy_and_is_named(
    index: Run, fake_index: Index, logs: io.StringIO
) -> None:
    """OpenTofu fails an apply whose invocation raised."""
    fake_index.failure = PassagesNotIndexedError(
        dependency="bedrock", passage_ids=("II.A", "V.D")
    )

    with pytest.raises(Exception, match="PassagesNotIndexedError"):
        index({})

    lines = [json.loads(line) for line in logs.getvalue().splitlines()]
    named = [line["passage_id"] for line in lines if "passage_id" in line]
    assert named == ["II.A", "V.D"]


@pytest.mark.usefixtures("moto")
def test_the_functions_need_no_setting_of_a_claim(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Neither the master login nor the intake bucket: they can't reach a Claim."""
    for name in (
        "DATABASE_CLUSTER_ARN",
        "DATABASE_NAME",
        "POLICY_INDEX_SECRET_ARN",
        "KNOWLEDGE_BASE_ID",
        "DATA_SOURCE_ID",
        "RERANKER_ARN",
        "AGENT_BUCKET",
    ):
        monkeypatch.setenv(f"CLAIMS_HANDLING_{name}", "test")

    assert compose_policy_index(PolicyIndexSettings())
