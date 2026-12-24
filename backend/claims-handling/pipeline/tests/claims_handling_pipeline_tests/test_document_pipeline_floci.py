"""The pipeline as deployed, on Floci: from an upload to the submitted Review.

The real zip, the real state machine definition and S3's own event. Only Bedrock Data
Automation and Comprehend are a stand-in, reached through the SDK's standard endpoint
setting. One long module, because every test here needs the whole pipeline that it
sets up.
"""

import asyncio
import io
import json
import time
import zipfile
from datetime import UTC, date, datetime
from http import HTTPStatus
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

import boto3
import pytest
import urllib3
from pypdf import PdfWriter

from capstone_platform.migrations import apply_migrations, load_migrations
from capstone_platform.named_queries import load_queries
from claims_handling.adapters import (
    InMemoryDocumentLinks,
    InMemoryMetrics,
    SystemClock,
    Uuid7Ids,
)
from claims_handling.adapters.postgres import (
    MIGRATIONS,
    QUERIES,
    DatabaseAddress,
    PostgresClaims,
    connect,
)
from claims_handling.adapters.s3 import S3UploadGrants, connect_to_s3
from claims_handling.adapters.step_functions import (
    StepFunctionsReviewSignals,
    connect_to_step_functions,
)
from claims_handling.application import (
    AdjusterId,
    AttachProofOfLoss,
    ClaimDetail,
    ClaimId,
    ClaimRequest,
    FieldDecision,
    FieldKey,
    GetClaimDetail,
    GrantUpload,
    OpenClaim,
    OpenClaimByForm,
    OpenClaimByUpload,
    ReviewSubmission,
    SubmitReview,
    SubmittedReview,
    Upload,
)

if TYPE_CHECKING:
    from collections.abc import Generator, Mapping

    from conftest import AuroraDatabase

    from claims_handling.application import Claim

# Five cold starts, a new Aurora cluster and one 10-second wait.
pytestmark = [pytest.mark.integration, pytest.mark.timeout(180)]

_REPO = Path(__file__).resolve().parents[5]
_ZIP = Path(__file__).resolve().parents[2] / "dist/claims-handling-pipeline-local.zip"
_DEFINITION = (
    _REPO / "infra/stacks/claims-handling/state_machines/proof-of-loss.asl.json"
)
_CORE_TESTS = _REPO / "backend/claims-handling/core/tests"
_GOLDEN = _REPO / "backend/tooling/evals/golden/proof-of-loss/pol-001"
_ROLE = "arn:aws:iam::000000000000:role/floci-does-not-check"
_STEPS = (
    "receive_upload",
    "start_extraction",
    "check_extraction",
    "redact_document",
    "record_extraction",
)
_DANA = AdjusterId("dana")


class _Functions:
    """Lambdas on Floci, removed at the end: each keeps a container until then."""

    def __init__(self, prefix: str) -> None:
        self._client = boto3.session.Session().client("lambda")
        self._prefix = prefix
        self._names: list[str] = []

    def create(
        self, name: str, *, handler: str, code: bytes, environment: dict[str, str]
    ) -> str:
        """Create a function and return its ARN."""
        name = f"{self._prefix}-{name.replace('_', '-')}"
        created = self._client.create_function(
            FunctionName=name,
            Runtime="python3.14",
            Role=_ROLE,
            Handler=handler,
            Code={"ZipFile": code},
            Timeout=60,
            MemorySize=512,
            Environment={"Variables": environment},
        )
        self._names.append(name)
        return created["FunctionArn"]

    def url_inside_floci(self, function_arn: str) -> str:
        """The function's URL, as another function on Floci reaches it."""
        answer = self._client.invoke(FunctionName=function_arn, Payload=b"{}")
        floci = urlsplit(json.loads(answer["Payload"].read())["floci"])
        url = self._client.create_function_url_config(
            FunctionName=function_arn, AuthType="NONE"
        )["FunctionUrl"]
        # Floci names itself "localhost" in it, which is this machine's name for it.
        prefix = (urlsplit(url).hostname or "").removesuffix("localhost")
        return f"http://{prefix}{floci.netloc}"

    def delete(self) -> None:
        """Remove them all."""
        for name in self._names:
            self._client.delete_function(FunctionName=name)


