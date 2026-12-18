"""Repo-wide test harness: tiers, the AWS credential guard and the moto server.

pytest finds this file because the repo root is the rootdir (the root
``pyproject.toml`` holds ``[tool.pytest]``), so every package's tests get the
same behaviour. Decisions: #33; tickets #46 (harness, moto) and #47 (Floci).
"""

import http
import http.client
import os
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

import pytest
import yaml
from hypothesis import settings

if TYPE_CHECKING:
    from collections.abc import Iterator

# Unmarked tests are `unit`. Each value is that tier's per-test timeout (seconds).
TIER_TIMEOUTS = {"integration": 60, "cloud": 300, "eval": 900}
# Plain `unit` is 1 s (`timeout` in pyproject.toml). 5 s flaked under a full
# parallel `check` (importing moto/Flask + server start under load, #46/#50).
UNIT_TIMEOUT_WITH_MOTO = 30

DUMMY_CREDENTIALS = {"AWS_ACCESS_KEY_ID": "testing", "AWS_SECRET_ACCESS_KEY": "testing"}
# Any of these set to a non-dummy value means real credentials are reachable.
_CREDENTIAL_VARS = (
    "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY",
    "AWS_SESSION_TOKEN",
    "AWS_SECURITY_TOKEN",
    "AWS_WEB_IDENTITY_TOKEN_FILE",
    "AWS_ROLE_ARN",
    "AWS_CONTAINER_CREDENTIALS_RELATIVE_URI",
    "AWS_CONTAINER_CREDENTIALS_FULL_URI",
    "AWS_CONTAINER_AUTHORIZATION_TOKEN",
)
DUMMY_REGION = "us-east-1"
# Nothing listens on the discard port, so an AWS call from a test that didn't
# ask for moto (or Floci) fails at once instead of reaching anything.
_UNREACHABLE_ENDPOINT = "http://127.0.0.1:9"

# The pinned Floci images and env, shared with `mise run floci:up`.
FLOCI_COMPOSE_FILE = Path(__file__).parent / "compose.floci.yaml"
# Tags every resource an `integration` run creates, so a reused container shows
# which run left what behind. TEST_RUN_ID lets CI use its own run id (keep it
# short, lowercase and [a-z0-9-] so names stay valid S3 bucket names).
_RUN_ID = os.environ.get("TEST_RUN_ID") or uuid.uuid4().hex[:8]

# Hypothesis: `dev` locally; its built-in `ci` profile (derandomized, no
# deadline, no database) loads itself when the `CI` env var is set.
settings.register_profile("dev", print_blob=True)
if "CI" not in os.environ:
    settings.load_profile("dev")


# tryfirst: runs before -m deselects, so a two-tier test is caught whichever
# tier runs.
@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Fail on more than one tier marker; set each tier's timeout and network."""
    ambiguous = []
    for item in items:
        tiers = [name for name in TIER_TIMEOUTS if item.get_closest_marker(name)]
        if len(tiers) > 1:
            ambiguous.append(f"{item.nodeid} ({', '.join(tiers)})")
            continue
        if tiers:
            item.add_marker(pytest.mark.enable_socket)
        if item.get_closest_marker("timeout"):
            continue  # an explicit budget wins
        if tiers:
            item.add_marker(pytest.mark.timeout(TIER_TIMEOUTS[tiers[0]]))
        elif "moto_server" in getattr(item, "fixturenames", ()):
            # Starting/stopping the worker's moto server and loading boto3's
            # service models land in some test's budget; 1 s is too tight
            # under xdist load.
            item.add_marker(pytest.mark.timeout(UNIT_TIMEOUT_WITH_MOTO))
    if ambiguous:
        raise pytest.UsageError(
            "Tests carry more than one tier marker; pick exactly one of "
            f"{', '.join(TIER_TIMEOUTS)}:\n  " + "\n  ".join(ambiguous)
        )


@pytest.fixture(scope="session")
def _aws_config_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("aws")
    (path / "config").write_text(
        f"[default]\nregion = {DUMMY_REGION}\n"
        # Floci serves S3 path-style only.
        "s3 =\n    addressing_style = path\n"
    )
    (path / "credentials").write_text("")
    return path


