"""The pipeline as deployed, on Floci: from an upload to the Claim's fields.

The real zip, the real state machine definition and S3's own event. Only Bedrock Data
Automation is a stand-in, reached through the SDK's standard endpoint setting.
"""

import asyncio
import io
import json
import time
import zipfile
from datetime import UTC, datetime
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
from claims_handling.adapters import SystemClock, Uuid7Ids
from claims_handling.adapters.postgres import (
    MIGRATIONS,
    QUERIES,
    PostgresClaims,
    connect,
)
from claims_handling.adapters.s3 import S3UploadGrants, connect_to_s3
from claims_handling.application import (
    AdjusterId,
    ClaimDetail,
    ClaimId,
    ClaimRequest,
    GetClaimDetail,
    GrantUpload,
    OpenClaim,
    OpenClaimByUpload,
    Upload,
)

if TYPE_CHECKING:
    from collections.abc import Generator

    from conftest import AuroraDatabase

# Four cold starts, a new Aurora cluster and one 10-second wait.
pytestmark = [pytest.mark.integration, pytest.mark.timeout(180)]

_REPO = Path(__file__).resolve().parents[5]
_ZIP = Path(__file__).resolve().parents[2] / "dist/claims-handling-pipeline-local.zip"
_DEFINITION = (
    _REPO / "infra/stacks/claims-handling/state_machines/proof-of-loss.asl.json"
)
_SHAPE = _REPO / "backend/claims-handling/core/tests/bda_documented_shape"
_GOLDEN = _REPO / "backend/tooling/evals/golden/proof-of-loss/pol-001"
_ROLE = "arn:aws:iam::000000000000:role/floci-does-not-check"
_STEPS = ("receive_upload", "start_extraction", "check_extraction", "record_extraction")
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
        deadline = time.monotonic() + 90
        while True:
            runs = self._runs.list_executions(stateMachineArn=self._state_machine_arn)[
                "executions"
            ]
            ended = [run for run in runs if run["status"] != "RUNNING"]
            if len(ended) == len(runs) >= expected:
                ended.sort(key=lambda run: run["startDate"])
                return [self._last_state(run["executionArn"]) for run in ended]
            assert time.monotonic() < deadline, [run["status"] for run in runs]
            time.sleep(0.5)

    def _last_state(self, execution_arn: str) -> str:
        events = self._runs.get_execution_history(executionArn=execution_arn)["events"]
        entered = [
            details["name"]
            for event in events
            if (details := event.get("stateEnteredEventDetails"))
        ]
        return entered[-1]


@pytest.fixture
def claims(aurora_database: AuroraDatabase) -> PostgresClaims:
    """The Claims of a migrated, empty database."""
    database = connect(
        cluster_arn=aurora_database.cluster_arn,
        secret_arn=aurora_database.secret_arn,
        database=aurora_database.name,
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
    environment = {
        "CLAIMS_HANDLING_DATABASE_CLUSTER_ARN": aurora_database.cluster_arn,
        "CLAIMS_HANDLING_DATABASE_SECRET_ARN": aurora_database.secret_arn,
        "CLAIMS_HANDLING_DATABASE_NAME": aurora_database.name,
        "CLAIMS_HANDLING_INTAKE_BUCKET": resource_name,
        "CLAIMS_HANDLING_DATA_AUTOMATION_PROJECT_ARN": "arn:project",
        "CLAIMS_HANDLING_DATA_AUTOMATION_PROFILE_ARN": "arn:profile",
        "CLAIMS_HANDLING_USER_POOL_ID": "unused",
        "AWS_ENDPOINT_URL_BEDROCK_DATA_AUTOMATION_RUNTIME": functions.url_inside_floci(
            stand_in
        ),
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
        for file in (module, *_SHAPE.glob("*.json")):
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


def _open_and_upload(claims: PostgresClaims, *, bucket: str, document: bytes) -> Upload:
    clock = SystemClock()
    claim = asyncio.run(
        OpenClaim(claims=claims, clock=clock, ids=Uuid7Ids())(
            OpenClaimByUpload(
                caller=_DANA, caller_name="Dana Reyes", idempotency_key="upload-1"
            )
        )
    )
    assert claim.current_upload_id is not None
    upload = Upload(claim_id=claim.id, id=claim.current_upload_id)
    grants = S3UploadGrants(client=connect_to_s3(region="us-east-1"), bucket=bucket)
    grant = asyncio.run(GrantUpload(grants=grants, clock=clock)(upload))
    answer = urllib3.request(
        "POST",
        grant.url,
        fields={**grant.fields, "file": ("claim.pdf", document, "application/pdf")},
    )
    assert answer.status == HTTPStatus.NO_CONTENT, answer.data
    return upload


def _one_page_pdf() -> bytes:
    """Floci reads nothing on it, and the golden PDF may be a Git LFS pointer here."""
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    pdf = io.BytesIO()
    writer.write(pdf)
    return pdf.getvalue()


def _detail(claims: PostgresClaims, claim_id: ClaimId) -> ClaimDetail:
    return asyncio.run(
        GetClaimDetail(claims=claims)(ClaimRequest(caller=_DANA, claim_id=claim_id))
    )


def test_an_uploaded_proof_of_loss_becomes_fields_exactly_once(
    pipeline: _Pipeline, claims: PostgresClaims, resource_name: str
) -> None:
    """The slice's one journey; EventBridge may deliver the same event twice."""
    upload = _open_and_upload(
        claims,
        bucket=resource_name,
        document=_one_page_pdf(),
    )

    # One run only: the extraction's own files are in the bucket by now.
    assert pipeline.finished_runs(expected=1) == ["RecordExtraction"]
    extracted = _detail(claims, upload.claim_id)
    record = json.loads((_GOLDEN / "source-record.json").read_text())
    assert extracted.claim.state == "awaiting_review"
    assert {value.key: value.normalised for value in extracted.fields} == {
        key: field["value"] for key, field in record["fields"].items()
    }

    pipeline.deliver_again(upload)

    assert pipeline.finished_runs(expected=2) == ["RecordExtraction", "Stale"]
    assert _detail(claims, upload.claim_id) == extracted
