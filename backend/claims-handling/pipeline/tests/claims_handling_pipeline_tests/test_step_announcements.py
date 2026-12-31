"""Which steps tell the open pages that a Claim changed, and when they don't."""

from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from capstone_platform import HandlerRunner
from claims_handling.adapters import (
    InMemoryClaimEvents,
    InMemoryClaims,
    InMemoryReviewSignals,
    SystemClock,
    Uuid7Ids,
)
from claims_handling.application import (
    AdjusterId,
    AnnounceState,
    ClaimEventsFailedError,
    OpenClaim,
    OpenClaimByUpload,
    ReceiveUpload,
    Upload,
    UploadId,
)
from claims_handling_pipeline.compose import UseCases, compose
from claims_handling_pipeline.receive_upload import receive_upload
from claims_handling_pipeline.record_extraction import record_extraction
from claims_handling_pipeline.settings import Settings
from claims_handling_pipeline.task import TaskHandler

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from claims_handling_pipeline.task import Payload

type Run = Callable[[str], dict[str, object]]


@pytest.fixture
def events() -> InMemoryClaimEvents:
    """What was published."""
    return InMemoryClaimEvents()


@pytest.fixture
def steps(
    moto: str,  # noqa: ARG001 -- building clients takes longer than a unit test may (expires 2027-12-31)
    monkeypatch: pytest.MonkeyPatch,
    events: InMemoryClaimEvents,
) -> Iterator[tuple[Run, Run]]:
    """The two steps that move a Claim, for a run by name, over one new Claim."""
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
    runner, claims = HandlerRunner(max_workers=1), InMemoryClaims()
    wired = compose(Settings())
    use_cases: UseCases = replace(
        wired,
        receive_upload=ReceiveUpload(claims=claims, clock=SystemClock()),
        record_failed_extraction=replace(
            wired.record_failed_extraction,
            claims=claims,
            signals=InMemoryReviewSignals(),
        ),
        announce_state=AnnounceState(claims=claims, events=events),
    )
    claim = runner.run(
        OpenClaim(claims=claims, clock=SystemClock(), ids=Uuid7Ids())(
            OpenClaimByUpload(
                caller=AdjusterId("dana"), caller_name="Dana", idempotency_key="k" * 16
            )
        )
    )
    assert claim.current_upload_id is not None
    upload = Upload(claim_id=claim.id, id=UploadId(claim.current_upload_id))
    receive = TaskHandler("r", receive_upload, build=lambda: (use_cases, runner))
    record = TaskHandler("e", record_extraction, build=lambda: (use_cases, runner))
    arrived: Payload = {"key": upload.key, "version_id": "v1", "etag": "e1"}
    abandoned: Payload = {
        "claim_id": str(claim.id),
        "upload_id": str(upload.id),
        "failure": {"error": "UpstreamFailed", "cause": "ExtractionTimedOut"},
    }
    yield (
        lambda run: receive({**arrived, "execution_arn": run}, None),
        lambda run: record({**abandoned, "task_token": run}, None),
    )
    runner.close()


def test_each_state_the_pipeline_stores_is_announced(
    steps: tuple[Run, Run], events: InMemoryClaimEvents
) -> None:
    """To the assigned Adjuster, also when nobody could read the document."""
    receive, record = steps

    receive("run-1")
    record("run-1")

    assert [(event.state, event.assignee) for event in events.published] == [
        ("extracting", "dana"),
        ("awaiting_review", "dana"),
    ]


def test_a_run_that_changes_nothing_announces_nothing(
    steps: tuple[Run, Run], events: InMemoryClaimEvents
) -> None:
    """An event may start a second run for the same upload."""
    receive, record = steps
    record("too-early")
    receive("run-1")
    events.published.clear()

    receive("run-2")

    assert events.published == []


def test_a_step_succeeds_when_nobody_can_be_told(
    steps: tuple[Run, Run], events: InMemoryClaimEvents
) -> None:
    """Its state is stored; a retry would only do the work again."""
    events.failure = ClaimEventsFailedError(dependency="memory")

    assert steps[0]("run-1")["is_current"] is True
