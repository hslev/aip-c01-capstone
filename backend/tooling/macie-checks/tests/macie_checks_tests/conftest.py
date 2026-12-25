"""An account with Macie and four buckets, one of them the intake bucket."""

from typing import TYPE_CHECKING

import boto3
import pytest

from .macie_api import MacieApi, serve_macie

if TYPE_CHECKING:
    from collections.abc import Iterator

    from types_boto3_s3 import S3Client

INTAKE = "test-intake"
OTHERS = ["test-lake", "test-site", "test-state"]


@pytest.fixture
def macie(moto: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[MacieApi]:
    """The account's Macie, which every client built after this talks to."""
    assert moto
    with serve_macie() as api:
        monkeypatch.setenv("AWS_ENDPOINT_URL_MACIE2", api.url)
        api.inventory = dict.fromkeys([INTAKE, *OTHERS])
        yield api


@pytest.fixture
def s3(moto: str) -> S3Client:
    """The account's S3, with the buckets of the Region Macie is on in."""
    assert moto
    client = boto3.session.Session().client("s3")
    for name in [INTAKE, *OTHERS]:
        client.create_bucket(Bucket=name)
    return client
