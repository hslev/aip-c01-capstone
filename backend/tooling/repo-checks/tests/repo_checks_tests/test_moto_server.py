"""Adapter tests reach moto over HTTP through plain boto3 env wiring.

The ``moto`` fixture (root ``conftest.py``) points ``AWS_ENDPOINT_URL`` at this
worker's ``ThreadedMotoServer`` and resets its state, so a client built the way
production builds it (no endpoint argument) talks to moto, never to AWS.
"""

import boto3
import pytest


@pytest.mark.usefixtures("moto")
def test_adapter_client_without_endpoint_setting_talks_to_moto() -> None:
    """Production code needs no test-only endpoint wiring to be tested on moto."""
    s3 = boto3.session.Session().client("s3")
    s3.create_bucket(Bucket="claim-documents")
    s3.put_object(Bucket="claim-documents", Key="claim-1.pdf", Body=b"%PDF")

    body = s3.get_object(Bucket="claim-documents", Key="claim-1.pdf")["Body"].read()

    assert body == b"%PDF"


@pytest.mark.usefixtures("moto")
@pytest.mark.parametrize("attempt", [1, 2])
def test_each_test_starts_from_an_empty_moto(attempt: int) -> None:
    """Tests can run in any order, as no state leaks between them."""
    s3 = boto3.session.Session().client("s3")

    assert s3.list_buckets()["Buckets"] == [], f"state leaked into attempt {attempt}"

    s3.create_bucket(Bucket="claim-documents")
