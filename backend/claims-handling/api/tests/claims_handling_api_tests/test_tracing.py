"""A request's trace is found by the ids it is about."""

import json
import uuid
from typing import TYPE_CHECKING

import pytest
from opentelemetry.sdk.trace import Span, TracerProvider

from .requests import DETAILS, call, new_key

if TYPE_CHECKING:
    import io
    from collections.abc import Iterator

    from .conftest import Api


@pytest.fixture
def span() -> Iterator[Span]:
    """The span that the OpenTelemetry layer opens around the handler."""
    tracer = TracerProvider(shutdown_on_exit=False).get_tracer("layer")
    with tracer.start_as_current_span("handler") as span:
        assert isinstance(span, Span)
        yield span


def _searchable(span: Span) -> dict[str, object]:
    attributes = dict(span.attributes or {})
    names = attributes.get("aws.xray.annotations", ())
    assert isinstance(names, tuple)
    return {str(name): attributes[str(name)] for name in names}


def test_opening_by_upload_names_the_claim_and_the_upload(api: Api, span: Span) -> None:
    """The upload's id leads on to the trace of its pipeline run."""
    opened = call(
        api.handler, "POST", "/claims", body={"opened_by": "upload"}, key=new_key()
    )

    assert _searchable(span) == {
        "claim_id": opened.json["claim_id"],
        "upload_id": opened.json["upload"]["upload_id"],
    }


def test_asking_for_a_claim_names_it_even_when_it_isnt_there(
    api: Api, span: Span
) -> None:
    """The request that failed is the one someone looks for."""
    claim_id = str(uuid.uuid4())

    call(api.handler, "GET", f"/claims/{claim_id}")

    assert _searchable(span) == {"claim_id": claim_id}


def test_the_request_log_names_the_trace(
    api: Api, span: Span, logs: io.StringIO
) -> None:
    """The access log has the request id, and this line leads on to the trace."""
    call(api.handler, "POST", "/claims", body=DETAILS, key=new_key())

    line = json.loads(logs.getvalue().splitlines()[-1])
    plain = f"{span.get_span_context().trace_id:032x}"
    assert line["request_id"]
    assert line["trace_id"] == f"1-{plain[:8]}-{plain[8:]}"


def test_submitting_a_review_names_the_claim(api: Api, span: Span) -> None:
    """Also when it is refused, before anything about the Claim was read."""
    claim_id = str(uuid.uuid4())

    call(api.handler, "POST", f"/claims/{claim_id}/review", body={"fields": {}})

    assert _searchable(span) == {"claim_id": claim_id}
