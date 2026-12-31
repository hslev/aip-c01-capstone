"""An AgentCore Gateway with the search Lambda behind it, which no emulator has.

The answers are the ones in AWS's documents: a call that Cedar denies and a tool that
fails are both HTTP 200 with ``isError``, and only the words tell them apart
(https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-using-mcp-call.html).
"""

import asyncio
import json
import threading
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TYPE_CHECKING, Any, override

from claims_handling.adapters import InMemoryPolicySearch
from claims_handling.application import PolicyQuestion, policy_topic_named

if TYPE_CHECKING:
    from collections.abc import Mapping

DENIED = (
    "AuthorizeActionException - Tool Execution Denied: Tool call not allowed due to "
    "policy enforcement [No policy applies to the request (denied by default).]"
)
TOOL_FAILED = "An internal error occurred. Please retry later."


@dataclass(frozen=True, slots=True, kw_only=True)
class Answer:
    """What the Gateway sends instead of passages."""

    status: int = 200
    body: str


def tool_result(text: str, *, is_error: bool) -> Answer:
    """A tool's answer, or its failure, as MCP wraps both."""
    result = {"isError": is_error, "content": [{"type": "text", "text": text}]}
    return Answer(body=json.dumps({"jsonrpc": "2.0", "id": 1, "result": result}))


class AgentGatewayStandIn:
    """Answers ``tools/call`` by searching the real passages in memory."""

    def __init__(self) -> None:
        """Listen on a free port and let everybody in."""
        self.search = InMemoryPolicySearch()
        # Instead of the search.
        self.answer: Answer | None = None
        self.calls: list[dict[str, Any]] = []
        self.headers: list[Mapping[str, str]] = []
        stand_in = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                size = int(self.headers.get("Content-Length", 0))
                asked = json.loads(self.rfile.read(size))
                stand_in.calls.append(asked)
                stand_in.headers.append(dict(self.headers))
                answer = stand_in.answer or stand_in.searched(asked)
                sent = answer.body.encode()
                self.send_response(answer.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(sent)))
                self.end_headers()
                self.wfile.write(sent)

            @override
            def log_message(self, format: str, *args: object) -> None:
                """Say nothing."""

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_port}/mcp"
        threading.Thread(
            target=self._server.serve_forever,
            kwargs={"poll_interval": 0.01},  # or every stop takes half a second
            daemon=True,
        ).start()

    def stop(self) -> None:
        """Free the port."""
        self._server.shutdown()
        self._server.server_close()

    def searched(self, asked: dict[str, Any]) -> Answer:
        """The search Lambda's result, as text."""
        arguments = asked["params"]["arguments"]
        topic = arguments.get("topic")
        found = asyncio.run(
            self.search.find(
                PolicyQuestion(
                    text=arguments["question"],
                    topic=None if topic is None else policy_topic_named(topic),
                )
            )
        )
        passages = [
            {
                "id": passage.id,
                "topic": passage.topic.value,
                "clause_ids": list(passage.clause_ids),
                "text": passage.text,
            }
            for passage in found.passages
        ]
        result = {"passages": passages, "waited_ms": found.waited_ms}
        return tool_result(json.dumps(result), is_error=False)
