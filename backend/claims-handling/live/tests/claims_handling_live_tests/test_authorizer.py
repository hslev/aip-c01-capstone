"""Who may open the WebSocket, and that their token stays a secret (#119)."""

import json
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
from opentelemetry import trace
from opentelemetry.instrumentation.aws_lambda import AwsLambdaInstrumentor

from claims_handling_live import authorizer as entrypoint
from claims_handling_live.authorizer import Authorizer
from claims_handling_live.tokens import IdTokens

from .conftest import span_text
from .id_tokens import ISSUER, POOL_KEY, WEB_CLIENT, id_token, published

if TYPE_CHECKING:
    import io

    from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
        InMemorySpanExporter,
    )

ARN = "arn:aws:execute-api:eu-central-1:123456789012:api/ws/$connect"


def _authorizer() -> Authorizer:
    return Authorizer(
        build=lambda: IdTokens(
            issuer=ISSUER,
            audiences=[WEB_CLIENT],
            fetch_keys=lambda: published(POOL_KEY),
        )
    )


def _connecting(protocols: str | None, *, name: str = "Sec-WebSocket-Protocol") -> Any:  # noqa: ANN401 -- an event, as Lambda's JSON gives it (expires 2027-12-31)
    """A ``$connect`` as API Gateway documents it for a REQUEST authorizer."""
    headers = {"Host": "example.cloudfront.net", "Origin": "https://example.org"}
    if protocols is not None:
        headers[name] = protocols
    return {
        "type": "REQUEST",
        "methodArn": ARN,
        "headers": headers,
        "multiValueHeaders": {key: [value] for key, value in headers.items()},
        "requestContext": {
            "routeKey": "$connect",
            "eventType": "CONNECT",
            "connectionId": "c-1",
            "stage": "ws",
        },
    }


def _effect(answer: dict[str, Any]) -> str:
    (statement,) = answer["policyDocument"]["Statement"]
    assert (statement["Action"], statement["Resource"]) == ("execute-api:Invoke", ARN)
    return str(statement["Effect"])


@pytest.mark.parametrize("name", ["Sec-WebSocket-Protocol", "sec-websocket-protocol"])
def test_an_adjuster_may_connect(name: str) -> None:
    """API Gateway passes the name on as it came, and HTTP doesn't mind its case."""
    answer = _authorizer()(_connecting(f"capstone.v1, {id_token()}", name=name), None)

    assert _effect(answer) == "Allow"
    assert answer["principalId"] == "dana-sub"
    assert answer["context"] == {"sub": "dana-sub"}


@pytest.mark.parametrize(
    "protocols",
    [
        pytest.param(None, id="nothing offered"),
        pytest.param("capstone.v1", id="no token"),
        pytest.param(id_token(), id="only a token"),
        pytest.param(f"capstone.v2, {id_token()}", id="another protocol"),
        pytest.param(f"capstone.v1, {id_token()}, more", id="a third protocol"),
        pytest.param(f"capstone.v1, {id_token(exp=1)}", id="a token that is over"),
    ],
)
def test_anyone_else_may_not(protocols: str | None) -> None:
    """And no context says whose token it nearly was."""
    answer = _authorizer()(_connecting(protocols), None)

    assert _effect(answer) == "Deny"
    assert answer.keys() == {"principalId", "policyDocument"}


def test_a_function_that_breaks_refuses(logs: io.StringIO) -> None:
    """An answer that isn't a policy would be a 500, with the error in the log."""

    def broken() -> IdTokens:
        msg = "planted"
        raise RuntimeError(msg)

    answer = Authorizer(build=broken)(_connecting(f"capstone.v1, {id_token()}"), None)

    assert _effect(answer) == "Deny"
    assert json.loads(logs.getvalue())["error_leaf"] == "RuntimeError"
    assert "planted" not in logs.getvalue()


@pytest.mark.parametrize("outcome", ["allowed", "refused", "broken"])
def test_the_token_reaches_no_log_no_answer_and_no_trace(
    logs: io.StringIO,
    spans: InMemorySpanExporter,
    monkeypatch: pytest.MonkeyPatch,
    outcome: str,
) -> None:
    """Under the instrumentation that the OpenTelemetry layer puts around it."""
    token = id_token(aud=WEB_CLIENT if outcome == "allowed" else "another-app")
    build = _authorizer()
    if outcome == "broken":
        # A bug could have the token in its message; Lambda would print it.
        def broken() -> IdTokens:
            raise RuntimeError(token)

        build = Authorizer(build=broken)
    monkeypatch.setattr(entrypoint, "handler", build)
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "authorizer")
    monkeypatch.setenv("_HANDLER", "claims_handling_live.authorizer.handler")
    context = SimpleNamespace(
        invoked_function_arn="arn:aws:lambda:eu-central-1:123456789012:function:a",
        aws_request_id="r-1",
        function_name="authorizer",
    )
    instrumentor = AwsLambdaInstrumentor()
    instrumentor.instrument(tracer_provider=trace.get_tracer_provider())
    try:
        answer = entrypoint.handler(_connecting(f"capstone.v1, {token}"), context)
    finally:
        instrumentor.uninstrument()

    everything = "\n".join([logs.getvalue(), json.dumps(answer), span_text(spans)])
    for part in token.split("."):
        assert part not in everything
    assert "Dana Reyes" not in everything