class _Pipeline:
    """The intake bucket, and the state machine its uploads start."""

    def __init__(self, bucket: str, state_machine_arn: str) -> None:
        self._runs = boto3.session.Session().client("stepfunctions")
        self._bucket = bucket
        self._state_machine_arn = state_machine_arn

    def deliver_again(self, upload: Upload) -> None:
        """Send the event of ``upload``'s only object a second time."""
        session = boto3.session.Session()
        (version,) = session.client("s3").list_object_versions(
            Bucket=self._bucket, Prefix=upload.key
        )["Versions"]
        detail = {
            "bucket": {"name": self._bucket},
            "object": {
                "key": upload.key,
                "version-id": version.get("VersionId"),
                "etag": version.get("ETag", "").strip('"'),
            },
        }
        session.client("events").put_events(
            Entries=[
                {
                    "Source": "aws.s3",
                    "DetailType": "Object Created",
                    "Detail": json.dumps(detail),
                }
            ]
        )

    def finished_runs(self, *, expected: int) -> list[str]:
        """The last state of every run, oldest first, once ``expected`` have ended."""
        return [states[-1] for states in self.ended_runs(expected=expected)]

    def ended_runs(self, *, expected: int) -> list[list[str]]:
        """The states every run went through, oldest first."""
        deadline = time.monotonic() + 90
        while True:
            runs = self._runs.list_executions(stateMachineArn=self._state_machine_arn)[
                "executions"
            ]
            ended = [run for run in runs if run["status"] != "RUNNING"]
            if len(ended) == len(runs) >= expected:
                ended.sort(key=lambda run: run["startDate"])
                return [self._states(run["executionArn"]) for run in ended]
            assert time.monotonic() < deadline, [run["status"] for run in runs]
            time.sleep(0.5)

    def _states(self, execution_arn: str) -> list[str]:
        events = self._runs.get_execution_history(executionArn=execution_arn)["events"]
        return [
            details["name"]
            for event in events
            if (details := event.get("stateEnteredEventDetails"))
        ]


@pytest.fixture
def claims(aurora_database: AuroraDatabase) -> PostgresClaims:
    """The Claims of a migrated, empty database."""
    database = connect(
        boto3.session.Session(),
        DatabaseAddress(
            cluster_arn=aurora_database.cluster_arn,
            secret_arn=aurora_database.secret_arn,
            name=aurora_database.name,
        ),
        concurrency=1,
    )
    asyncio.run(
        apply_migrations(
            database, load_migrations(MIGRATIONS), now=lambda: datetime.now(UTC)
        )
    )
    return PostgresClaims(database=database, queries=load_queries(QUERIES))


@pytest.fixture
def functions(floci: str, resource_name: str) -> Generator[_Functions]:  # noqa: ARG001 -- points boto3 at Floci (expires 2027-12-31)
    """Creates this test's Lambdas."""
    created = _Functions(resource_name)
    yield created
    created.delete()


@pytest.fixture
def pipeline(
    functions: _Functions,
    claims: PostgresClaims,  # noqa: ARG001 -- migrates the database (expires 2027-12-31)
    aurora_database: AuroraDatabase,
    resource_name: str,
) -> _Pipeline:
    """The pipeline as infra/stacks/claims-handling sets it up."""
    stand_in = functions.create(
        "bda",
        handler="data_automation_stand_in.handler",
        code=_stand_in_zip(),
        environment={},
    )
    stand_in_url = functions.url_inside_floci(stand_in)
    environment = {
        "CLAIMS_HANDLING_DATABASE_CLUSTER_ARN": aurora_database.cluster_arn,
        "CLAIMS_HANDLING_DATABASE_SECRET_ARN": aurora_database.secret_arn,
        "CLAIMS_HANDLING_DATABASE_NAME": aurora_database.name,
        "CLAIMS_HANDLING_INTAKE_BUCKET": resource_name,
        "CLAIMS_HANDLING_DATA_AUTOMATION_PROJECT_ARN": "arn:project",
        "CLAIMS_HANDLING_DATA_AUTOMATION_PROFILE_ARN": "arn:profile",
        "CLAIMS_HANDLING_USER_POOL_ID": "unused",
        "AWS_ENDPOINT_URL_BEDROCK_DATA_AUTOMATION_RUNTIME": stand_in_url,
        "AWS_ENDPOINT_URL_COMPREHEND": stand_in_url,
    }
    definition = _DEFINITION.read_text()
    for step in _STEPS:
        arn = functions.create(
            step,
            handler=f"claims_handling_pipeline.{step}.handler",
            code=_ZIP.read_bytes(),
            environment=environment,
        )
        definition = definition.replace(f"${{{step}_arn}}", arn)

    session = boto3.session.Session()
    state_machine_arn = session.client("stepfunctions").create_state_machine(
        name=resource_name, definition=definition, roleArn=_ROLE
    )["stateMachineArn"]
    _start_runs_from(resource_name, state_machine_arn=state_machine_arn)
    return _Pipeline(resource_name, state_machine_arn)


