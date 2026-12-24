"""A local Macie API with a session that remembers whether it is paused.

moto has no ``UpdateMacieSession``. The status codes, the error type header and
the "not enabled" message are Macie's own: from its API reference, and from what
the OpenTofu AWS provider matches on.
"""

import http.server
import json
import threading
from contextlib import contextmanager
from typing import TYPE_CHECKING, Literal, override

if TYPE_CHECKING:
    from collections.abc import Generator

type Behaviour = Literal["enabled", "not-enabled", "no-right", "down"]

_ERRORS: dict[Behaviour, tuple[int, str, str]] = {
    "not-enabled": (403, "AccessDeniedException", "Macie is not enabled"),
    "no-right": (
        403,
        "AccessDeniedException",
        "User is not authorized to perform: macie2:UpdateMacieSession",
    ),
    "down": (500, "InternalServerException", "Internal server error"),
}


class MacieApi:
    """What the server answers with, and the status callers have set."""

    def __init__(self) -> None:
        """Start as an account whose Macie is on."""
        self.behaviour: Behaviour = "enabled"
        self.status = "ENABLED"
        self.url = ""


@contextmanager
def serve_macie() -> Generator[MacieApi]:
    """Serve one account's ``PATCH /macie`` on a loopback port."""
    api = MacieApi()

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_PATCH(self) -> None:
            body = self.rfile.read(int(self.headers["Content-Length"]))
            if self.path != "/macie":
                self._answer(404, "ResourceNotFoundException", "no such path")
            elif api.behaviour in _ERRORS:
                self._answer(*_ERRORS[api.behaviour])
            else:
                api.status = json.loads(body)["status"]
                self._answer(200)

        def _answer(self, code: int, error: str = "", message: str = "") -> None:
            payload = json.dumps({"message": message} if error else {}).encode()
            self.send_response(code)
            if error:
                self.send_header("x-amzn-ErrorType", error)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        @override
        def log_message(self, format: str, *args: object) -> None:
            """Keep requests out of the test output."""

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    api.url = f"http://127.0.0.1:{server.server_port}"
    thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
    thread.start()
    try:
        yield api
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
