"""What every Lambda handler does around its own work."""

import logging
from contextlib import closing
from typing import TYPE_CHECKING

import pytest

from capstone_platform import HandlerRunner, LambdaShell

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator


class NotNow(Exception):  # noqa: N818 -- a category, named for its meaning (expires 2027-12-31)
    """A category."""


class QueueFullError(NotNow):
    """A leaf."""


@pytest.fixture
def builds() -> list[str]:
    """One entry for each time the wiring was built."""
    return []


@pytest.fixture
def shell(builds: list[str]) -> Iterator[LambdaShell[str]]:
    """A shell whose use cases are one word."""
    with closing(HandlerRunner(max_workers=1)) as runner:

        def build() -> tuple[str, HandlerRunner]:
            builds.append("built")
            return "use cases", runner

        yield _shell(build)


def _shell(build: Callable[[], tuple[str, HandlerRunner]]) -> LambdaShell[str]:
    return LambdaShell(
        build=build,
        failed="thing failed",
        categories=[NotNow],
        otherwise="Broken",
    )


async def _fail(_use_cases: str) -> str:
    detail = "Marisol Vance"
    raise QueueFullError(detail)


def test_a_warm_function_is_wired_once(
    shell: LambdaShell[str], builds: list[str]
) -> None:
    """And not before the first event, whose failure would have no name."""

    async def work(use_cases: str) -> str:
        return use_cases

    assert builds == []
    assert shell.run(work, fields={}) == shell.run(work, fields={}) == "use cases"
    assert builds == ["built"]


def test_a_failure_is_logged_by_name_and_leaves_as_its_category(
    shell: LambdaShell[str], caplog: pytest.LogCaptureFixture
) -> None:
    """Lambda prints what leaves it, so the leaf's own message must not."""
    with pytest.raises(Exception, match=r"^QueueFullError$") as caught:
        shell.run(_fail, fields={"operation": "count"})

    assert caught.type.__name__ == "NotNow"
    assert caught.value.__suppress_context__
    (line,) = caplog.records
    assert (line.levelno, line.message) == (logging.ERROR, "thing failed")
    assert (
        vars(line).items()
        >= {
            "operation": "count",
            "error_category": "NotNow",
            "error_leaf": "QueueFullError",
        }.items()
    )


def test_a_handler_may_answer_a_failure_instead(shell: LambdaShell[str]) -> None:
    """API Gateway wants an answer, whatever happened."""
    assert shell.run(_fail, fields={}, instead="sorry") == "sorry"


def test_a_wiring_that_fails_is_caught_too_and_tried_again() -> None:
    """A missing setting is the likeliest failure of a cold start."""
    tries: list[str] = []

    def build() -> tuple[str, HandlerRunner]:
        tries.append("tried")
        raise KeyError(len(tries))

    shell = _shell(build)

    for _ in range(2):
        with pytest.raises(Exception, match="KeyError") as caught:
            shell.run(_fail, fields={})
        assert caught.type.__name__ == "Broken"
    assert tries == ["tried", "tried"]


def test_the_log_has_an_id_that_the_work_found_out(
    shell: LambdaShell[str], caplog: pytest.LogCaptureFixture
) -> None:
    """An event is read inside the work, because reading it can fail as well."""
    fields: dict[str, object] = {}

    async def work(use_cases: str) -> str:
        fields["thing_id"] = "t-1"
        return await _fail(use_cases)

    with pytest.raises(Exception, match="QueueFullError"):
        shell.run(work, fields=fields)

    assert vars(caplog.records[0])["thing_id"] == "t-1"