@pytest.fixture(autouse=True)
def _aws_credential_guard(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    _aws_config_dir: Path,
) -> None:
    """Outside `cloud`, boto3 sees only dummy credentials and a local endpoint."""
    if request.node.get_closest_marker("cloud"):
        return
    real = sorted(
        name
        for name in _CREDENTIAL_VARS
        if name in os.environ and os.environ[name] != DUMMY_CREDENTIALS.get(name)
    )
    if real:
        pytest.fail(
            f"Real AWS credentials are visible to a non-cloud test: {', '.join(real)}. "
            "Unset them (only `cloud` tests may use real AWS).",
            pytrace=False,
        )
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    monkeypatch.delenv("AWS_DEFAULT_PROFILE", raising=False)
    for name, value in DUMMY_CREDENTIALS.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("AWS_REGION", DUMMY_REGION)
    monkeypatch.setenv("AWS_DEFAULT_REGION", DUMMY_REGION)
    monkeypatch.setenv("AWS_CONFIG_FILE", str(_aws_config_dir / "config"))
    monkeypatch.setenv(
        "AWS_SHARED_CREDENTIALS_FILE", str(_aws_config_dir / "credentials")
    )
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    monkeypatch.setenv("AWS_ENDPOINT_URL", _UNREACHABLE_ENDPOINT)


@pytest.fixture(scope="session")
def moto_server() -> Iterator[str]:
    """One moto server per xdist worker (session = worker), on a loopback port.

    Sync on purpose: no session-scoped async fixtures (#33).
    """
    # Imported here so test runs that never touch moto don't pay for Flask.
    from moto.server import ThreadedMotoServer  # noqa: PLC0415 -- keep Flask off runs that never use moto (expires 2027-06-30)

    server = ThreadedMotoServer(ip_address="127.0.0.1", port=0, verbose=False)
    server.start()
    host, port = server.get_host_and_port()
    yield f"http://{host}:{port}"
    server.stop()


@pytest.fixture
def moto(moto_server: str, monkeypatch: pytest.MonkeyPatch) -> str:
    """Point boto3 at a freshly reset moto server; returns its endpoint URL."""
    endpoint = urlsplit(moto_server)
    connection = http.client.HTTPConnection(
        endpoint.hostname or "127.0.0.1", endpoint.port, timeout=5
    )
    try:
        connection.request("POST", "/moto-api/reset")
        response = connection.getresponse()
        response.read()
    finally:
        connection.close()
    if response.status != http.HTTPStatus.OK:
        msg = f"moto reset failed: HTTP {response.status}"
        raise RuntimeError(msg)
    monkeypatch.setenv("AWS_ENDPOINT_URL", moto_server)
    return moto_server


@pytest.fixture(scope="session")
def floci_endpoint() -> Iterator[str]:
    """Floci for this xdist worker: the one at FLOCI_ENDPOINT, else a new container.

    Sync on purpose: no session-scoped async fixtures (#33). Never reset:
    tests isolate through ``resource_name``.
    """
    reused = os.environ.get("FLOCI_ENDPOINT", "").rstrip("/")
    if reused:
        _require_healthy_floci(reused)
        yield reused
        return
    # Imported here so runs without `integration` tests never load Docker code.
    from floci import FlociContainer  # noqa: PLC0415 -- keep Docker code off runs without integration tests (expires 2027-06-30)
    from testcontainers.core.config import (  # noqa: PLC0415 -- as above (expires 2027-06-30)
        testcontainers_config,
    )

    services = yaml.safe_load(FLOCI_COMPOSE_FILE.read_text())["services"]
    testcontainers_config.ryuk_image = services["ryuk"]["image"]
    if "TESTCONTAINERS_DOCKER_SOCKET_OVERRIDE" not in os.environ:
        # Mounts resolve inside the Docker host/VM, where the socket is here.
        # Testcontainers would pass the client-side path (e.g. Colima's
        # ~/.colima/.../docker.sock), which the VM can't mount.
        testcontainers_config.ryuk_docker_socket = "/var/run/docker.sock"
    container = FlociContainer(image=services["floci"]["image"])
    for name, value in services["floci"].get("environment", {}).items():
        container.with_env(name, value)
    with container:
        yield container.get_endpoint()


def _require_healthy_floci(endpoint: str) -> None:
    try:
        with urllib.request.urlopen(f"{endpoint}/_floci/health", timeout=5):  # noqa: S310 -- URL is the developer's own FLOCI_ENDPOINT (expires 2027-06-30)
            return
    except (urllib.error.URLError, OSError) as error:
        pytest.fail(
            f"FLOCI_ENDPOINT={endpoint} is not a healthy Floci ({error}). "
            "Start one with `mise run floci:up`, or unset FLOCI_ENDPOINT.",
            pytrace=False,
        )


@pytest.fixture
def floci(floci_endpoint: str, monkeypatch: pytest.MonkeyPatch) -> str:
    """Point boto3 at this worker's Floci (state is NOT reset); returns its URL."""
    monkeypatch.setenv("AWS_ENDPOINT_URL", floci_endpoint)
    return floci_endpoint


@pytest.fixture
def resource_name() -> str:
    """A name no other test or run uses; valid as an S3 bucket, queue or table name."""
    return f"it-{_RUN_ID}-{uuid.uuid4().hex[:6]}"