def _stand_in_zip() -> bytes:
    module = Path(__file__).with_name("data_automation_stand_in.py")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        answers = [
            *(_CORE_TESTS / "bda_recorded").glob("*.json"),
            *(_CORE_TESTS / "from_aws_docs").glob("*.json"),
        ]
        for file in (module, *answers):
            archive.write(file, file.name)
    return buffer.getvalue()


def _start_runs_from(bucket: str, *, state_machine_arn: str) -> None:
    # The stack's own bucket, rule and target; its plan tests pin the same pattern.
    session = boto3.session.Session()
    s3 = session.client("s3")
    s3.create_bucket(Bucket=bucket)
    s3.put_bucket_versioning(
        Bucket=bucket, VersioningConfiguration={"Status": "Enabled"}
    )
    s3.put_bucket_notification_configuration(
        Bucket=bucket, NotificationConfiguration={"EventBridgeConfiguration": {}}
    )
    events = session.client("events")
    events.put_rule(
        Name=bucket,
        EventPattern=json.dumps(
            {
                "source": ["aws.s3"],
                "detail-type": ["Object Created"],
                "detail": {
                    "bucket": {"name": [bucket]},
                    "object": {"key": [{"prefix": "claims/"}]},
                },
            }
        ),
    )
    events.put_targets(
        Rule=bucket,
        Targets=[
            {
                "Id": "proof-of-loss",
                "Arn": state_machine_arn,
                "RoleArn": _ROLE,
                "InputTransformer": {
                    "InputPathsMap": {
                        "key": "$.detail.object.key",
                        "version_id": "$.detail.object.version-id",
                        "etag": "$.detail.object.etag",
                    },
                    "InputTemplate": '{"key": <key>, "version_id": <version_id>, '
                    '"etag": <etag>}',
                },
            }
        ],
    )


def _open_and_upload(
    claims: PostgresClaims, *, bucket: str, document: bytes, key: str = "upload-1"
) -> Upload:
    clock = SystemClock()
    claim = asyncio.run(
        OpenClaim(claims=claims, clock=clock, ids=Uuid7Ids())(
            OpenClaimByUpload(
                caller=_DANA, caller_name="Dana Reyes", idempotency_key=key
            )
        )
    )
    assert claim.current_upload_id is not None
    upload = Upload(claim_id=claim.id, id=claim.current_upload_id)
    _send(upload, bucket=bucket, document=document)
    return upload


def _send(upload: Upload, *, bucket: str, document: bytes) -> None:
    grants = S3UploadGrants(
        client=connect_to_s3(boto3.session.Session(region_name="us-east-1")),
        bucket=bucket,
    )
    grant = asyncio.run(GrantUpload(grants=grants, clock=SystemClock())(upload))
    answer = urllib3.request(
        "POST",
        grant.url,
        fields={**grant.fields, "file": ("claim.pdf", document, "application/pdf")},
    )
    assert answer.status == HTTPStatus.NO_CONTENT, answer.data


def _open_by_form(
    claims: PostgresClaims, *, opener: str, policy_number: str, date_of_loss: str
) -> Claim:
    return asyncio.run(
        OpenClaim(claims=claims, clock=SystemClock(), ids=Uuid7Ids())(
            OpenClaimByForm(
                caller=AdjusterId(opener.lower()),
                caller_name=opener,
                idempotency_key=f"{opener}-form",
                policy_number=policy_number,
                date_of_loss=date.fromisoformat(date_of_loss),
                region="FL",
            )
        )
    )


