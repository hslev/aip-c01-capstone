"""The one place where a failure becomes an HTTP answer (ADR 0003, RFC 9457).

The shape is the Claims API's, but not its code: tooling never imports a context, and
this service stays out of the published contracts.
"""

from http import HTTPStatus
from typing import TypedDict

from persona_tokens.application import (
    Forbidden,
    InvalidInput,
    NotFound,
    Unavailable,
    UpstreamFailed,
)


class Problem(TypedDict):
    """The problem document, as the caller gets it."""

    type: str
    title: str
    status: int
    detail: str
    errors: list[object]


_ANSWERS: dict[type, tuple[HTTPStatus, str]] = {
    Forbidden: (
        HTTPStatus.FORBIDDEN,
        "Only a developer who signed in on the site can become a Persona.",
    ),
    InvalidInput: (
        HTTPStatus.UNPROCESSABLE_ENTITY,
        'The body has to be {"persona_id": "<id>"}.',
    ),
    NotFound: (HTTPStatus.NOT_FOUND, "There is no such Persona."),
    Unavailable: (
        HTTPStatus.SERVICE_UNAVAILABLE,
        "The service can't answer right now. Try again in a few seconds.",
    ),
    UpstreamFailed: (
        HTTPStatus.BAD_GATEWAY,
        "This Persona's test user can't sign in."
        " `mise run //infra:users:personas` repairs it.",
    ),
}
_UNEXPECTED = "about:blank"


def problem_for(error: Exception) -> Problem:
    """The problem document for ``error``; its leaf goes to the log only."""
    for cls in type(error).__mro__:
        if cls in _ANSWERS:
            status, detail = _ANSWERS[cls]
            return _problem(cls.__name__, status, detail)
    return _problem(
        _UNEXPECTED, HTTPStatus.INTERNAL_SERVER_ERROR, "Something went wrong."
    )


def _problem(category: str, status: HTTPStatus, detail: str) -> Problem:
    return {
        "type": category,
        "title": status.phrase,
        "status": status.value,
        "detail": detail,
        "errors": [],
    }
