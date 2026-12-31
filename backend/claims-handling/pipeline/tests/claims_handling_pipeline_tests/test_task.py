"""A step's answer and its failure, as the state machine and the log see them."""

import json
import uuid
from typing import TYPE_CHECKING

import pytest
from botocore.exceptions import ClientError

from capstone_platform import HandlerRunner
from claims_handling.application import (
    ClaimsUnavailableError,
    DocumentNotFoundError,
    ExtractorFailedError,
    UploadId,
)
from claims_handling_pipeline.compose import UseCases, compose
from claims_handling_pipeline.settings import Settings
from claims_handling_pipeline.task import TaskHandler

if TYPE_CHECKING:
    import io
    from collections.abc import Callable, Iterator

    from claims_handling_pipeline.task import Payload

EVENT = {"claim_id": str(uuid.uuid4()), "upload_id": str(uuid.uuid4())}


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
        "POLICY_INDEX_SECRET_ARN",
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


PROJECT = "arn:aws:bedrock:us-east-1:000000000000:data-automation-project/p-1"
DOCUMENT = "arn:aws:s3:::intake/claims/planted.pdf"


def _not_authorized(resource: str) -> str:
    return (
        "User: arn:aws:sts::000000000000:assumed-role/step/planted is not authorized"
        f" to perform: some:Action on resource: {resource} because no identity-based"
        " policy allows the some:Action action"
    )


@pytest.mark.parametrize(
    ("message", "denied"),
    [
        (_not_authorized(PROJECT), {"aws_denied_resource": PROJECT}),
        (_not_authorized(DOCUMENT), {}),
        ("planted: this account may not do that", {}),
    ],
)
def test_a_refused_aws_call_is_logged_with_what_aws_support_asks_for(
    build: Callable[[], tuple[UseCases, HandlerRunner]],
    logs: io.StringIO,
    message: str,
    denied: dict[str, str],
) -> None:
    """A missing permission and a blocked account share one code; the ARN differs.

    AWS's own words stay out: they are free text, and an S3 ARN holds an object's key.
    """
    refused = ClientError(
        {
            "Error": {"Code": "AccessDeniedException", "Message": message},
            "ResponseMetadata": {"RequestId": "r-1", "HTTPStatusCode": 400},
        },  # ty: ignore[invalid-argument-type] -- a real response has more metadata nobody reads (expires 2027-12-31)
        "AnyOperation",
    )

    async def step(_use_cases: UseCases, _event: Payload) -> dict[str, object]:
        raise ExtractorFailedError(dependency="bedrock") from refused

    with pytest.raises(Exception, match="ExtractorFailedError"):
        TaskHandler("some_step", step, build=build)(EVENT, None)

    line = json.loads(logs.getvalue().splitlines()[-1])
    assert {name: line[name] for name in line if name.startswith("aws_")} == {
        "aws_error_code": "AccessDeniedException",
        "aws_request_id": "r-1",
        **denied,
    }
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
