"""Fetching, verifying and bumping the pinned file, through the CLI."""

import asyncio
import threading
from dataclasses import dataclass
from datetime import date
from hashlib import md5, sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TYPE_CHECKING, override

import boto3
import duckdb
import pytest
from pydantic import HttpUrl

from portfolio_analytics.application import PinnedRefresh
from portfolio_analytics_admin.cli import main
from portfolio_analytics_admin.compose import compose
from portfolio_analytics_admin.pin import NfipPin
from portfolio_analytics_admin.settings import Settings

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

SAMPLE = Settings().sample
# The dev stack's lake bucket, in the account moto pretends to be.
LAKE = "aip-c01-capstone-dev-portfolio-lake-123456789012"
# DuckDB's first query and the server's thread take more than the 1 s unit
# budget when every package's tests run at once.
pytestmark = pytest.mark.timeout(30)


@dataclass(kw_only=True)
class Fema:
    """FEMA's download server: one URL, whatever file is current."""

    content: bytes
    status: int = 200
    # Announce the full size but hang up early, like a dropped connection.
    cut_off: bool = False
    url: str = ""
    downloads: int = 0


@pytest.fixture
def fema() -> Iterator[Fema]:
    """Serve the sample as FEMA's current refresh."""
    state = Fema(content=SAMPLE.read_bytes())

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            state.downloads += 1
            # The real CDN refuses a request without an Accept header.
            self.send_response(state.status if self.headers["Accept"] else 403)
            self.send_header("Content-Length", str(len(state.content)))
            self.end_headers()
            half = len(state.content) // 2
            self.wfile.write(state.content[:half] if state.cut_off else state.content)

        @override
        def log_message(self, format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, args=(0.01,))
    thread.start()
    state.url = f"http://127.0.0.1:{server.server_port}/NfipClaimsV3.parquet"
    yield state
    server.shutdown()
    thread.join()
    server.server_close()


@pytest.fixture
def settings(fema: Fema, tmp_path: Path) -> Settings:
    """A clone whose pin is the refresh FEMA serves, with nothing downloaded."""
    pin = NfipPin.read(Settings().pin_file).model_copy(
        update={
            "url": HttpUrl(fema.url),
            "md5": _md5(fema.content),
            "sha256": sha256(fema.content).hexdigest(),
        }
    )
    pin.write(tmp_path / "pin.json")
    return Settings(
        file=tmp_path / ".data" / "NfipClaimsV3.parquet",
        pin_file=tmp_path / "pin.json",
        sample=tmp_path / "sample.parquet",
    )


@pytest.fixture
def archived(moto: str, settings: Settings, tmp_path: Path) -> None:  # noqa: ARG001 -- points boto3 at moto (expires 2027-12-31)
    """An applied stack whose lake bucket holds the pinned refresh."""
    boto3.session.Session().client("s3").create_bucket(Bucket=LAKE)
    pin = NfipPin.read(settings.pin_file)
    loaded = tmp_path / "loaded.parquet"
    loaded.write_bytes(SAMPLE.read_bytes())
    asyncio.run(
        compose(settings).snapshots.store(
            PinnedRefresh(file=loaded, refreshed_on=pin.refreshed_on, md5=pin.md5)
        )
    )


def _md5(content: bytes) -> str:
    return md5(content, usedforsecurity=False).hexdigest()


def _next_refresh(folder: Path) -> bytes:
    """Return a later refresh: half the rows, stamped a month on."""
    file = folder / "next.parquet"
    duckdb.read_parquet(str(SAMPLE)).limit(500).project(
        "* REPLACE (TIMESTAMPTZ '2026-12-14 00:00:00+00' AS asOfDate)"
    ).write_parquet(str(file))
    return file.read_bytes()


def _break(fema: Fema, problem: str, folder: Path) -> None:
    """Make FEMA serve anything but the pinned refresh."""
    if problem == "newer refresh":
        fema.content = _next_refresh(folder)
    elif problem == "error page":
        fema.content = b"<html>Down for maintenance</html>"
    fema.cut_off = problem == "cut off"
    fema.status = 503 if problem == "refused" else 200


def test_fetch_downloads_the_pinned_refresh_once(
    fema: Fema, settings: Settings
) -> None:
    """The file is 108 MB, so a second fetch must not download it again.

    There is no AWS here: getting the file from FEMA must not need any.
    """
    assert main(["fetch"], settings) == 0
    assert main(["fetch"], settings) == 0

    assert settings.file.read_bytes() == fema.content
    assert fema.downloads == 1


def test_fetch_replaces_a_file_that_is_not_the_pinned_one(
    fema: Fema, settings: Settings
) -> None:
    """After someone else's bump, .data/ still holds the refresh before it."""
    settings.file.parent.mkdir()
    settings.file.write_bytes(b"the refresh before")

    assert main(["fetch"], settings) == 0

    assert settings.file.read_bytes() == fema.content


