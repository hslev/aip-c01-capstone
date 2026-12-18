"""uv in this repo refuses package versions younger than the 7-day release age.

A local PEP 691 index serves one package with an old and a fresh release, so
the check runs offline and does not depend on what PyPI published this week.
"""

import json
import threading
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TYPE_CHECKING, override

import pytest

from repo_checks.scratch import scratch_repo

if TYPE_CHECKING:
    from collections.abc import Generator

# Unmarked (so `check` runs it) but drives uv in a scratch repo: well past the
# 1 s unit budget.
pytestmark = pytest.mark.timeout(600)

_PACKAGE = "planted-fresh-package"
_JSON = "application/vnd.pypi.simple.v1+json"


def _metadata(version: str) -> bytes:
    return (f"Metadata-Version: 2.1\nName: {_PACKAGE}\nVersion: {version}\n").encode()


def _wheel(version: str) -> str:
    return f"planted_fresh_package-{version}-py3-none-any.whl"


@contextmanager
def _index(uploaded: dict[str, datetime]) -> Generator[str]:
    """Serve ``_PACKAGE`` with one wheel per version, uploaded at the given time."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path.rstrip("/") == f"/simple/{_PACKAGE}":
                files = [
                    {
                        "filename": _wheel(version),
                        "url": f"/files/{_wheel(version)}",
                        "hashes": {},
                        "upload-time": when.isoformat().replace("+00:00", "Z"),
                        "core-metadata": True,
                    }
                    for version, when in uploaded.items()
                ]
                body = json.dumps(
                    {"meta": {"api-version": "1.1"}, "name": _PACKAGE, "files": files}
                ).encode()
                self._send(body, _JSON)
                return
            for version in uploaded:
                if self.path == f"/files/{_wheel(version)}.metadata":
                    self._send(_metadata(version), "text/plain")
                    return
            self.send_error(404)

        def _send(self, body: bytes, content_type: str) -> None:
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        @override
        def log_message(self, format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/simple/"
    finally:
        server.shutdown()
        server.server_close()


def test_uv_refuses_a_version_uploaded_inside_the_release_age() -> None:
    """The fresh release is skipped; the 30-day-old one resolves."""
    now = datetime.now(UTC)
    uploads = {"1.0": now - timedelta(days=30), "2.0": now - timedelta(days=1)}

    with _index(uploads) as index_url, scratch_repo() as repo:
        result = repo.run_command(
            "mise", "x", "--", "uv", "pip", "compile", "--no-cache",
            "--no-header", "--index-url", index_url, "-",
            stdin=_PACKAGE,
        )  # fmt: skip

    assert result.exit_code == 0, result.output
    assert f"{_PACKAGE}==1.0" in result.output
    assert f"{_PACKAGE}==2.0" not in result.output
