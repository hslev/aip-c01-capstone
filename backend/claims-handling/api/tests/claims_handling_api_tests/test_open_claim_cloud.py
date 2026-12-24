"""An Adjuster opens Claims on the deployed site's own origin (#109, #110).

Run it with `mise run //backend/claims-handling/api:test:cloud`. Needs the applied
foundation, claims-handling and web stacks, the evals user
(`mise run //infra:users:evals-adjuster`), and credentials that may read SSM
parameters and call cognito-idp:AdminInitiateAuth on the pool. Each run leaves two
Claims, assigned to the evals user, and pays Bedrock Data Automation for one page.
"""

import json
import os
import time
import uuid
from http import HTTPMethod, HTTPStatus
from pathlib import Path
from typing import TYPE_CHECKING

import boto3
import pytest
import urllib3

from .http_journey import (
    Answer,
    HttpClient,
    open_a_claim_and_find_it,
    refuses_a_request_without_a_token,
)

if TYPE_CHECKING:
    from types_boto3_ssm import SSMClient

pytestmark = pytest.mark.cloud

ENVIRONMENT = os.environ.get("CLAIMS_HANDLING_TEST_ENVIRONMENT", "dev")
PREFIX = f"/aip-c01-capstone/{ENVIRONMENT}"
# claimgen's synthetic document, next to the truth it was drawn from.
_REPO = Path(__file__).resolve().parents[5]
_GOLDEN = _REPO / "backend/tooling/evals/golden/proof-of-loss/pol-001"
# A run takes about half a minute. The tier's own limit is 300 s.
_EXTRACTION_S = 180


def _parameter(ssm: SSMClient, key: str) -> str:
    response = ssm.get_parameter(Name=f"{PREFIX}/{key}", WithDecryption=True)
    return response["Parameter"].get("Value", "")


@pytest.fixture
def ssm() -> SSMClient:
    """Reads what the stacks published."""
    return boto3.session.Session().client("ssm")


@pytest.fixture
def base_url(ssm: SSMClient) -> str:
    """The API as a browser reaches it: through the site's CloudFront."""
    return f"{_parameter(ssm, 'web/site-url')}/api"


@pytest.fixture
def token(ssm: SSMClient) -> str:
    """An ID token of the evals user, an ordinary Adjuster."""
    response = (
        boto3.session.Session()
        .client("cognito-idp")
        .admin_initiate_auth(
            UserPoolId=_parameter(ssm, "foundation/user-pool-id"),
            ClientId=_parameter(ssm, "foundation/machine-client-id"),
            AuthFlow="ADMIN_USER_PASSWORD_AUTH",
            AuthParameters={
                "USERNAME": "evals-adjuster",
                "PASSWORD": _parameter(ssm, "evals/adjuster-password"),
            },
        )
    )
    return response["AuthenticationResult"].get("IdToken", "")


def test_an_adjuster_opens_a_claim_and_finds_it(base_url: str, token: str) -> None:
    """Every part of the slice, deployed: CloudFront, gateway, Lambda and Aurora."""
    open_a_claim_and_find_it(HttpClient(base_url=base_url, token=token))


def _wait_until_extracted(client: HttpClient, claim_id: str) -> Answer:
    """Ask for the Claim as its page does, until its fields are there or time is up."""
    deadline = time.monotonic() + _EXTRACTION_S
    while True:
        answer = client.send(HTTPMethod.GET, f"/claims/{claim_id}")
        if answer.json.get("state") == "awaiting_review" or time.monotonic() > deadline:
            return answer
        time.sleep(5)


def test_an_uploaded_proof_of_loss_is_read_as_its_source_record_says(
    base_url: str, token: str
) -> None:
    """The only test in which the real Bedrock Data Automation reads the blueprint."""
    client = HttpClient(base_url=base_url, token=token)
    source = json.loads((_GOLDEN / "source-record.json").read_bytes())["fields"]
    pdf = (_GOLDEN / "document.pdf").read_bytes()
    assert pdf.startswith(b"%PDF"), (
        "a Git LFS pointer, not the document: run"
        " `git lfs pull --include='backend/tooling/evals/golden/**'`"
    )
    document = ("claim.pdf", pdf, "application/pdf")

    opened = client.open_claim(key=str(uuid.uuid4()), body={"opened_by": "upload"})
    assert opened.status == HTTPStatus.CREATED, opened.json
    grant = opened.json["upload"]
    form = {**grant["fields"], "file": document}
    sent = urllib3.request("POST", grant["url"], fields=form)
    assert sent.status == HTTPStatus.NO_CONTENT, sent.data
    claim = _wait_until_extracted(client, opened.json["claim_id"])

    assert claim.json["state"] == "awaiting_review"
    read = {field["field"]: field["normalised"] for field in claim.json["fields"]}
    assert read == {field: truth["value"] for field, truth in source.items()}


def test_nobody_gets_in_without_a_token(base_url: str) -> None:
    """The site's origin is public, and so is this path."""
    refuses_a_request_without_a_token(base_url)
