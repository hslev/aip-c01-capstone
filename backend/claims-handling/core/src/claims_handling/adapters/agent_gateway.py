"""The settlement agent's way to its tools: AgentCore Gateway, one signed POST a call.

The Gateway speaks MCP. A single ``tools/call`` needs no session and no handshake, so
an MCP client would add a dependency and nothing else.
"""

import asyncio
import json
from functools import partial
from http import HTTPStatus
from typing import TYPE_CHECKING, Any, Final

from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest
from botocore.exceptions import NoCredentialsError
from botocore.httpsession import URLLib3Session

from claims_handling.adapters.aws_errors import translated
from claims_handling.application import (
    PolicyFindings,
    PolicySearchDeniedError,
    PolicySearchFailedError,
    PolicySearchUnavailableError,
)
from claims_handling.domain import ClauseId, Passage, PolicyTopic

if TYPE_CHECKING:
    from collections.abc import Mapping

    from boto3.session import Session

    from claims_handling.application import PolicyQuestion

_GATEWAY = "agent-gateway"
_SIGNED_FOR = "bedrock-agentcore"
# The only version our Gateway offers.
_PROTOCOL = "2025-11-25"
# `<target>___<tool>`; a `tofu test` compares it with the Gateway's.
_SEARCH_POLICY: Final = "search-policy___search_policy"

# A denied call and a failed tool are both HTTP 200 with `isError`, and only the words
# tell them apart. They are from AWS's documents; the `cloud` test checks the first.
_DENIED = "AuthorizeActionException"
_TOOL_FAILED = "An internal error occurred. Please retry later."

_failures = partial(
    translated,
    _GATEWAY,
    unavailable=PolicySearchUnavailableError,
    failed=PolicySearchFailedError,
)


class GatewayPolicySearch:
    """Implements ``PolicySearch`` for whoever may only reach the agent's Gateway.

    The Gateway hides why a tool failed, so every failure of the search Lambda is
    unavailable here, also one that won't pass.
    """

    def __init__(self, *, session: Session, url: str) -> None:
        """Take the session whose role calls, and the Gateway's address."""
        self._session = session
        self._url = url
        # Longer than the search Lambda may take, which waits for its database. Nothing
        # is sent twice: a second search would wait just as long.
        self._http = URLLib3Session(
            timeout=(2, 170),  # ty: ignore[invalid-argument-type] -- the stubs miss botocore's (connect, read) pair (expires 2027-12-31)
        )

    async def find(self, question: PolicyQuestion) -> PolicyFindings:
        """Search through the Gateway; the Lambda does the waiting."""
        arguments = {"question": question.text}
        if question.topic is not None:
            arguments["topic"] = question.topic.value
        with _failures():
            status, body = await asyncio.to_thread(
                self._post, _SEARCH_POLICY, arguments
            )
        _check_status(status)
        try:
            result = json.loads(body)["result"]
            text = result["content"][0]["text"]
            if result["isError"]:
                raise _tool_error(text)
            return _findings(json.loads(text))
        except (LookupError, TypeError, ValueError) as error:
            raise PolicySearchFailedError(dependency=_GATEWAY) from error

    def _post(self, tool: str, arguments: Mapping[str, str]) -> tuple[int, bytes]:
        call = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": tool, "arguments": arguments},
        }
        request = AWSRequest(
            method="POST",
            url=self._url,
            data=json.dumps(call).encode(),
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
                "MCP-Protocol-Version": _PROTOCOL,
            },
        )
        # Asked for on every call: a role's credentials expire.
        credentials = self._session.get_credentials()
        if credentials is None:
            raise NoCredentialsError
        SigV4Auth(credentials, _SIGNED_FOR, self._session.region_name).add_auth(request)
        response = self._http.send(request.prepare())
        return response.status_code, response.content


def _check_status(status: int) -> None:
    if status == HTTPStatus.OK:
        return
    if status == HTTPStatus.FORBIDDEN:
        raise PolicySearchDeniedError(denied_by="iam")
    if (
        status == HTTPStatus.TOO_MANY_REQUESTS
        or status >= HTTPStatus.INTERNAL_SERVER_ERROR
    ):
        raise PolicySearchUnavailableError(dependency=_GATEWAY)
    raise PolicySearchFailedError(dependency=_GATEWAY)


def _tool_error(text: str) -> Exception:
    if text.startswith(_DENIED):
        return PolicySearchDeniedError(denied_by="cedar")
    if text == _TOOL_FAILED:
        return PolicySearchUnavailableError(dependency=_GATEWAY)
    return PolicySearchFailedError(dependency=_GATEWAY)


def _findings(found: Mapping[str, Any]) -> PolicyFindings:
    return PolicyFindings(
        passages=tuple(_passage(passage) for passage in found["passages"]),
        waited_ms=found["waited_ms"],
    )


def _passage(sent: Mapping[str, Any]) -> Passage:
    clause_ids = sent["clause_ids"]
    if not isinstance(clause_ids, list):
        raise TypeError
    return Passage(
        id=sent["id"],
        topic=PolicyTopic(sent["topic"]),
        clause_ids=tuple(ClauseId(clause_id) for clause_id in clause_ids),
        text=sent["text"],
    )
