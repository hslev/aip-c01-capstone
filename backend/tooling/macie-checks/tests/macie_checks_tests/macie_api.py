"""A local Macie API that remembers the settings and jobs it is given.

moto has no automated discovery and no classification jobs. Paths, field names, the
error type header and the "not enabled" message follow Macie's API reference. The
refusal of a bucket Macie doesn't know is what the real one answered on 2026-12-24.
"""

import http.server
import json
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, override

if TYPE_CHECKING:
    from collections.abc import Callable, Generator

SCOPE_ID = "scope-1"
TEMPLATE_ID = "template-1"
JOB_ID = "job-1"


@dataclass(slots=True, kw_only=True)
class Finding:
    """What one finding says. The bucket's owner stands for all we never print."""

    type: str
    severity: str
    key: str
    job_id: str = JOB_ID


class RefusedError(Exception):
    """A request that Macie answers with a ``ValidationException``."""


@dataclass(slots=True)
class MacieApi:
    """One account's Macie in one Region. A test arranges and reads the fields."""

    session: str = "ENABLED"
    discovery: str = "DISABLED"
    # Whether the ids exist before discovery was ever on: AWS doesn't say.
    settings_exist: bool = True
    excluded: list[str] = field(default_factory=list)
    # The buckets Macie lists, each with its `errorCode`, if any.
    inventory: dict[str, str | None] = field(default_factory=dict)
    # Listed, but deleted by the time Macie is told to leave it out.
    deleted: set[str] = field(default_factory=set)
    template: dict[str, Any] = field(default_factory=dict)
    # Each look at the job takes the next one; the last one stays.
    job_statuses: list[str] = field(default_factory=lambda: ["RUNNING", "COMPLETE"])
    job_error: str = "NONE"
    findings: list[Finding] = field(default_factory=list)
    on_job: Callable[[], None] = lambda: None
    jobs: list[dict[str, Any]] = field(default_factory=list)
    writes: list[str] = field(default_factory=list)
    url: str = ""

    def answer(
        self, method: str, path: str, body: dict[str, Any]
    ) -> dict[str, Any] | None:
        """The response body, or None for a path Macie wouldn't know."""
        if method in {"PUT", "PATCH"}:
            self.writes.append(path)
        routes = {
            "/macie": lambda: {"status": self.session},
            "/automated-discovery/configuration": lambda: self._discovery(method, body),
            f"/classification-scopes/{SCOPE_ID}": lambda: self._scope(method, body),
            f"/templates/sensitivity-inspections/{TEMPLATE_ID}": (
                lambda: self._template(method, body)
            ),
            "/datasources/s3": lambda: self._describe_buckets(body),
            "/jobs": lambda: self._create_job(body),
            f"/jobs/{JOB_ID}": self._job,
            "/findings": lambda: self._list_findings(body),
            "/findings/describe": lambda: self._get_findings(body),
        }
        return routes[path]() if path in routes else None

    def _template(self, method: str, body: dict[str, Any]) -> dict[str, Any]:
        if method == "PUT":
            self.template = body
        return self.template

    def _create_job(self, body: dict[str, Any]) -> dict[str, Any]:
        self.jobs.append(body)
        self.on_job()
        return {"jobId": JOB_ID}

    def _job(self) -> dict[str, Any]:
        status = self.job_statuses[0]
        if len(self.job_statuses) > 1:
            self.job_statuses.pop(0)
        return {"jobStatus": status, "lastRunErrorStatus": {"code": self.job_error}}

    def _discovery(self, method: str, body: dict[str, Any]) -> dict[str, Any]:
        if method == "PUT":
            self.discovery = body["status"]
            self.settings_exist = True
            return {}
        if not self.settings_exist:
            return {"status": self.discovery}
        return {
            "status": self.discovery,
            "classificationScopeId": SCOPE_ID,
            "sensitivityInspectionTemplateId": TEMPLATE_ID,
        }

    def _scope(self, method: str, body: dict[str, Any]) -> dict[str, Any]:
        if method == "PATCH":
            excludes = body["s3"]["excludes"]
            for name in excludes["bucketNames"]:
                self._refuse_unknown(name)
            kept = [] if excludes["operation"] == "REPLACE" else self.excluded
            self.excluded = [*kept, *excludes["bucketNames"]]
            return {}
        return {"id": SCOPE_ID, "s3": {"excludes": {"bucketNames": self.excluded}}}

    def _refuse_unknown(self, name: str) -> None:
        # Nobody has seen what Macie says to a bucket it lists with an error. Its
        # message fits that case too, so this takes the strict reading.
        if self.inventory.get(name, "UNKNOWN") is not None or name in self.deleted:
            message = (
                "Macie couldn't retrieve metadata for the specified bucket: " + name
            )
            raise RefusedError(message)

    def _describe_buckets(self, body: dict[str, Any]) -> dict[str, Any]:
        """Two to a page, like the findings."""
        entries = [
            {"bucketName": name} | ({} if error is None else {"errorCode": error})
            for name, error in self.inventory.items()
        ]
        start = int(body.get("nextToken", 0))
        page: dict[str, Any] = {"buckets": entries[start : start + 2]}
        if start + 2 < len(entries):
            page["nextToken"] = str(start + 2)
        return page

    def _list_findings(self, body: dict[str, Any]) -> dict[str, Any]:
        """Two to a page, so that a caller who reads one page misses some."""
        wanted = body["findingCriteria"]["criterion"]["classificationDetails.jobId"]
        ids = [
            str(number)
            for number, finding in enumerate(self.findings)
            if finding.job_id in wanted["eq"]
        ]
        start = int(body.get("nextToken", 0))
        page: dict[str, Any] = {"findingIds": ids[start : start + 2]}
        if start + 2 < len(ids):
            page["nextToken"] = str(start + 2)
        return page

    def _get_findings(self, body: dict[str, Any]) -> dict[str, Any]:
        chosen = [self.findings[int(number)] for number in body["findingIds"]]
        return {
            "findings": [
                {
                    "accountId": "123456789012",
                    "type": finding.type,
                    "severity": {"description": finding.severity, "score": 3},
                    "resourcesAffected": {
                        "s3Bucket": {"owner": {"displayName": "the-owner"}},
                        "s3Object": {"key": finding.key},
                    },
                }
                for finding in chosen
            ]
        }


class _Handler(http.server.BaseHTTPRequestHandler):
    """Hands each request to the server's ``MacieApi``."""

    api: MacieApi

    def do_GET(self) -> None:
        self._handle()

    def do_POST(self) -> None:
        self._handle()

    def do_PUT(self) -> None:
        self._handle()

    def do_PATCH(self) -> None:
        self._handle()

    def _handle(self) -> None:
        text = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if self.api.session == "NOT_ENABLED":
            self._send(
                403, {"message": "Macie is not enabled"}, "AccessDeniedException"
            )
            return
        try:
            answer = self.api.answer(self.command, self.path, json.loads(text or b"{}"))
        except RefusedError as refusal:
            self._send(400, {"message": str(refusal)}, "ValidationException")
            return
        if answer is None:
            self._send(404, {"message": "no such path"}, "ResourceNotFoundException")
        else:
            self._send(200, answer)

    def _send(self, code: int, body: dict[str, Any], error: str = "") -> None:
        payload = json.dumps(body).encode()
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


@contextmanager
def serve_macie() -> Generator[MacieApi]:
    """Serve one account's Macie on a loopback port."""
    api = MacieApi()
    handler = type("Handler", (_Handler,), {"api": api})
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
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
