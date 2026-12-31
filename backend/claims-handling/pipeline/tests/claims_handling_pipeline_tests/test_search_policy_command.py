"""The Policy search as a command, which the evals start as a process of its own."""

import io
import json
from typing import TYPE_CHECKING, Any

import pytest

from capstone_platform import HandlerRunner
from claims_handling.adapters import InMemoryPolicySearch
from claims_handling.application import PolicySearchUnavailableError
from claims_handling_pipeline.compose import PolicyIndex
from claims_handling_pipeline.search_policy_command import answer_searches

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    type Ask = Callable[[object], list[dict[str, Any]]]


async def _never_indexes() -> int:
    raise AssertionError


@pytest.fixture
def fake_search() -> InMemoryPolicySearch:
    """The search behind the command."""
    return InMemoryPolicySearch()


@pytest.fixture
def ask(fake_search: InMemoryPolicySearch) -> Iterator[Ask]:
    """Send searches in, and get the parsed results."""
    runner = HandlerRunner(max_workers=1)
    wired = PolicyIndex(search=fake_search, replace_passages=_never_indexes)

    def _ask(sent: object) -> list[dict[str, Any]]:
        written = io.StringIO()
        answer_searches(
            io.StringIO(json.dumps(sent)), written, build=lambda: (wired, runner)
        )
        return json.loads(written.getvalue())["results"]

    yield _ask
    runner.close()


def test_every_search_gets_what_the_function_would_answer(ask: Ask) -> None:
    """In the order they were sent, so the caller can match them."""
    washer, fences = ask(
        {
            "searches": [
                {"question": "clothes washers and dryers in the basement"},
                {"question": "covered property", "topic": "exclusions"},
            ]
        }
    )

    assert any("III.B.5.b" in found["clause_ids"] for found in washer["passages"])
    assert washer["waited_ms"] == 0
    assert {found["topic"] for found in fences["passages"]} == {"exclusions"}


def test_a_search_that_fails_is_told_by_category_and_stops_no_other(
    ask: Ask, fake_search: InMemoryPolicySearch, logs: io.StringIO
) -> None:
    """A run of 25 questions isn't lost to one of them."""
    refused, answered = ask(
        {"searches": [{"question": " "}, {"question": "washing machine"}]}
    )
    fake_search.failure = PolicySearchUnavailableError(dependency="planted")
    (asleep,) = ask({"searches": [{"question": "washing machine"}]})

    assert refused == {"failed": "InvalidInput"}
    assert "passages" in answered
    assert asleep == {"failed": "Unavailable"}
    assert "washing machine" not in logs.getvalue()
