"""What every step of the state machine shares: wiring, logging, failing by category.

A step takes and returns ids and object keys only. The state machine's history keeps
both for 90 days, so a field's value must never be in either.
"""

import logging
import time
from typing import TYPE_CHECKING, Any
from uuid import UUID

from capstone_platform import HandlerRunner, configure_logging, task_error
from capstone_platform.metrics import Metrics
from capstone_platform.tracing import annotate, configure_tracing, trace_id
from claims_handling.adapters import LOG_FIELDS, METRIC_NAMESPACE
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
from claims_handling_pipeline.compose import compose
from claims_handling_pipeline.settings import Settings

if TYPE_CHECKING:
    from collections.abc import Callable, Coroutine, Mapping

    from claims_handling_pipeline.compose import UseCases

type Payload = Mapping[str, Any]
type Step = Callable[[UseCases, Payload], Coroutine[Any, Any, dict[str, object]]]

_CATEGORIES = (
    InvalidInput,
    NotFound,
    Conflict,
    Forbidden,
    Unavailable,
    UpstreamFailed,
)
_log = logging.getLogger(__name__)

SERVICE = "claims-handling-pipeline"
# What the steps count. The names are in ``claims_handling.adapters.Metric``.
metrics = Metrics(namespace=METRIC_NAMESPACE, service=SERVICE)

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


class TaskHandler:
    """The Lambda handler of one step."""

    def __init__(
        self,
        operation: str,
        step: Step,
        *,
        build: Callable[[], tuple[UseCases, HandlerRunner]] = _build,
    ) -> None:
        """Keep ``build``: the first run pays for it, inside the catch-all."""
        self._operation = operation
        self._step = step
        self._build = build
        self._built: tuple[UseCases, HandlerRunner] | None = None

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
        try:
            if self._built is None:
                self._built = self._build()
            use_cases, runner = self._built
            result = runner.run(self._step(use_cases, event))
        except Exception as error:  # noqa: BLE001 -- the entrypoint's one catch-all (expires 2027-12-31)
            failure = task_error(
                error, categories=_CATEGORIES, otherwise=UpstreamFailed.__name__
            )
            _log.exception(
                "step failed",
                extra={
                    **fields,
                    "error_category": type(failure).__name__,
                    "error_leaf": type(error).__name__,
                },
            )
            raise failure from None
        duration_ms = round((time.monotonic() - started) * 1000)
        _log.info("step finished", extra={**fields, "duration_ms": duration_ms})
        return result


def upload_in(event: Payload) -> Upload:
    """The upload that an earlier step named."""
    return Upload(
        claim_id=ClaimId(UUID(event["claim_id"])),
        id=UploadId(UUID(event["upload_id"])),
    )