@pytest.mark.usefixtures("archived")
@pytest.mark.parametrize("problem", ["newer refresh", "cut off", "refused"])
def test_fetch_falls_back_to_the_snapshot(
    fema: Fema,
    settings: Settings,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    problem: str,
) -> None:
    """FEMA keeps only the latest refresh; our snapshot keeps the pinned one."""
    _break(fema, problem, tmp_path)

    assert main(["fetch"], settings) == 0

    assert settings.file.read_bytes() == SAMPLE.read_bytes()
    assert "S3 snapshot" in capsys.readouterr().out


@pytest.mark.usefixtures("moto")
@pytest.mark.parametrize("problem", ["newer refresh", "cut off", "refused"])
def test_fetch_without_a_snapshot_says_what_to_do(
    fema: Fema,
    settings: Settings,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    problem: str,
) -> None:
    """Bumping only helps if FEMA has moved on, not if it is down for an hour."""
    _break(fema, problem, tmp_path)

    assert main(["fetch"], settings) == 1

    error = capsys.readouterr().err
    assert "no raw snapshot of refresh 2026-11-16" in error
    moved_on = problem == "newer refresh"
    assert ("nfip:bump" in error, "again later" in error) == (moved_on, not moved_on)
    assert list(settings.file.parent.iterdir()) == []


def test_fetch_without_aws_access_says_to_sign_in(
    fema: Fema, settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    """The operator must learn both that FEMA failed and why the fallback did."""
    fema.status = 503

    assert main(["fetch"], settings) == 1

    error = capsys.readouterr().err
    assert "HTTP 503" in error
    assert "aws sso login" in error
    assert not settings.file.exists()


@pytest.mark.usefixtures("moto")
def test_a_snapshot_with_other_bytes_is_never_kept(
    fema: Fema, settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    """The checksum decides, not where the file came from."""
    fema.status = 503
    s3 = boto3.session.Session().client("s3")
    s3.create_bucket(Bucket=LAKE)
    key = "raw/nfip_claims_v3/snapshot=2026-11-16/NfipClaimsV3.parquet"
    s3.put_object(Bucket=LAKE, Key=key, Body=b"something else")

    assert main(["fetch"], settings) == 1

    assert "doesn't have the pinned checksum" in capsys.readouterr().err
    assert list(settings.file.parent.iterdir()) == []


def test_bump_moves_the_pin_and_the_file_to_the_new_refresh(
    fema: Fema, settings: Settings, tmp_path: Path
) -> None:
    """After a bump, the pin, the file and the totals are all the new refresh's."""
    main(["fetch"], settings)
    fema.content = _next_refresh(tmp_path)

    assert main(["bump"], settings) == 0

    pin = NfipPin.read(settings.pin_file)
    assert settings.file.read_bytes() == fema.content
    assert (pin.refreshed_on, pin.md5) == (date(2026, 12, 14), _md5(fema.content))
    assert pin.sha256 == sha256(fema.content).hexdigest()
    assert pin.size_bytes == len(fema.content)
    assert pin.expected().row_count == 500  # noqa: PLR2004 -- the rows _next_refresh keeps (expires 2027-12-31)
    assert pin.url == HttpUrl(fema.url)
    assert main(["fetch"], settings) == 0


@pytest.mark.parametrize("problem", ["cut off", "refused", "error page"])
def test_a_bump_that_fails_changes_nothing(
    fema: Fema, settings: Settings, tmp_path: Path, problem: str
) -> None:
    """Half a file, or an error page with status 200, must never be pinned."""
    main(["fetch"], settings)
    pin, file = settings.pin_file.read_bytes(), settings.file.read_bytes()
    _break(fema, problem, tmp_path)

    assert main(["bump"], settings) == 1

    assert settings.pin_file.read_bytes() == pin
    assert settings.file.read_bytes() == file
    assert list(settings.file.parent.iterdir()) == [settings.file]


@pytest.mark.parametrize("command", ["load", "sample"])
@pytest.mark.parametrize("content", [None, b"another file"])
def test_only_the_pinned_file_is_used(
    settings: Settings,
    capsys: pytest.CaptureFixture[str],
    command: str,
    content: bytes | None,
) -> None:
    """A snapshot can't be deleted, so a wrong file must stop before AWS."""
    if content is not None:
        settings.file.parent.mkdir()
        settings.file.write_bytes(content)

    assert main([command], settings) == 1
    assert "nfip:fetch" in capsys.readouterr().err


def test_sample_is_the_same_on_every_run(settings: Settings, tmp_path: Path) -> None:
    """A sample that shifted between runs would churn a binary file in Git."""
    main(["fetch"], settings)

    main(["sample"], settings)
    first = settings.sample.read_bytes()
    main(["sample"], settings.model_copy(update={"sample": tmp_path / "again"}))

    assert (tmp_path / "again").read_bytes() == first