def _attach(claims: PostgresClaims, claim_id: ClaimId) -> Upload:
    """Take the next document for a Claim, as the API does; ``_send`` uploads it."""
    attached = asyncio.run(
        AttachProofOfLoss(
            claims=claims,
            signals=_signals(),
            metrics=InMemoryMetrics(),
            clock=SystemClock(),
            ids=Uuid7Ids(),
        )(ClaimRequest(caller=_DANA, claim_id=claim_id))
    )
    assert attached.signal_failures == ()
    return attached.upload


def _signals() -> StepFunctionsReviewSignals:
    return StepFunctionsReviewSignals(
        client=connect_to_step_functions(boto3.session.Session(region_name="us-east-1"))
    )


def _one_page_pdf(*, title: str = "") -> bytes:
    """Floci reads nothing on it, and the golden PDF may be a Git LFS pointer here."""
    writer = PdfWriter()
    writer.add_metadata({"/Title": title})
    writer.add_blank_page(width=612, height=792)
    pdf = io.BytesIO()
    writer.write(pdf)
    return pdf.getvalue()


def _detail(claims: PostgresClaims, claim_id: ClaimId) -> ClaimDetail:
    get_detail = GetClaimDetail(
        claims=claims, links=InMemoryDocumentLinks(), clock=SystemClock()
    )
    return asyncio.run(get_detail(ClaimRequest(caller=_DANA, claim_id=claim_id)))


def _redacted_copies(bucket: str) -> dict[str, str]:
    s3 = boto3.session.Session().client("s3")
    found = s3.list_objects_v2(Bucket=bucket, Prefix="redacted/").get("Contents", [])
    keys = [entry.get("Key", "") for entry in found]
    return {
        key: s3.get_object(Bucket=bucket, Key=key)["Body"].read().decode()
        for key in keys
    }


def _once_awaiting_review(claims: PostgresClaims, claim_id: ClaimId) -> ClaimDetail:
    deadline = time.monotonic() + 90
    while (detail := _detail(claims, claim_id)).claim.state != "awaiting_review":
        assert time.monotonic() < deadline, detail.claim.state
        time.sleep(0.5)
    return detail


def _submit(
    claims: PostgresClaims, claim_id: ClaimId, corrections: Mapping[str, str]
) -> SubmittedReview:
    submit = SubmitReview(
        claims=claims,
        signals=_signals(),
        metrics=InMemoryMetrics(),
        clock=SystemClock(),
    )
    decisions = tuple(
        FieldDecision(key=key, correction=corrections.get(key.value))
        for key in FieldKey
    )
    return asyncio.run(
        submit(
            ReviewSubmission(
                caller=_DANA,
                claim_id=claim_id,
                decisions=decisions,
                is_duplicate_acknowledged=True,
            )
        )
    )


def test_an_uploaded_proof_of_loss_is_read_once_and_reviewed(
    pipeline: _Pipeline, claims: PostgresClaims, resource_name: str
) -> None:
    """The journey of nearly every Claim; EventBridge may deliver an event twice."""
    upload = _open_and_upload(
        claims,
        bucket=resource_name,
        document=_one_page_pdf(),
    )

    extracted = _once_awaiting_review(claims, upload.claim_id)
    record = json.loads((_GOLDEN / "source-record.json").read_text())
    assert {value.key: value.normalised for value in extracted.fields} == {
        key: field["value"] for key, field in record["fields"].items()
    }
    assert not extracted.claim.has_redaction_failed
    ((key, redacted),) = _redacted_copies(resource_name).items()
    assert key == upload.redacted_key
    printed = {
        name: field["printed"]
        for name, field in record["fields"].items()
        if field["pii"] is not None
    }
    assert [name for name, value in printed.items() if value in redacted] == []
    assert record["fields"]["date_of_loss"]["printed"] in redacted

    submitted = _submit(claims, upload.claim_id, {"phone": "(239) 555-0199"})

    assert submitted.signal_failure is None
    # One run only: the extraction's own files are in the bucket by now.
    assert pipeline.finished_runs(expected=1) == ["Reviewed"]
    reviewed = _detail(claims, upload.claim_id)
    assert reviewed.claim.state == "reviewed"
    assert reviewed.fields == extracted.fields
    assert {f.key: f.value for f in reviewed.reviewed}[FieldKey.PHONE] == "2395550199"

    pipeline.deliver_again(upload)

    assert pipeline.finished_runs(expected=2) == ["Reviewed", "Stale"]
    assert _detail(claims, upload.claim_id).reviewed == reviewed.reviewed


