"""The one place where a failure becomes an HTTP answer (ADR 0003, RFC 9457)."""

import logging
from http import HTTPStatus
from typing import TYPE_CHECKING

from aws_lambda_powertools.event_handler import Response
from aws_lambda_powertools.event_handler.exceptions import NotFoundError
from aws_lambda_powertools.event_handler.openapi.exceptions import (
    RequestUnsupportedContentType,
    RequestValidationError,
)
from aws_lambda_powertools.utilities.idempotency.exceptions import (
    IdempotencyAlreadyInProgressError,
    IdempotencyPersistenceLayerError,
    IdempotencyValidationError,
)

from claims_handling.adapters import Metric
from claims_handling.application import (
    Conflict,
    Forbidden,
    IncompleteReviewError,
    InvalidInput,
    NotFound,
    Unavailable,
    UpstreamFailed,
)
from claims_handling_api.telemetry import metrics
from contracts.claims_handling.api import Problem, ProblemError

if TYPE_CHECKING:
    from contracts.claims_handling.api import ProblemType

_log = logging.getLogger(__name__)

PROBLEM_JSON = "application/problem+json"

_STATUS: dict[ProblemType, HTTPStatus] = {
    "InvalidInput": HTTPStatus.UNPROCESSABLE_ENTITY,
    "NotFound": HTTPStatus.NOT_FOUND,
    "Conflict": HTTPStatus.CONFLICT,
    "Forbidden": HTTPStatus.FORBIDDEN,
    "Unavailable": HTTPStatus.SERVICE_UNAVAILABLE,
    "UpstreamFailed": HTTPStatus.BAD_GATEWAY,
    "about:blank": HTTPStatus.INTERNAL_SERVER_ERROR,
}
_DETAIL: dict[ProblemType, str] = {
    "InvalidInput": "The request has values that can't be accepted.",
    "NotFound": "There is nothing here, or it isn't yours.",
    "Conflict": "The request doesn't fit the current state.",
    "Forbidden": "Your role doesn't allow this.",
    "Unavailable": "The service can't answer right now. Try again in a few seconds.",
    "UpstreamFailed": "Something this service depends on failed.",
    "about:blank": "Something went wrong.",
}
_CATEGORIES: dict[type, ProblemType] = {
    InvalidInput: "InvalidInput",
    NotFound: "NotFound",
    Conflict: "Conflict",
    Forbidden: "Forbidden",
    Unavailable: "Unavailable",
    UpstreamFailed: "UpstreamFailed",
    # What the framework raises, by the same meanings.
    RequestValidationError: "InvalidInput",
    RequestUnsupportedContentType: "InvalidInput",
    NotFoundError: "NotFound",
    IdempotencyValidationError: "InvalidInput",
    IdempotencyAlreadyInProgressError: "Conflict",
    IdempotencyPersistenceLayerError: "Unavailable",
}
_KEY_REUSED = ProblemError(path="/header/Idempotency-Key", code="reused")
# Inputs that travel outside the body; every other field is a body property.
_QUERY_FIELDS = frozenset({"cursor"})
# How `opened_by` tells the two bodies apart. Pydantic puts the chosen one into the
# location of its fields' errors, and names no field when it can't choose.
_BODY_KINDS = frozenset({"form", "upload"})
_NO_KIND = ("union_tag_invalid", "union_tag_not_found")


def problem(
    category: ProblemType,
    *,
    status: HTTPStatus | None = None,
    detail: str | None = None,
    errors: list[ProblemError] | None = None,
) -> Response[str]:
    """Build the answer for ``category``; override what a special case needs."""
    status = status or _STATUS[category]
    body = Problem(
        type=category,
        title=status.phrase,
        status=status,
        detail=detail or _DETAIL[category],
        errors=errors or [],
    )
    return Response(
        status_code=status, content_type=PROBLEM_JSON, body=body.model_dump_json()
    )


def category_of(error: Exception) -> ProblemType:
    """The one of the six it belongs to, or none of them."""
    return next(
        (_CATEGORIES[cls] for cls in type(error).__mro__ if cls in _CATEGORIES),
        "about:blank",
    )


def problem_for(error: Exception) -> Response[str]:
    """Answer with the error's category; its leaf goes to the log only."""
    category = category_of(error)
    if category == "about:blank":
        metrics.count(Metric.UNEXPECTED_ERRORS)
    response = problem(category, errors=_errors_of(error))
    unexpected = response.status_code >= HTTPStatus.INTERNAL_SERVER_ERROR
    _log.log(
        logging.ERROR if unexpected else logging.INFO,
        "request failed",
        exc_info=error if unexpected else None,
        extra={
            "error_category": category,
            "error_leaf": type(error).__name__,
            "status": response.status_code,
        },
    )
    return response


def _errors_of(error: Exception) -> list[ProblemError]:
    match error:
        case IncompleteReviewError():
            return [
                ProblemError(path=f"/fields/{p.field}", code=p.code)
                for p in error.field_problems()
            ]
        case InvalidInput():
            return [
                ProblemError(path=_path_of(p.field), code=p.code)
                for p in error.field_problems()
            ]
        case RequestUnsupportedContentType() | RequestValidationError():
            return [
                ProblemError(path=_pointer(e["loc"], code=e["type"]), code=e["type"])
                for e in error.errors()
            ]
        case IdempotencyValidationError():
            return [_KEY_REUSED]
        case _:
            return []


def _path_of(field: str) -> str:
    return f"/query/{field}" if field in _QUERY_FIELDS else f"/{field}"


def _pointer(loc: tuple[str | int, ...], *, code: str) -> str:
    # The body is what a pointer points into, so only other places are named.
    match loc:
        case ("body", "fields", key, *_):
            # A decision is marked as a whole, whichever part of it is wrong.
            return f"/fields/{key}"
        case ("body", *_) if code in _NO_KIND:
            return "/opened_by"
        case ("body", kind, *rest) if kind in _BODY_KINDS:
            parts = rest
        case ("body", *rest):
            parts = rest
        case _:
            parts = loc
    return "/" + "/".join(str(part) for part in parts)
