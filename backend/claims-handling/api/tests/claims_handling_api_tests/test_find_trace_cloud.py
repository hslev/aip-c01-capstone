"""The trace of a real request is found by its Claim (#170, ADR 0002).

Run it with `mise run //backend/claims-handling/api:test:cloud`. Besides what
`test_open_claim_cloud.py` needs, it needs credentials that may call
xray:GetTraceSummaries. Each run leaves one Claim, assigned to the evals user.
"""

import time
import uuid
from datetime import UTC, datetime, timedelta
from http import HTTPMethod, HTTPStatus

import boto3
import pytest

from .deployed_site import sign_in_as_evals_adjuster

pytestmark = pytest.mark.cloud

# The tier's own limit is 300 s, and waking Aurora comes out of it too.
_INDEXING_S = 180


def _traces_of(claim_id: str, *, since: datetime) -> set[str]:
    """The search that DEVS.md gives for following one Claim."""
    pages = (
        boto3.session.Session()
        .client("xray")
        .get_paginator("get_trace_summaries")
        .paginate(
            StartTime=since,
            EndTime=datetime.now(UTC),
            FilterExpression=f'annotation[claim_id] = "{claim_id}"',
        )
    )
    return {
        summary.get("Id", "") for page in pages for summary in page["TraceSummaries"]
    }


def test_a_request_is_found_by_its_claim_id() -> None:
    """Asks again until found: X-Ray samples, so a single request may have no trace."""
    client = sign_in_as_evals_adjuster()
    # X-Ray searches by when a trace started, and clocks differ a little.
    since = datetime.now(UTC) - timedelta(minutes=1)
    opened = client.open_claim(key=str(uuid.uuid4()))
    assert opened.status == HTTPStatus.CREATED, opened.json
    claim_id = opened.json["claim_id"]

    deadline = time.monotonic() + _INDEXING_S
    while not _traces_of(claim_id, since=since):
        assert time.monotonic() < deadline, "no trace has this claim_id"
        read = client.send(HTTPMethod.GET, f"/claims/{claim_id}")
        assert read.status == HTTPStatus.OK, read.json
        time.sleep(5)
