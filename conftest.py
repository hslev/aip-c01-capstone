"""Repo-wide test harness: tiers, the AWS credential guard and the moto server.

pytest finds this file because the repo root is the rootdir (the root
``pyproject.toml`` holds ``[tool.pytest]``), so every package's tests get the
same behaviour. Decisions: #33; tickets #46 (harness, moto) and #47 (Floci).
"""

import http
import http.client
import os
import shutil
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import pytest
import yaml
from hypothesis import given, settings
from hypothesis import strategies as st

# Unmarked tests are `unit`. Each value is that tier's per-test timeout (seconds).
TIER_TIMEOUTS = {"integration": 60, "cloud": 300, "eval": 900}
# Plain `unit` is 1 s (`timeout` in pyproject.toml). Tests on the moto server
# get one shared budget, in every package: importing moto/Flask, starting the
# server and building botocore clients (service model + endpoint rules) take
# seconds under a full parallel `check`; 5 s flaked (#46, #50, #55).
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


@settings(max_examples=1, database=None, deadline=None)
@given(st.text())
def _build_hypothesis_tables(_: str) -> None:
    """Make Hypothesis build what it caches in `.hypothesis/`.

    On a fresh checkout that is its table of all UTF-8 characters and the
    constants of the code under test. It takes most of a second, and otherwise
    lands inside the first property test's own 1 s budget.
    """


def pytest_configure(config: pytest.Config) -> None:
    """Give this run a temp root of its own, removed when the run ends.

    `check` runs every package's pytest at once. In pytest's shared
    ``pytest-of-<user>`` root each run prunes the others' numbered dirs, and
    the removal warnings fail runs under ``filterwarnings = error`` (#58).
    xdist workers inherit a subdirectory from the controller, so only the
    controller (no ``workerinput``) picks the root.
    """
    if config.option.basetemp or hasattr(config, "workerinput"):
        return
    basetemp = tempfile.mkdtemp(prefix="pytest-run-")
    config.option.basetemp = basetemp
    config.add_cleanup(lambda: shutil.rmtree(basetemp, ignore_errors=True))


# tryfirst: runs before -m deselects, so a two-tier test is caught whichever
# tier runs.
@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Fail on more than one tier marker; set each tier's timeout and network.

    Collection isn't timed, so what Hypothesis has to build is built here.
    """
    if any(
        getattr(getattr(item, "obj", None), "is_hypothesis_test", False)
        for item in items
    ):
        _build_hypothesis_tables()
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
def moto_server(pytestconfig: pytest.Config) -> str:
    """One moto server per xdist worker (session = worker), on a loopback port.

    Sync on purpose: no session-scoped async fixtures (#33). The server stops
    at the end of the run, not in a fixture teardown: a session teardown runs
    inside the last test's timeout, which may be a 1 s unit test.
    """
    # Imported here so test runs that never touch moto don't pay for Flask.
    # The expiry (here and in `floci`) is when we plan to be on Python 3.15,
    # whose `lazy import` (PEP 810) replaces these function-scoped imports.
    from moto.server import ThreadedMotoServer  # noqa: PLC0415 -- keep Flask off runs that never use moto (expires 2027-06-30)

    server = ThreadedMotoServer(ip_address="127.0.0.1", port=0, verbose=False)
    server.start()
    pytestconfig.add_cleanup(server.stop)
    host, port = server.get_host_and_port()
    return f"http://{host}:{port}"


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
def floci_endpoint(pytestconfig: pytest.Config) -> str:
    """Floci for this xdist worker: the one at FLOCI_ENDPOINT, else a new container.

    Sync on purpose: no session-scoped async fixtures (#33). Never reset:
    tests isolate through ``resource_name``. Like the moto server, a started
    container stops at the end of the run, outside any test's timeout.
    """
    reused = os.environ.get("FLOCI_ENDPOINT", "").rstrip("/")
    if reused:
        _require_healthy_floci(reused)
        return reused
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
    container.start()
    pytestconfig.add_cleanup(container.stop)
    return container.get_endpoint()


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


@dataclass(frozen=True, slots=True, kw_only=True)
class AuroraDatabase:
    """What a Data API client needs to reach one database."""

    cluster_arn: str
    secret_arn: str
    name: str


@pytest.fixture(scope="session")
def _aurora_cluster(
    floci_endpoint: str, pytestconfig: pytest.Config
) -> tuple[str, str]:
    """One Aurora cluster per xdist worker, set up like production's (#103)."""
    import boto3  # noqa: PLC0415 -- keep boto3 off runs that never use Floci (expires 2027-06-30)

    # Session-scoped, so the per-test credential guard's env isn't there yet.
    rds = boto3.session.Session().client(
        "rds",
        endpoint_url=floci_endpoint,
        region_name=DUMMY_REGION,
        aws_access_key_id=DUMMY_CREDENTIALS["AWS_ACCESS_KEY_ID"],
        aws_secret_access_key=DUMMY_CREDENTIALS["AWS_SECRET_ACCESS_KEY"],
    )
    name = f"it-{_RUN_ID}-{uuid.uuid4().hex[:6]}"
    cluster = rds.create_db_cluster(
        DBClusterIdentifier=name,
        Engine="aurora-postgresql",
        EngineVersion="17.4",
        DatabaseName="postgres",
        MasterUsername="it_admin",
        ManageMasterUserPassword=True,
        EnableHttpEndpoint=True,
        ServerlessV2ScalingConfiguration={"MinCapacity": 0, "MaxCapacity": 2},
    )["DBCluster"]

    # Floci runs Postgres as a sibling container; only this removes it when
    # FLOCI_ENDPOINT names a Floci that outlives the run.
    def delete() -> None:
        rds.delete_db_cluster(DBClusterIdentifier=name, SkipFinalSnapshot=True)

    pytestconfig.add_cleanup(delete)
    return cluster["DBClusterArn"], cluster["MasterUserSecret"]["SecretArn"]


@pytest.fixture
def aurora_database(floci: str, _aurora_cluster: tuple[str, str]) -> AuroraDatabase:
    """An empty database of this test's own, behind Floci's Data API."""
    import boto3  # noqa: PLC0415 -- as above (expires 2027-06-30)

    cluster_arn, secret_arn = _aurora_cluster
    name = f"it_{uuid.uuid4().hex[:12]}"
    client = boto3.session.Session().client("rds-data", endpoint_url=floci)
    deadline = time.monotonic() + 30
    while True:
        try:
            client.execute_statement(
                resourceArn=cluster_arn,
                secretArn=secret_arn,
                database="postgres",
                sql=f"CREATE DATABASE {name}",
            )
        except client.exceptions.ClientError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.5)  # Postgres is still starting
        else:
            break
    return AuroraDatabase(cluster_arn=cluster_arn, secret_arn=secret_arn, name=name)


@pytest.fixture
def resource_name() -> str:
    """A name no other test or run uses; valid as an S3 bucket, queue or table name."""
    return f"it-{_RUN_ID}-{uuid.uuid4().hex[:6]}"
