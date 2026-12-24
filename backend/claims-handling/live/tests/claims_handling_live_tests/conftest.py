"""The functions' own wiring, and everything they could give away."""

import io
import json
import logging
from typing import TYPE_CHECKING, cast

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from capstone_platform import HandlerRunner
from claims_handling.adapters import (
    InMemoryConnections,
    InMemoryMetrics,
    InMemorySockets,
    SystemClock,
)
from claims_handling.application import Connect, Disconnect, NotifyAdjuster
from claims_handling_live.compose import UseCases

if TYPE_CHECKING:
    from collections.abc import Iterator

    from claims_handling_live.route import Build


@pytest.fixture
def logs(monkeypatch: pytest.MonkeyPatch) -> io.StringIO:
    """What the Lambda's own log handler writes; pytest adds others beside it."""
    (ours,) = [
        handler
        for handler in logging.getLogger().handlers
        if type(handler) is logging.StreamHandler
    ]
    written = io.StringIO()
    monkeypatch.setattr(ours, "stream", written)
    return written


@pytest.fixture
def spans(monkeypatch: pytest.MonkeyPatch) -> InMemorySpanExporter:
    """What would leave for X-Ray, once a test instruments a handler."""
    provider = TracerProvider(shutdown_on_exit=False)
    exporter = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(trace, "get_tracer_provider", lambda: provider)
    return exporter


def span_text(exporter: InMemorySpanExporter) -> str:
    """Every finished span as text; there has to be one."""
    finished = exporter.get_finished_spans()
    assert finished
    return json.dumps([json.loads(span.to_json()) for span in finished])


@pytest.fixture
def connections() -> InMemoryConnections:
    """Nobody is connected yet."""
    return InMemoryConnections()


@pytest.fixture
def sockets() -> InMemorySockets:
    """Every page is still there."""
    return InMemorySockets()


@pytest.fixture
def build(
    connections: InMemoryConnections, sockets: InMemorySockets
) -> Iterator[Build]:
    """The use cases in memory."""
    runner = HandlerRunner(max_workers=1)
    use_cases = UseCases(
        connect=Connect(connections=connections, clock=SystemClock()),
        disconnect=Disconnect(connections=connections),
        notify_adjuster=NotifyAdjuster(
            connections=connections, sockets=sockets, metrics=InMemoryMetrics()
        ),
    )
    yield cast("Build", lambda: (use_cases, runner))
    runner.close()
