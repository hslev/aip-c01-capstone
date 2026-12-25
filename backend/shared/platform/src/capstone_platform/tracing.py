"""What we add to the traces that the OpenTelemetry Lambda layer makes (ADR 0002).

Needs the ``telemetry`` extra. The layer opens a span around each handler and one
around each AWS call, and sends them to X-Ray. Without it, in tests and in Floci,
everything here does nothing.
"""

from typing import TYPE_CHECKING

from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

from capstone_platform.service_version import service_version

if TYPE_CHECKING:
    from uuid import UUID

    from opentelemetry.context import Context
    from opentelemetry.trace import Span

# X-Ray can search only the attributes that a span names here.
_ANNOTATIONS = "aws.xray.annotations"


def configure_tracing(*, distribution: str) -> None:
    """Keep other people's words out of every span, and name the running release.

    Call it once, at module scope of the entrypoint, before the first AWS call.
    ``distribution`` is the deployable whose version the spans carry.
    """
    # Only the SDK's provider has it, and the SDK is the layer's, not ours.
    add = getattr(trace.get_tracer_provider(), "add_span_processor", None)
    if add is not None:
        add(_SafeSpans(version=service_version(distribution)))


def annotate(**ids: str | UUID) -> None:
    """Make the current invocation's trace searchable by ``ids``. Ids only, ever."""
    span = trace.get_current_span()
    if not span.is_recording():
        return
    known = getattr(span, "attributes", None) or {}
    names = [*known.get(_ANNOTATIONS, ())]
    names += [name for name in ids if name not in names]
    span.set_attributes({name: str(value) for name, value in ids.items()})
    span.set_attribute(_ANNOTATIONS, names)


def trace_id() -> str | None:
    """The current trace's id the way X-Ray writes it, for the logs."""
    context = trace.get_current_span().get_span_context()
    if not context.is_valid:
        return None
    plain = trace.format_trace_id(context.trace_id)
    return f"1-{plain[:8]}-{plain[8:]}"


def trace_header() -> str | None:
    """The current span as X-Ray's trace header, for a call that takes it as data.

    What the receiver of an event does then joins this trace.
    """
    root, context = trace_id(), trace.get_current_span().get_span_context()
    if root is None:
        return None
    parent = trace.format_span_id(context.span_id)
    return f"Root={root};Parent={parent};Sampled={int(context.trace_flags.sampled)}"


class _SafeSpans:
    """A span processor that lets a failure say its type, never its message.

    An AWS error can quote the request: Postgres repeats the row it refused. The
    instrumentation puts that text into the span's status and its exception event,
    so each span gets its own two methods to write them. A finished span can't be
    changed any more, which is why this happens when one starts.
    """

    def __init__(self, *, version: str) -> None:
        self._version = version

    def on_start(self, span: Span, parent_context: Context | None = None) -> None:  # noqa: ARG002 -- the SDK's own signature (expires 2027-12-31)
        span.set_attribute("service.version", self._version)
        set_status = span.set_status

        def set_code(
            status: Status | StatusCode, description: str | None = None
        ) -> None:
            del description
            code = status.status_code if isinstance(status, Status) else status
            set_status(Status(code))

        def record_type(exception: BaseException, *_: object, **__: object) -> None:
            span.add_event("exception", {"exception.type": type(exception).__name__})

        vars(span).update(set_status=set_code, record_exception=record_type)

    def _on_ending(self, span: Span) -> None:
        """Nothing: the SDK calls it on every processor."""

    def on_end(self, span: object) -> None:
        """Nothing: a finished span is read-only."""

    def shutdown(self) -> None:
        """Nothing to close."""

    def force_flush(self, timeout_millis: int = 30000) -> bool:  # noqa: ARG002 -- the SDK's own signature (expires 2027-12-31)
        """Nothing is held back."""
        return True
