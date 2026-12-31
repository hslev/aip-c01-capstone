"""What every function here shares: wiring, logging, failing by category.

A step of the state machine takes and returns ids and object keys only. Its history
keeps both for 90 days, so a field's value must never be in either.
"""

import logging
import time
from typing import TYPE_CHECKING, Any
from uuid import UUID

from capstone_platform import HandlerRunner, LambdaShell, configure_logging
from capstone_platform.tracing import annotate, configure_tracing, trace_id
from claims_handling.adapters import LOG_FIELDS
from claims_handling.application import (
    ClaimId,
    Conflict,
    Forbidden,
    InvalidInput,
    NotFound,
    Unavailable,
    Upload,
    UploadId,
    UpstreamFailed,
)
from claims_handling_pipeline.compose import UseCases, compose, compose_policy_index
from claims_handling_pipeline.settings import PolicyIndexSettings, Settings
from claims_handling_pipeline.telemetry import SERVICE

if TYPE_CHECKING:
    from collections.abc import Callable, Coroutine, Mapping

    from claims_handling_pipeline.compose import PolicyIndex

type Payload = Mapping[str, Any]
type Step[Wired] = Callable[[Wired, Payload], Coroutine[Any, Any, dict[str, object]]]

_CATEGORIES = (
    InvalidInput,
    NotFound,
    Conflict,
    Forbidden,
    Unavailable,
    UpstreamFailed,
)
_log = logging.getLogger(__name__)

configure_logging(
    service=SERVICE,
    first_party=["claims_handling", "claims_handling_pipeline", "capstone_platform"],
    fields=LOG_FIELDS,
    trace_id=trace_id,
)
configure_tracing(distribution=SERVICE)


def _build() -> tuple[UseCases, HandlerRunner]:
    settings = Settings()
    return compose(settings), HandlerRunner(max_workers=settings.concurrency)


def build_policy_index() -> tuple[PolicyIndex, HandlerRunner]:
    """Wire the functions around the Policy's search index."""
    settings = PolicyIndexSettings()
    return compose_policy_index(settings), HandlerRunner(
        max_workers=settings.concurrency
    )


class Handler[Wired]:
    """The Lambda handler of one function."""

    def __init__(
        self,
        operation: str,
        step: Step[Wired],
        *,
        build: Callable[[], tuple[Wired, HandlerRunner]],
    ) -> None:
        """Keep ``build``: the first run pays for it, inside the catch-all."""
        self._operation = operation
        self._step = step
        self._shell = LambdaShell(
            build=build,
            failed="step failed",
            categories=_CATEGORIES,
            otherwise=UpstreamFailed.__name__,
        )

    def __call__(self, event: Payload, _context: object) -> dict[str, object]:
        """Run the step once.

        Raises:
            Exception: named after one of the six categories of ADR 0003, with the
                leaf's name as its message. A bug fails as ``UpstreamFailed``: the
                same input would only find it again.
        """
        started = time.monotonic()
        ids = {name: event[name] for name in ("claim_id", "upload_id") if name in event}
        fields = {"operation": self._operation, **ids}
        annotate(**ids)
        result = self._shell.run(lambda wired: self._step(wired, event), fields=fields)
        duration_ms = round((time.monotonic() - started) * 1000)
        _log.info("step finished", extra={**fields, "duration_ms": duration_ms})
        return result


class TaskHandler(Handler[UseCases]):
    """The Lambda handler of one step, wired like every other step."""

    def __init__(
        self,
        operation: str,
        step: Step[UseCases],
        *,
        build: Callable[[], tuple[UseCases, HandlerRunner]] = _build,
    ) -> None:
        """Take the step."""
        super().__init__(operation, step, build=build)


def upload_in(event: Payload) -> Upload:
    """The upload that an earlier step named."""
    return Upload(
        claim_id=ClaimId(UUID(event["claim_id"])),
        id=UploadId(UUID(event["upload_id"])),
    )
