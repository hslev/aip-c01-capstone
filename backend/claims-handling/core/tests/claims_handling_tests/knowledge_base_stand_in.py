"""A Bedrock Knowledge Base on a paused or running Aurora, which no emulator has.

One server speaks for ``rds-data`` and for Bedrock's two Knowledge Base APIs. Shapes
come from botocore's service models. The error for a paused database is in no AWS
document: its words are from the field reports in ``research/bedrock-kb-aurora.md``
(branch ``research/bedrock-kb-aurora``).
"""

import json
import re
import threading
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TYPE_CHECKING, Any, override

if TYPE_CHECKING:
    from collections.abc import Sequence

    from claims_handling.domain import Passage

# Any address botocore takes, for what the stand-in doesn't look at.
ANY_ARN = "arn:aws:rds:us-east-1:123456789012:cluster:planted"
KNOWLEDGE_BASE = "KB00000001"
DATA_SOURCE = "DS00000001"
_RETRIEVE = f"/knowledgebases/{KNOWLEDGE_BASE}/retrieve"
_JOBS = f"/knowledgebases/{KNOWLEDGE_BASE}/datasources/{DATA_SOURCE}/ingestionjobs/"
_JOB = "JOB0000001"
RERANKER = "arn:aws:bedrock:us-east-1::foundation-model/cohere.rerank-v3-5:0"
RESUMING = (
    "The vector database encountered an error while processing the request: The Aurora "
    "DB instance planted-cluster is resuming after being auto-paused. Please wait a "
    "few seconds and try again. (Service: RdsData, Status Code: 400)"
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Refusal:
    """An error as AWS sends it."""

    status: int
    code: str
    message: str = "planted"


class KnowledgeBaseStandIn:
    """Answers searches over the passages it is given, best shared words first."""

    def __init__(self, passages: Sequence[Passage]) -> None:
        """Listen on a free port, with everything indexed."""
        self.passages = passages
        # How many calls to the database, then to Retrieve, still find it resuming.
        self.database_pauses = 0
        self.retrieve_pauses = 0
        self.refusal: Refusal | None = None
        # Instead of the searched results.
        self.results: list[dict[str, Any]] | None = None
        self.searches: list[dict[str, Any]] = []
        # Ingestion: the state each look at the job finds, the last one from then on.
        self.job_states = ["STARTING", "IN_PROGRESS", "COMPLETE"]
        self.jobs_started = 0
        # How many starts still find another job running, or the database resuming.
        self.conflicts = 0
        self.start_pauses = 0
        # What Bedrock says of each document, by its address.
        self.documents: dict[str, str] = {}
        stand_in = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                size = int(self.headers.get("Content-Length", 0))
                asked = json.loads(self.rfile.read(size) or b"{}")
                answer = stand_in.answer(self.path, asked)
                body: dict[str, Any] = (
                    {"message": answer.message}
                    if isinstance(answer, Refusal)
                    else answer
                )
                sent = json.dumps(body).encode()
                refused = isinstance(answer, Refusal)
                self.send_response(answer.status if refused else 200)
                self.send_header("Content-Type", "application/json")
                if refused:
                    self.send_header("x-amzn-ErrorType", answer.code)
                self.send_header("Content-Length", str(len(sent)))
                self.end_headers()
                self.wfile.write(sent)

            def do_GET(self) -> None:
                self.do_POST()

            def do_PUT(self) -> None:
                self.do_POST()

            @override
            def log_message(self, format: str, *args: object) -> None:
                """Say nothing."""

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_port}"
        threading.Thread(
            target=self._server.serve_forever,
            kwargs={"poll_interval": 0.01},  # or every stop takes half a second
            daemon=True,
        ).start()

    def stop(self) -> None:
        """Free the port."""
        self._server.shutdown()
        self._server.server_close()

    def answer(self, path: str, asked: dict[str, Any]) -> dict[str, Any] | Refusal:
        """What the service at that path says."""
        answers = {
            "/Execute": self._selected,
            _RETRIEVE: lambda: self._retrieved(asked),
            _JOBS: self._start,
            _JOBS + _JOB: self._looked,
            _JOBS.replace("ingestionjobs/", "documents"): lambda: self._listed(asked),
        }
        if path not in answers:
            return Refusal(status=404, code="ResourceNotFoundException")
        return answers[path]()

    def _selected(self) -> dict[str, Any] | Refusal:
        if self.database_pauses:
            self.database_pauses -= 1
            return Refusal(status=400, code="DatabaseResumingException")
        return {"records": [[{"longValue": 1}]], "columnMetadata": [{"name": "a"}]}

    def _retrieved(self, asked: dict[str, Any]) -> dict[str, Any] | Refusal:
        self.searches.append(asked)
        if self.retrieve_pauses:
            self.retrieve_pauses -= 1
            return Refusal(status=400, code="ValidationException", message=RESUMING)
        if self.refusal is not None:
            return self.refusal
        found = self._found(asked) if self.results is None else self.results
        return {"retrievalResults": found}

    def _looked(self) -> dict[str, Any]:
        states = self.job_states
        return _job(states.pop(0) if len(states) > 1 else states[0])

    def _start(self) -> dict[str, Any] | Refusal:
        if self.start_pauses:
            self.start_pauses -= 1
            return Refusal(status=400, code="ValidationException", message=RESUMING)
        if self.conflicts:
            self.conflicts -= 1
            return Refusal(status=409, code="ConflictException")
        self.jobs_started += 1
        return _job("STARTING")

    def _listed(self, asked: dict[str, Any]) -> dict[str, Any]:
        """Two to a page, however many are asked for: a service may give fewer."""
        start = int(asked.get("nextToken", "0"))
        page = list(self.documents.items())[start : start + 2]
        details = [
            {
                "knowledgeBaseId": KNOWLEDGE_BASE,
                "dataSourceId": DATA_SOURCE,
                "status": status,
                "identifier": {"dataSourceType": "S3", "s3": {"uri": uri}},
                "updatedAt": "2026-12-31T12:00:00Z",
            }
            for uri, status in page
        ]
        more = start + 2 < len(self.documents)
        return {"documentDetails": details} | (
            {"nextToken": str(start + 2)} if more else {}
        )

    def _found(self, asked: dict[str, Any]) -> list[dict[str, Any]]:
        """Filter and rank, then cut twice, as the service does."""
        search = asked["retrievalConfiguration"]["vectorSearchConfiguration"]
        reranking = search["rerankingConfiguration"]["bedrockRerankingConfiguration"]
        words = set(re.findall(r"\w{4,}", asked["retrievalQuery"]["text"].lower()))
        wanted = search["filter"]["equals"]
        results: list[dict[str, Any]] = [
            {
                "content": {"type": "TEXT", "text": passage.text},
                "location": {
                    "type": "S3",
                    "s3Location": {"uri": f"s3://agent/passages/{passage.id}.txt"},
                },
                "metadata": metadata,
                "score": float(len(words & set(re.findall(r"\w{4,}", passage.text)))),
            }
            for passage in self.passages
            if (metadata := metadata_of(passage))[wanted["key"]] == wanted["value"]
        ]
        ranked = sorted(results, key=lambda result: result["score"], reverse=True)
        matching = [result for result in ranked if result["score"]]
        return matching[: search["numberOfResults"]][
            : reranking["numberOfRerankedResults"]
        ]


def metadata_of(passage: Passage) -> dict[str, Any]:
    """What a passage's metadata file says, with what Bedrock adds."""
    return {
        "passage_id": passage.id,
        "topic": passage.topic.value,
        "searchable": passage.searchable,
        "clause_ids": list(passage.clause_ids),
        "x-amz-bedrock-kb-data-source-id": DATA_SOURCE,
    }


def _job(state: str) -> dict[str, Any]:
    return {
        "ingestionJob": {
            "knowledgeBaseId": KNOWLEDGE_BASE,
            "dataSourceId": DATA_SOURCE,
            "ingestionJobId": _JOB,
            "status": state,
            "startedAt": "2026-12-31T12:00:00Z",
            "updatedAt": "2026-12-31T12:00:00Z",
        }
    }