def test_a_proof_of_loss_nobody_can_read_is_reviewed_by_hand(
    pipeline: _Pipeline, claims: PostgresClaims, resource_name: str
) -> None:
    """No failure leaves a Claim in Extracting."""
    typed = {
        "policy_number": "TX87654321",
        "policyholder_name": "Marisol Vance",
        "property_state": "TX",
        "date_of_loss": "2026-04-29",
        "net_amount_claimed": "60790.55",
    }
    outcomes = []
    for number, document in enumerate(
        (b"not a pdf", _one_page_pdf(title="PlantedFailure")), start=1
    ):
        upload = _open_and_upload(
            claims, bucket=resource_name, document=document, key=f"upload-{number}"
        )
        failed = _once_awaiting_review(claims, upload.claim_id)
        assert failed.fields == ()
        assert _submit(claims, upload.claim_id, typed).signal_failure is None
        states = pipeline.ended_runs(expected=number)[-1]
        assert states[-2:] == ["RecordFailure", "Reviewed"]
        assert _detail(claims, upload.claim_id).claim.state == "reviewed"
        outcomes.append((failed.failure, states.count("StartExtraction")))

    # The second one's job was given another chance, once.
    assert outcomes == [("not_a_pdf", 1), ("failed", 2)]


def test_a_failed_redaction_still_reaches_review_with_its_fields(
    pipeline: _Pipeline, claims: PostgresClaims, resource_name: str
) -> None:
    """The Adjuster needs the fields, and nothing half-masked may be left behind."""
    upload = _open_and_upload(
        claims,
        bucket=resource_name,
        document=_one_page_pdf(title="PlantedRedactionFailure"),
    )

    detail = _once_awaiting_review(claims, upload.claim_id)

    assert detail.claim.has_redaction_failed
    assert (detail.failure, len(detail.fields)) == (None, len(FieldKey))
    assert _redacted_copies(resource_name) == {}
    assert _submit(claims, upload.claim_id, {}).signal_failure is None
    assert pipeline.ended_runs(expected=1)[-1][-3:] == [
        "RedactDocument",
        "RecordExtraction",
        "Reviewed",
    ]


def test_a_replaced_document_ends_its_run_and_counts_for_nothing(
    pipeline: _Pipeline, claims: PostgresClaims, resource_name: str
) -> None:
    """Whether it could be read or not, and also when its event comes again."""
    colleagues = _open_by_form(
        claims, opener="Sam", policy_number="PN38311873", date_of_loss="2024-09-26"
    )
    claim = _open_by_form(
        claims, opener="Dana", policy_number="FL12345678", date_of_loss="2026-04-30"
    )
    assert _detail(claims, claim.id).claim.likely_duplicate is None

    unreadable = _attach(claims, claim.id)
    _send(unreadable, bucket=resource_name, document=b"not a pdf")
    _once_awaiting_review(claims, claim.id)
    first = _attach(claims, claim.id)
    assert pipeline.ended_runs(expected=1)[-1][-2:] == ["RecordFailure", "Superseded"]
    pipeline.deliver_again(unreadable)
    assert pipeline.finished_runs(expected=2) == ["Superseded", "Stale"]

    _send(first, bucket=resource_name, document=_one_page_pdf())
    _once_awaiting_review(claims, claim.id)
    second = _attach(claims, claim.id)
    assert pipeline.ended_runs(expected=3)[-1][-2:] == [
        "RecordExtraction",
        "Superseded",
    ]
    reopened = _detail(claims, claim.id)
    assert (reopened.claim.state, len(reopened.fields)) == ("opened", 3)

    _send(second, bucket=resource_name, document=_one_page_pdf())
    extracted = _once_awaiting_review(claims, claim.id)
    # Found by what the document says; the form names another loss.
    assert extracted.claim.likely_duplicate is not None
    assert extracted.claim.likely_duplicate.number == colleagues.number
    _submit(claims, claim.id, {})
    assert pipeline.finished_runs(expected=4)[-1] == "Reviewed"
