"""An Adjuster opens and reviews Claims on the deployed site's own origin (#109-#115).

Run it with `mise run //backend/claims-handling/api:test:cloud`. Needs the applied
foundation, claims-handling and web stacks, the evals user
(`mise run //infra:users:evals-adjuster`), and credentials that may read SSM
parameters, call cognito-idp:AdminInitiateAuth on the pool, list and describe Step
Functions runs, and read redacted/ in the intake bucket. Each run leaves four Claims,
assigned to the evals user, and pays Bedrock Data Automation and Comprehend for one
page.
"""

import json
import re
import time
import uuid
from http import HTTPMethod, HTTPStatus
from pathlib import Path
from typing import Any

import boto3
import pytest
import urllib3

from .deployed_site import (
    ENVIRONMENT,
    base_url,
    intake_bucket,
    sign_in_as_evals_adjuster,
)
from .http_journey import (
    Answer,
    HttpClient,
    attach_document,
    open_a_claim_and_find_it,
    refuses_a_request_without_a_token,
    review_by_hand,
    submit_review,
)

pytestmark = pytest.mark.cloud

# claimgen's synthetic document, next to the truth it was drawn from.
_REPO = Path(__file__).resolve().parents[5]
_GOLDEN = _REPO / "backend/tooling/evals/golden/proof-of-loss/pol-001"
# A run takes about half a minute. The tier's own limit is 300 s.
_EXTRACTION_S = 180


@pytest.fixture
def client() -> HttpClient:
    """An ordinary Adjuster, signed in."""
    return sign_in_as_evals_adjuster()


def test_an_adjuster_opens_a_claim_and_finds_it(client: HttpClient) -> None:
    """Every part of the slice, deployed: CloudFront, gateway, Lambda and Aurora."""
    open_a_claim_and_find_it(client)


def _wait_until_extracted(client: HttpClient, claim_id: str) -> Answer:
    """Ask for the Claim as its page does, until its fields are there or time is up."""
    deadline = time.monotonic() + _EXTRACTION_S
    while True:
        answer = client.send(HTTPMethod.GET, f"/claims/{claim_id}")
        if answer.json.get("state") == "awaiting_review" or time.monotonic() > deadline:
            return answer
        time.sleep(5)


def _open_by_upload(client: HttpClient, content: bytes) -> str:
    opened = client.open_claim(key=str(uuid.uuid4()), body={"opened_by": "upload"})
    assert opened.status == HTTPStatus.CREATED, opened.json
    _send(opened.json["upload"], content)
    return str(opened.json["claim_id"])


def _send(grant: dict[str, Any], content: bytes) -> None:
    form = {**grant["fields"], "file": ("claim.pdf", content, "application/pdf")}
    sent = urllib3.request("POST", grant["url"], fields=form)
    assert sent.status == HTTPStatus.NO_CONTENT, sent.data


def _run_ends(claim_id: str, *, about: str = "") -> str:
    """How a Claim's only run ended, or the one whose input also has ``about``.

    Only real IAM shows if the API may tell it.
    """
    session = boto3.session.Session()
    runs = session.client("stepfunctions")
    # Built, not looked up: listing state machines can't be limited to this project.
    account = session.client("sts").get_caller_identity()["Account"]
    machine = (
        f"arn:aws:states:{session.region_name}:{account}:stateMachine:"
        f"aip-c01-capstone-{ENVIRONMENT}-claims-handling-proof-of-loss"
    )
    # Newest first, and other tests start few.
    found = [
        run["executionArn"]
        for run in runs.list_executions(stateMachineArn=machine, maxResults=50)[
            "executions"
        ]
        if f"{claim_id}/proof-of-loss/{about}"
        in runs.describe_execution(executionArn=run["executionArn"]).get("input", "")
    ]
    assert len(found) == 1
    deadline = time.monotonic() + 30
    while (
        status := runs.describe_execution(executionArn=found[0])["status"]
    ) == "RUNNING" and time.monotonic() < deadline:
        time.sleep(1)
    return status


