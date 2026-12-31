"""What the steps count, and by which ids a run's trace is found."""

import json
import uuid
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest
from opentelemetry.sdk.trace import TracerProvider

from capstone_platform import HandlerRunner
from claims_handling.adapters import InMemoryClaims, SystemClock, Uuid7Ids
from claims_handling.application import (
    AdjusterId,
    ArrivedDocument,
    CheckExtraction,
    FinishedJob,
    OpenClaim,
    OpenClaimByUpload,
    ReceiveUpload,
    Upload,
    UploadId,
)
from claims_handling_pipeline.check_extraction import check_extraction
from claims_handling_pipeline.compose import UseCases, compose
from claims_handling_pipeline.receive_upload import receive_upload
from claims_handling_pipeline.record_extraction import record_extraction
from claims_handling_pipeline.settings import Settings
from claims_handling_pipeline.task import TaskHandler

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

    from claims_handling.domain import FieldKey, Reading


class Jobs:
    """Implements ``Extractor``: every job is as far as it was told."""

    def __init__(self, job: FinishedJob | None) -> None:
        """Answer every question with ``job``."""
        self.job = job

    async def start(self, upload: Upload, *, attempt: int) -> str:
        """Name the job after what it is for."""
        return f"{upload.id}-{attempt}"

    async def check(self, job_id: str) -> FinishedJob | None:  # noqa: ARG002 -- the port's signature (expires 2027-12-31)
        """The fixed answer."""
        return self.job

    async def read(self, results_key: str) -> Mapping[FieldKey, Reading]:  # noqa: ARG002 -- the port's signature (expires 2027-12-31)
        """An empty document."""
        empty: dict[FieldKey, Reading] = {}
        return empty


@pytest.fixture
def runner() -> Iterator[HandlerRunner]:
    """One event loop."""
    runner = HandlerRunner(max_workers=1)
    yield runner
    runner.close()


@pytest.fixture
def use_cases(
    moto: str,  # noqa: ARG001 -- building clients takes longer than a unit test may (expires 2027-12-31)
    monkeypatch: pytest.MonkeyPatch,
) -> UseCases:
    """The function's own wiring; a test replaces what it is about."""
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
    return compose(Settings())


def _counted(capsys: pytest.CaptureFixture[str]) -> dict[str, list[float]]:
    found: dict[str, list[float]] = {}
    for line in capsys.readouterr().out.splitlines():
        entry = json.loads(line)
        for directive in entry.get("_aws", {}).get("CloudWatchMetrics", ()):
            for metric in directive["Metrics"]:
                found[metric["Name"]] = entry[metric["Name"]]
    return found


@pytest.mark.parametrize(
    ("job", "counted"),
    [
        (None, {}),
        (
            FinishedJob(results_key="extraction/x", seconds=37),
            {"PagesExtracted": [3.0], "ExtractionSeconds": [37.0]},
        ),
    ],
)
def test_pages_and_time_are_counted_once_the_job_is_done(
    use_cases: UseCases,
    runner: HandlerRunner,
    capsys: pytest.CaptureFixture[str],
    job: FinishedJob | None,
    counted: dict[str, list[float]],
) -> None:
    """A run asks up to 60 times, and each page costs $0.05 only once."""
    wired = replace(use_cases, check_extraction=CheckExtraction(extractor=Jobs(job)))
    step = TaskHandler("step", check_extraction, build=lambda: (wired, runner))

    result = step({"job_id": "job-1", "pages": 3}, None)

    assert result == {"results_key": None if job is None else job.results_key}
    assert _counted(capsys) == counted


