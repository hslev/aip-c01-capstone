"""What a span carries to X-Ray: searchable ids, and nobody's data (#112).

The spans here come from the instrumentation the OpenTelemetry layer runs around a
handler, at the versions the layer holds.
"""

import json
from typing import TYPE_CHECKING

import boto3
import pytest
from botocore.exceptions import ClientError
from opentelemetry import trace
from opentelemetry.instrumentation.botocore import BotocoreInstrumentor
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from capstone_platform.tracing import (
    annotate,
    configure_tracing,
    trace_header,
    trace_id,
)

if TYPE_CHECKING:
    from collections.abc import Iterator

    from opentelemetry.sdk.trace import ReadableSpan

PLANTED = "Mary Jones"


@pytest.fixture
def provider(monkeypatch: pytest.MonkeyPatch) -> TracerProvider:
    """The process's tracer provider, as the layer sets it before our code loads."""
    provider = TracerProvider(shutdown_on_exit=False)
    monkeypatch.setattr(trace, "get_tracer_provider", lambda: provider)
    return provider


@pytest.fixture
def exported(provider: TracerProvider) -> Iterator[InMemorySpanExporter]:
    """Everything that would leave the function."""
    exporter = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    configure_tracing(distribution="capstone-platform")
    BotocoreInstrumentor().instrument(tracer_provider=provider)
    yield exporter
    BotocoreInstrumentor().uninstrument()


def _text(spans: tuple[ReadableSpan, ...]) -> str:
    return json.dumps([json.loads(span.to_json()) for span in spans])


def test_ids_become_annotations(
    provider: TracerProvider, exported: InMemorySpanExporter
) -> None:
    """X-Ray searches only the attributes a span lists as annotations."""
    with provider.get_tracer("layer").start_as_current_span("handler"):
        annotate(claim_id="c-1")
        annotate(upload_id="u-1", claim_id="c-1")

    (span,) = exported.get_finished_spans()
    attributes = dict(span.attributes or {})
    assert (attributes["claim_id"], attributes["upload_id"]) == ("c-1", "u-1")
    assert attributes["aws.xray.annotations"] == ("claim_id", "upload_id")
    assert "service.version" in attributes


def test_what_aws_answered_stays_out_of_an_automatic_span(
    provider: TracerProvider,
    exported: InMemorySpanExporter,
    moto: str,
) -> None:
    """The Data API quotes the row in its error; the span may say only that it failed.

    A missing object stands in for it: like Postgres, it answers with its own words.
    """
    s3 = boto3.session.Session().client("s3", endpoint_url=moto)
    s3.meta.events.register(
        "after-call.s3.GetObject",
        lambda parsed, **_: parsed["Error"].update(Message=f"Key (name)=({PLANTED})"),
    )
    s3.create_bucket(Bucket="intake")

    with (
        provider.get_tracer("layer").start_as_current_span("handler"),
        pytest.raises(ClientError, match=PLANTED),
    ):
        s3.get_object(Bucket="intake", Key="missing")

    spans = exported.get_finished_spans()
    call = next(span for span in spans if span.name == "S3.GetObject")
    assert not call.status.is_ok
    assert [dict(event.attributes or {}) for event in call.events] == [
        {"exception.type": "NoSuchKey"}
    ]
    assert PLANTED not in _text(spans)


def test_our_own_failing_span_keeps_its_message_too(
    provider: TracerProvider, exported: InMemorySpanExporter
) -> None:
    """The layer records what a handler raises, and so does any span of ours."""
    with (
        pytest.raises(ValueError, match=PLANTED),
        provider.get_tracer("ours").start_as_current_span("step"),
    ):
        raise ValueError(PLANTED)

    (span,) = exported.get_finished_spans()
    assert not span.status.is_ok
    assert PLANTED not in _text((span,))


def test_the_trace_id_reads_as_x_ray_writes_it(provider: TracerProvider) -> None:
    """An operator pastes it from a log line into the console's search."""
    assert trace_id() is None
    with provider.get_tracer("layer").start_as_current_span("handler") as span:
        found = trace_id()

    plain = f"{span.get_span_context().trace_id:032x}"
    assert found == f"1-{plain[:8]}-{plain[8:]}"


def test_an_event_carries_the_span_that_published_it(
    provider: TracerProvider,
) -> None:
    """In the form that X-Ray documents for its trace header."""
    assert trace_header() is None
    with provider.get_tracer("layer").start_as_current_span("handler") as span:
        found = trace_header()
        root = trace_id()

    parent = f"{span.get_span_context().span_id:016x}"
    assert found == f"Root={root};Parent={parent};Sampled=1"


def test_without_the_layer_nothing_happens() -> None:
    """Tests, Floci and cost-guard run the same code with no provider."""
    configure_tracing(distribution="capstone-platform")
    annotate(claim_id="c-1")
