"""The `integration` tier reaches Floci through plain boto3 env wiring.

The ``floci`` fixture (root ``conftest.py``) points ``AWS_ENDPOINT_URL`` at this
worker's Floci container, or at the one named by ``FLOCI_ENDPOINT``, so a client
built the way production builds it (no endpoint argument) talks to Floci.
"""

import os
import re
import subprocess
import sys
import uuid

import boto3
import pytest
import yaml

from repo_checks.repo import repo_root

COMPOSE_FILE = repo_root() / "compose.floci.yaml"
_DIGEST_PINNED = re.compile(r"^[^@\s]+:[^@\s]+@sha256:[0-9a-f]{64}$")


class _DocumentStore:
    """Adapter-shaped: builds its client with no endpoint, as production does."""

    def __init__(self, bucket: str) -> None:
        self._bucket = bucket
        self._s3 = boto3.session.Session().client("s3")

    def put(self, key: str, body: bytes) -> None:
        self._s3.put_object(Bucket=self._bucket, Key=key, Body=body)

    def get(self, key: str) -> bytes:
        body = self._s3.get_object(Bucket=self._bucket, Key=key)["Body"].read()
        assert isinstance(body, bytes)  # boto3 ships no types
        return body


@pytest.mark.integration
@pytest.mark.usefixtures("floci")
def test_adapter_client_without_endpoint_setting_talks_to_floci(
    resource_name: str,
) -> None:
    """Default boto3 settings plus the harness's env are all Floci needs (#33)."""
    bucket = resource_name
    boto3.session.Session().client("s3").create_bucket(Bucket=bucket)
    store = _DocumentStore(bucket)

    store.put("claim-1.pdf", b"%PDF")

    assert store.get("claim-1.pdf") == b"%PDF"


@pytest.mark.integration
def test_a_run_with_floci_endpoint_reuses_that_container(floci: str) -> None:
    """With FLOCI_ENDPOINT set, a run creates its resources in that container."""
    inner_run = uuid.uuid4().hex[:8]
    sample = f"{__file__}::test_adapter_client_without_endpoint_setting_talks_to_floci"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST_", "COV_"))}
    env["FLOCI_ENDPOINT"] = floci
    env["TEST_RUN_ID"] = inner_run

    run = subprocess.run(  # noqa: S603 -- fixed argv: this interpreter running pytest (expires 2027-06-30)
        [sys.executable, "-m", "pytest", "-n0", "-p", "no:randomly", "-q", sample],
        cwd=repo_root(),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert run.returncode == 0, run.stdout + run.stderr
    buckets = boto3.session.Session().client("s3").list_buckets()["Buckets"]
    assert any(b["Name"].startswith(f"it-{inner_run}-") for b in buckets)


def test_floci_images_are_pinned_by_digest() -> None:
    """Every image the integration tier pulls is fixed to one exact build (#29)."""
    services = yaml.safe_load(COMPOSE_FILE.read_text())["services"]

    images = {name: service["image"] for name, service in services.items()}

    assert images, "no images in compose.floci.yaml"
    unpinned = {n: i for n, i in images.items() if not _DIGEST_PINNED.match(i)}
    assert unpinned == {}