def test_a_stale_run_is_counted_and_every_run_is_found_by_its_ids(
    use_cases: UseCases, runner: HandlerRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    """The guard learns the ids from the object's key, so its event has none yet."""
    claims = InMemoryClaims()
    claim = runner.run(
        OpenClaim(claims=claims, clock=SystemClock(), ids=Uuid7Ids())(
            OpenClaimByUpload(
                caller=AdjusterId("sub"), caller_name="Dana", idempotency_key="k" * 16
            )
        )
    )
    assert claim.current_upload_id is not None
    upload = Upload(claim_id=claim.id, id=UploadId(claim.current_upload_id))
    wired = replace(
        use_cases, receive_upload=ReceiveUpload(claims=claims, clock=SystemClock())
    )
    step = TaskHandler("step", receive_upload, build=lambda: (wired, runner))
    arrived = {"key": upload.key, "version_id": "v1", "etag": "e1"}
    tracer = TracerProvider(shutdown_on_exit=False).get_tracer("layer")

    with tracer.start_as_current_span("handler") as span:
        first = step({**arrived, "execution_arn": "run-1"}, None)
    counted_first = _counted(capsys)
    again = step({**arrived, "execution_arn": "run-2"}, None)

    assert (first["is_current"], again["is_current"]) == (True, False)
    assert (counted_first, _counted(capsys)) == ({}, {"StaleRuns": [1.0]})
    attributes = dict(getattr(span, "attributes", {}))
    assert attributes["aws.xray.annotations"] == ("claim_id", "upload_id")
    assert attributes["claim_id"] == str(claim.id)
    assert attributes["upload_id"] == str(upload.id)


def _extracting(claims: InMemoryClaims, runner: HandlerRunner) -> Upload:
    """A Claim whose document is being read."""
    claim = runner.run(
        OpenClaim(claims=claims, clock=SystemClock(), ids=Uuid7Ids())(
            OpenClaimByUpload(
                caller=AdjusterId("sub"), caller_name="Dana", idempotency_key="k" * 16
            )
        )
    )
    assert claim.current_upload_id is not None
    upload = Upload(claim_id=claim.id, id=UploadId(claim.current_upload_id))
    received = ReceiveUpload(claims=claims, clock=SystemClock())
    runner.run(
        received(
            ArrivedDocument(
                key=upload.key, version_id="v1", etag="e1", execution_arn="run-1"
            )
        )
    )
    return upload


def test_an_extraction_that_failed_is_counted(
    use_cases: UseCases, runner: HandlerRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    """The run itself succeeds, so nothing else would say so."""
    claims = InMemoryClaims()
    upload = _extracting(claims, runner)
    failed = replace(use_cases.record_failed_extraction, claims=claims)
    wired = replace(use_cases, record_failed_extraction=failed)
    step = TaskHandler("step", record_extraction, build=lambda: (wired, runner))

    step(
        {
            "claim_id": str(upload.claim_id),
            "upload_id": str(upload.id),
            "task_token": "made-up",
            "failure": {"error": "UpstreamFailed", "cause": "ExtractionTimedOut"},
        },
        None,
    )

    assert _counted(capsys) == {"ExtractionsFailed": [1.0]}


@pytest.mark.parametrize(
    ("redaction", "counted"),
    [
        ({"redaction": {"key": "redacted/x", "counts": {"NAME": 2}}}, {}),
        ({"redaction": None}, {"RedactionsFailed": [1.0]}),
        # A run that started before there was such a step.
        ({}, {"RedactionsFailed": [1.0]}),
    ],
)
def test_a_document_without_a_redacted_copy_is_counted(
    use_cases: UseCases,
    runner: HandlerRunner,
    capsys: pytest.CaptureFixture[str],
    redaction: dict[str, object],
    counted: dict[str, list[float]],
) -> None:
    """The Claim reaches its Review all the same, so nothing else would say so."""
    claims = InMemoryClaims()
    upload = _extracting(claims, runner)
    recorded = replace(use_cases.record_extraction, claims=claims, extractor=Jobs(None))
    wired = replace(use_cases, record_extraction=recorded)
    step = TaskHandler("step", record_extraction, build=lambda: (wired, runner))

    step(
        {
            "claim_id": str(upload.claim_id),
            "upload_id": str(upload.id),
            "task_token": "made-up",
            "results_key": "extraction/x",
            **redaction,
        },
        None,
    )

    assert _counted(capsys) == counted


def test_a_later_step_is_found_by_the_ids_in_its_event(
    use_cases: UseCases, runner: HandlerRunner
) -> None:
    """Also when it fails, which is when someone looks."""
    ids = {"claim_id": str(uuid.uuid4()), "upload_id": str(uuid.uuid4())}
    step = TaskHandler("step", check_extraction, build=lambda: (use_cases, runner))
    tracer = TracerProvider(shutdown_on_exit=False).get_tracer("layer")

    with (
        tracer.start_as_current_span("handler") as span,
        pytest.raises(Exception, match="KeyError"),
    ):
        step(ids, None)

    assert ids.items() <= dict(getattr(span, "attributes", {})).items()