def _redacted_copy(claim: dict[str, Any]) -> str:
    key = f"redacted/{claim['claim_id']}/{claim['upload_id']}.txt"
    s3 = boto3.session.Session().client("s3")
    copy = s3.get_object(Bucket=intake_bucket(), Key=key)["Body"].read().decode()
    # A value broken across two lines is still readable.
    return " ".join(copy.split())


def _holds(text: str, value: str) -> bool:
    # A whole word: the state's two letters are also in "FLOOD".
    return re.search(rf"(?<!\w){re.escape(value)}(?!\w)", text) is not None


def test_an_uploaded_proof_of_loss_is_read_as_its_source_record_says_and_reviewed(
    client: HttpClient,
) -> None:
    """The only test with the real Bedrock Data Automation and the real Comprehend."""
    source = json.loads((_GOLDEN / "source-record.json").read_bytes())["fields"]
    pdf = (_GOLDEN / "document.pdf").read_bytes()
    assert pdf.startswith(b"%PDF"), (
        "a Git LFS pointer, not the document: run"
        " `git lfs pull --include='backend/tooling/evals/golden/**'`"
    )

    claim_id = _open_by_upload(client, pdf)
    claim = _wait_until_extracted(client, claim_id)

    assert claim.json["state"] == "awaiting_review"
    truth = {field: known["value"] for field, known in source.items()}
    read = {field["field"]: field["normalised"] for field in claim.json["fields"]}
    assert read == truth
    shown = urllib3.request("GET", claim.json["document"]["url"])
    assert shown.data == pdf
    assert claim.json["redaction_failed"] is False
    redacted = _redacted_copy(claim.json)
    labelled = {name: known for name, known in source.items() if known["pii"]}
    left = [
        name
        for name, known in labelled.items()
        if _holds(redacted, known["printed"]) or _holds(redacted, known["value"])
    ]
    # Names of fields only: a failure is printed in CI's log.
    assert (len(labelled), left) == (8, [])
    assert _holds(redacted, source["date_of_loss"]["printed"])

    submitted = submit_review(client, claim_id, {"phone": "(239) 555-0199"})

    assert submitted.status == HTTPStatus.OK, submitted.json
    reviewed = client.send(HTTPMethod.GET, f"/claims/{claim_id}").json
    assert reviewed["state"] == "reviewed"
    assert {field["field"]: field["value"] for field in reviewed["reviewed"]} == {
        **truth,
        "phone": "2395550199",
    }
    assert _run_ends(claim_id) == "SUCCEEDED"


def test_a_file_nobody_can_read_is_reviewed_by_hand(client: HttpClient) -> None:
    """Costs no extraction: the check before it refuses the file."""
    claim_id = _open_by_upload(client, b"not a pdf")
    _wait_until_extracted(client, claim_id)

    review_by_hand(client, claim_id, failure="not_a_pdf")

    assert _run_ends(claim_id) == "SUCCEEDED"


def test_a_document_is_attached_to_a_form_and_replaced(client: HttpClient) -> None:
    """Costs no extraction either. The first run must end, not fail."""
    claim_id = client.open_claim(key=str(uuid.uuid4())).json["claim_id"]
    first = attach_document(client, claim_id)
    _send(first, b"not a pdf")
    unread = _wait_until_extracted(client, claim_id).json
    assert (unread["state"], unread["upload_id"]) == (
        "awaiting_review",
        first["upload_id"],
    )

    second = attach_document(client, claim_id)

    assert _run_ends(claim_id, about=first["upload_id"]) == "SUCCEEDED"
    _send(second, b"not a pdf either")
    _wait_until_extracted(client, claim_id)
    typed = {"policyholder_name": "Marisol Vance", "net_amount_claimed": "1.00"}
    submitted = submit_review(client, claim_id, typed)
    assert submitted.status == HTTPStatus.OK, submitted.json
    assert _run_ends(claim_id, about=second["upload_id"]) == "SUCCEEDED"


def test_nobody_gets_in_without_a_token() -> None:
    """The site's origin is public, and so is this path."""
    refuses_a_request_without_a_token(base_url())
