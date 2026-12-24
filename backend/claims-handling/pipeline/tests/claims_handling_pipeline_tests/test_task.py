"""A step's answer and its failure, as the state machine and the log see them."""

import io
import json
import logging
import uuid
from typing import TYPE_CHECKING

import pytest

from capstone_platform import HandlerRunner
from claims_handling.application import (
    ClaimsUnavailableError,
    DocumentNotFoundError,
    UploadId,
)
from claims_handling_pipeline.compose import UseCases, compose
from claims_handling_pipeline.settings import Settings
from claims_handling_pipeline.task import TaskHandler

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from claims_handling_pipeline.task import Payload

EVENT = {"claim_id": str(uuid.uuid4()), "upload_id": str(uuid.uuid4())}


@pytest.fixture
def logs(monkeypatch: pytest.MonkeyPatch) -> io.StringIO:
    """What the Lambda's own log handler writes; pytest adds others beside it."""
    (ours,) = [
        handler
        for handler in logging.getLogger().handlers
        if type(handler) is logging.StreamHandler
    ]
    written = io.StringIO()
    monkeypatch.setattr(ours, "stream", written)
    return written


@pytest.fixture
def build(
    moto: str,  # noqa: ARG001 -- building clients takes longer than a unit test may (expires 2027-12-31)
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[Callable[[], tuple[UseCases, HandlerRunner]]]:
    """The function's own wiring, on the settings the stack gives it."""
    for name in (
        "DATABASE_CLUSTER_ARN",
        "DATABASE_SECRET_ARN",
        "DATABASE_NAME",
        "INTAKE_BUCKET",
        "DATA_AUTOMATION_PROJECT_ARN",
        "DATA_AUTOMATION_PROFILE_ARN",
        "USER_POOL_ID",
    ):
        monkeypatch.setenv(f"CLAIMS_HANDLING_{name}", "test")
    runner = HandlerRunner(max_workers=1)
    yield lambda: (compose(Settings()), runner)
    runner.close()


@pytest.mark.parametrize(
    ("error", "category"),
    [
        (ClaimsUnavailableError(dependency="aurora"), "Unavailable"),
        (DocumentNotFoundError(upload_id=UploadId(uuid.uuid4())), "NotFound"),
        (RuntimeError("planted name"), "UpstreamFailed"),
    ],
)
def test_a_step_fails_as_its_category_with_the_leaf_as_cause(
    build: Callable[[], tuple[UseCases, HandlerRunner]],
    logs: io.StringIO,
    error: Exception,
    category: str,
) -> None:
    """Retry matches the name; neither history nor log may hold what broke."""

    async def step(_use_cases: UseCases, _event: Payload) -> dict[str, object]:
        raise error

    handler = TaskHandler("some_step", step, build=build)

    with pytest.raises(Exception, match=type(error).__name__) as caught:
        handler(EVENT, None)

    assert caught.type.__name__ == category
    assert caught.value.__suppress_context__
    line = json.loads(logs.getvalue().splitlines()[-1])
    assert (line["error_category"], line["operation"]) == (category, "some_step")
    assert line["upload_id"] == EVENT["upload_id"]
    assert "planted" not in logs.getvalue()


def test_a_function_without_its_settings_fails_as_a_category_too() -> None:
    """A cold start that breaks outside a step has no other name to match."""

    async def step(_use_cases: UseCases, _event: Payload) -> dict[str, object]:
        return {}

    with pytest.raises(Exception, match="ValidationError") as caught:
        TaskHandler("some_step", step)(EVENT, None)

    assert caught.type.__name__ == "UpstreamFailed"


def test_a_step_is_wired_once_per_cold_start(
    build: Callable[[], tuple[UseCases, HandlerRunner]],
) -> None:
    """A poll loop calls a warm function up to 60 times."""
    built: list[UseCases] = []

    async def step(use_cases: UseCases, _event: Payload) -> dict[str, object]:
        built.append(use_cases)
        return {"done": True}

    handler = TaskHandler("some_step", step, build=build)

    assert handler(EVENT, None) == handler(EVENT, None) == {"done": True}
    assert built[0] is built[1]
