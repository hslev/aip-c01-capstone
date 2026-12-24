"""Fetching, verifying and bumping the pinned file, through the CLI."""

import threading
from dataclasses import dataclass
from datetime import date
from hashlib import md5
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TYPE_CHECKING, override

import duckdb
import pytest
from pydantic import HttpUrl

from portfolio_analytics_admin.cli import main
from portfolio_analytics_admin.pin import NfipPin
from portfolio_analytics_admin.settings import Settings

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

SAMPLE = Settings().sample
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
        update={"url": HttpUrl(fema.url), "md5": _md5(fema.content)}
    )
    pin.write(tmp_path / "pin.json")
    return Settings(
        download=tmp_path / ".data" / "NfipClaimsV3.parquet",
        tracked=tmp_path / "admin" / "NfipClaimsV3.parquet",
        pin_file=tmp_path / "pin.json",
        sample=tmp_path / "sample.parquet",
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


def test_fetch_downloads_the_pinned_refresh_once(
    fema: Fema, settings: Settings
) -> None:
    """The file is 108 MB, so a second fetch must not download it again."""
    assert main(["fetch"], settings) == 0
    assert main(["fetch"], settings) == 0

    assert settings.download.read_bytes() == fema.content
    assert fema.downloads == 1


def test_fetch_of_a_newer_refresh_fails_and_says_to_bump(
    fema: Fema,
    settings: Settings,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """FEMA's URL always serves the latest refresh, which may not be ours."""
    fema.content = _next_refresh(tmp_path)

    assert main(["fetch"], settings) == 1

    error = capsys.readouterr().err
    assert "FEMA has published a new refresh" in error
    assert "nfip:bump" in error


def test_bump_moves_the_pin_and_the_tracked_file_to_the_new_refresh(
    fema: Fema, settings: Settings, tmp_path: Path
) -> None:
    """After a bump, the pin, the file and the totals are all the new refresh's."""
    settings.tracked.parent.mkdir()
    settings.tracked.write_bytes(fema.content)
    fema.content = _next_refresh(tmp_path)
    main(["fetch"], settings)

    assert main(["bump"], settings) == 0

    pin = NfipPin.read(settings.pin_file)
    assert settings.tracked.read_bytes() == fema.content
    assert (pin.refreshed_on, pin.md5) == (date(2026, 12, 14), _md5(fema.content))
    assert pin.size_bytes == len(fema.content)
    assert pin.expected().row_count == 500  # noqa: PLR2004 -- the rows _next_refresh keeps (expires 2027-12-31)
    assert pin.url == HttpUrl(fema.url)
    assert main(["fetch"], settings) == 0


@pytest.mark.parametrize("problem", ["cut off", "refused"])
def test_a_broken_download_is_never_taken_for_a_new_refresh(
    fema: Fema,
    settings: Settings,
    capsys: pytest.CaptureFixture[str],
    problem: str,
) -> None:
    """Bumping to half a file would pin garbage."""
    fema.cut_off = problem == "cut off"
    fema.status = 503 if problem == "refused" else 200

    assert main(["fetch"], settings) == 1

    error = capsys.readouterr().err
    assert "try again" in error
    assert "bump" not in error
    assert not settings.download.exists()


def test_bump_without_a_download_says_to_fetch(
    settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    """The commands only work in order, so the error names the first one."""
    assert main(["bump"], settings) == 1
    assert "nfip:fetch" in capsys.readouterr().err


def test_bump_to_something_else_changes_nothing(settings: Settings) -> None:
    """FEMA could serve an error page with status 200; the pin must survive it."""
    settings.download.parent.mkdir()
    settings.download.write_text("<html>Down for maintenance</html>")
    before = settings.pin_file.read_bytes()

    assert main(["bump"], settings) == 1

    assert settings.pin_file.read_bytes() == before
    assert not settings.tracked.exists()


@pytest.mark.parametrize(
    ("tracked", "advice"),
    [
        (None, "git lfs pull"),
        (b"version https://git-lfs.github.com/spec/v1\noid sha256:0\n", "git lfs pull"),
        (b"another file", "doesn't have the pinned checksum"),
    ],
)
def test_load_refuses_anything_but_the_real_pinned_file(
    settings: Settings,
    capsys: pytest.CaptureFixture[str],
    tracked: bytes | None,
    advice: str,
) -> None:
    """A snapshot can't be deleted, so a wrong file must stop before AWS."""
    if tracked is not None:
        settings.tracked.parent.mkdir()
        settings.tracked.write_bytes(tracked)

    assert main(["load"], settings) == 1
    assert advice in capsys.readouterr().err


def test_sample_is_the_same_on_every_run(
    fema: Fema, settings: Settings, tmp_path: Path
) -> None:
    """A sample that shifted between runs would churn a binary file in Git."""
    settings.tracked.parent.mkdir()
    settings.tracked.write_bytes(fema.content)

    main(["sample"], settings)
    first = settings.sample.read_bytes()
    main(["sample"], settings.model_copy(update={"sample": tmp_path / "again"}))

    assert (tmp_path / "again").read_bytes() == first
