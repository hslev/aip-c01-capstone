"""Who gets a Persona's token, what they get, and what is written down about it."""

import base64
import io
import json
import logging
from http import HTTPStatus
from typing import TYPE_CHECKING, Any

import pytest
from opentelemetry.sdk.trace import Span, TracerProvider

from persona_tokens.application import IssuePersonaToken
from persona_tokens.entrypoints import PersonaTokenHandler

from .fakes import (
    DEVELOPER,
    MACHINE_CLIENT,
    PERSONA_IDS,
    WEB_CLIENT,
    InMemoryPasswords,
    InMemoryStaff,
    asking_for,
    id_token,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator


@pytest.fixture
def passwords() -> InMemoryPasswords:
    """What `users:personas` stored."""
    return InMemoryPasswords()


@pytest.fixture
def staff() -> InMemoryStaff:
    """The Personas' users."""
    return InMemoryStaff()


@pytest.fixture
def service(
    passwords: InMemoryPasswords, staff: InMemoryStaff
) -> Iterator[PersonaTokenHandler]:
    """The function, on fakes."""
    service = PersonaTokenHandler(
        build=lambda: IssuePersonaToken(
            web_client_id=WEB_CLIENT,
            developer_group="developer",
            persona_ids=frozenset(PERSONA_IDS),
            username_prefix="persona-",
            passwords=passwords,
            staff=staff,
        )
    )
    yield service
    service.close()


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


@pytest.mark.parametrize("persona_id", PERSONA_IDS)
def test_a_developer_gets_the_personas_id_token_and_its_expiry(
    service: PersonaTokenHandler, persona_id: str
) -> None:
    """Nothing else: a refresh token would outlive the browser tab by days."""
    answer = service(asking_for(persona_id), None)

    assert answer["statusCode"] == HTTPStatus.OK
    assert json.loads(answer["body"]) == {
        "id_token": id_token(
            {"cognito:username": f"persona-{persona_id}", "exp": 1798549200}
        ),
        "expires_at": "2026-12-29T13:00:00Z",
    }
    assert answer["headers"] == {
        "Content-Type": "application/json",
        "Cache-Control": "no-store",
    }


def _problem(answer: dict[str, Any]) -> tuple[int, str]:
    assert answer["headers"] == {
        "Content-Type": "application/problem+json",
        "Cache-Control": "no-store",
    }
    body = json.loads(answer["body"])
    # The shape of the Claims API's problems, so the site reads both alike.
    assert set(body) == {"type", "title", "status", "detail", "errors"}
    assert body["status"] == answer["statusCode"]
    return int(answer["statusCode"]), str(body["type"])


@pytest.mark.parametrize(
    "claims",
    [
        pytest.param({"cognito:groups": "adjuster"}, id="staff"),
        pytest.param({"cognito:groups": "developers"}, id="a similar name"),
        pytest.param({"cognito:groups": ""}, id="no group"),
        # A Persona's own token, or a cloud test's: neither may lead to another.
        pytest.param({"aud": MACHINE_CLIENT}, id="another client"),
        pytest.param({"aud": None}, id="no client"),
    ],
)
def test_nobody_else_gets_a_token(
    service: PersonaTokenHandler, claims: dict[str, object]
) -> None:
    """The gateway lets every valid token of the pool through."""
    event = asking_for(claims={**DEVELOPER, **claims})

    assert _problem(service(event, None)) == (HTTPStatus.FORBIDDEN, "Forbidden")


@pytest.mark.parametrize("raw", ["", "{", '{"persona_id": 1}'])
def test_who_asks_is_judged_before_what_they_ask(
    service: PersonaTokenHandler, logs: io.StringIO, raw: str
) -> None:
    """Someone who may not ask at all learns nothing about how to ask."""
    event = asking_for(raw=raw, claims={**DEVELOPER, "cognito:groups": "adjuster"})

    assert _problem(service(event, None)) == (HTTPStatus.FORBIDDEN, "Forbidden")
    (line,) = _lines(logs)
    assert (line["outcome"], line["error_leaf"]) == ("Forbidden", "NotADeveloperError")


def test_a_token_without_groups_is_refused(service: PersonaTokenHandler) -> None:
    """Cognito leaves the claim out for a user who is in no group."""
    claims = {name: DEVELOPER[name] for name in ("sub", "aud")}

    answer = service(asking_for(claims=claims), None)

    assert _problem(answer) == (HTTPStatus.FORBIDDEN, "Forbidden")


def test_a_developer_may_be_in_other_groups_too(service: PersonaTokenHandler) -> None:
    """API Gateway hands the token's list over as comma-separated text."""
    claims = {**DEVELOPER, "cognito:groups": "adjuster,developer"}

    answer = service(asking_for(claims=claims), None)

    assert answer["statusCode"] == HTTPStatus.OK


@pytest.mark.parametrize("persona_id", ["nobody", "", "Admin", "../evals/adjuster"])
def test_only_the_five_personas_can_be_asked_for(
    service: PersonaTokenHandler, persona_id: str
) -> None:
    """The id becomes part of a parameter's name and of a username."""
    answer = service(asking_for(persona_id), None)

    assert _problem(answer) == (HTTPStatus.NOT_FOUND, "NotFound")


@pytest.mark.parametrize(
    "raw",
    ["", "{", "[]", "{}", '{"persona_id": 1}', '{"persona_id": "admin", "ttl": 1}'],
)
def test_a_malformed_request_is_refused(service: PersonaTokenHandler, raw: str) -> None:
    """Not an internal error: the caller can fix it."""
    answer = service(asking_for(raw=raw), None)

    assert _problem(answer) == (HTTPStatus.UNPROCESSABLE_ENTITY, "InvalidInput")


def test_a_body_that_isnt_what_the_gateway_says_is_malformed(
    service: PersonaTokenHandler,
) -> None:
    """Not an internal error, which would put a stack trace in the log."""
    answer = service({**asking_for(raw="a"), "isBase64Encoded": True}, None)

    assert _problem(answer) == (HTTPStatus.UNPROCESSABLE_ENTITY, "InvalidInput")


def test_a_body_the_gateway_encoded_is_read(service: PersonaTokenHandler) -> None:
    """It does so for the media types an API declares binary."""
    event = asking_for(raw=base64.b64encode(b'{"persona_id": "admin"}').decode())

    answer = service({**event, "isBase64Encoded": True}, None)

    assert answer["statusCode"] == HTTPStatus.OK


def _go_down(_passwords: InMemoryPasswords, staff: InMemoryStaff) -> None:
    staff.is_down = True


def _lose_a_password(passwords: InMemoryPasswords, _staff: InMemoryStaff) -> None:
    del passwords.stored["admin"]


def _change_a_password(_passwords: InMemoryPasswords, staff: InMemoryStaff) -> None:
    staff.passwords["persona-admin"] = "another"


def _break(_passwords: InMemoryPasswords, staff: InMemoryStaff) -> None:
    staff.failure = RuntimeError("secret")


@pytest.mark.parametrize(
    ("happen", "status", "category", "dependency"),
    [
        pytest.param(
            _go_down, HTTPStatus.SERVICE_UNAVAILABLE, "Unavailable", "cognito"
        ),
        pytest.param(_lose_a_password, HTTPStatus.BAD_GATEWAY, "UpstreamFailed", "ssm"),
        pytest.param(
            _change_a_password, HTTPStatus.BAD_GATEWAY, "UpstreamFailed", "cognito"
        ),
        pytest.param(_break, HTTPStatus.INTERNAL_SERVER_ERROR, "about:blank", None),
    ],
)
def test_a_failed_sign_in_says_whether_trying_again_can_help(  # noqa: PLR0913 -- three are what differs per case (expires 2027-12-31)
    service: PersonaTokenHandler,
    passwords: InMemoryPasswords,
    staff: InMemoryStaff,
    logs: io.StringIO,
    *,
    happen: Callable[[InMemoryPasswords, InMemoryStaff], None],
    status: HTTPStatus,
    category: str,
    dependency: str | None,
) -> None:
    """The site offers "Try again", which can't create a missing test user.

    Which of the two services it was is for the log only.
    """
    happen(passwords, staff)

    answer = service(asking_for("admin"), None)

    assert _problem(answer) == (status, category)
    assert "secret" not in answer["body"]
    (line,) = _lines(logs)
    assert line.get("dependency") == dependency


def test_a_missing_test_user_names_the_task_that_creates_it(
    service: PersonaTokenHandler, passwords: InMemoryPasswords
) -> None:
    """The likeliest failure in a new environment."""
    passwords.stored.clear()

    answer = service(asking_for(), None)

    assert "mise run //infra:users:personas" in json.loads(answer["body"])["detail"]


def test_a_failed_start_is_an_answer_too() -> None:
    """Lambda would print the error, message and all, and the caller see no JSON."""

    def build() -> IssuePersonaToken:
        message = "secret"
        raise RuntimeError(message)

    service = PersonaTokenHandler(build=build)
    answer = service(asking_for(), None)
    service.close()

    assert _problem(answer) == (HTTPStatus.INTERNAL_SERVER_ERROR, "about:blank")


def _lines(logs: io.StringIO) -> list[dict[str, Any]]:
    # Where a line comes from and when isn't what these tests are about.
    ignored = {"timestamp", "logger", "location", "message", "service", "stack"}
    return [
        {name: value for name, value in json.loads(line).items() if name not in ignored}
        for line in logs.getvalue().splitlines()
    ]


@pytest.mark.parametrize(
    ("event", "logged"),
    [
        pytest.param(
            asking_for("analyst"),
            {"outcome": "issued", "status": 200, "persona_id": "analyst"},
            id="issued",
        ),
        pytest.param(
            asking_for("analyst", claims={**DEVELOPER, "cognito:groups": "adjuster"}),
            {
                "outcome": "Forbidden",
                "error_leaf": "NotADeveloperError",
                "status": 403,
                "persona_id": "analyst",
            },
            id="refused",
        ),
        pytest.param(
            # Whatever a caller types here could be a name or a password.
            asking_for("dana@example.com"),
            {"outcome": "NotFound", "error_leaf": "UnknownPersonaError", "status": 404},
            id="unknown Persona",
        ),
        pytest.param(
            asking_for(raw='{"persona_id": "analyst", "note": "Dana"}'),
            {
                "outcome": "InvalidInput",
                "error_leaf": "MalformedRequestError",
                "status": 422,
            },
            id="malformed",
        ),
    ],
)
def test_every_request_leaves_one_line(
    service: PersonaTokenHandler,
    logs: io.StringIO,
    event: dict[str, Any],
    logged: dict[str, object],
) -> None:
    """Who became whom has to be answerable, from ids alone."""
    service(event, None)

    assert _lines(logs) == [
        {
            "level": "INFO",
            "sub": "developer-sub",
            "request_id": "request-1",
            **logged,
        }
    ]


def test_an_unexpected_failure_leaves_one_line_with_its_type(
    service: PersonaTokenHandler, staff: InMemoryStaff, logs: io.StringIO
) -> None:
    """A library's message can quote the password it was given."""
    staff.failure = RuntimeError("planted-password-admin")

    service(asking_for("admin"), None)

    assert _lines(logs) == [
        {
            "level": "ERROR",
            "sub": "developer-sub",
            "request_id": "request-1",
            "persona_id": "admin",
            "outcome": "about:blank",
            "error_leaf": "RuntimeError",
            "exception": ["RuntimeError"],
            "status": 500,
        }
    ]
    assert "planted-password" not in logs.getvalue()


def test_neither_a_token_nor_a_password_is_logged(
    service: PersonaTokenHandler, staff: InMemoryStaff, logs: io.StringIO
) -> None:
    """Both are planted: a token of either user, and the Persona's password."""
    event = asking_for("admin")

    issued = json.loads(service(event, None)["body"])["id_token"]
    staff.passwords.clear()
    service(event, None)

    written = logs.getvalue()
    assert len(written.splitlines()) == 2  # noqa: PLR2004 -- the two requests above (expires 2027-12-31)
    planted = [issued, event["headers"]["Authorization"], "planted-password-admin"]
    for secret in planted:
        assert secret not in written
    assert "Dana" not in written


@pytest.fixture
def span() -> Iterator[Span]:
    """The span that the OpenTelemetry layer opens around the handler."""
    tracer = TracerProvider(shutdown_on_exit=False).get_tracer("layer")
    with tracer.start_as_current_span("handler") as span:
        assert isinstance(span, Span)
        yield span


@pytest.mark.parametrize(
    ("event", "searchable"),
    [
        pytest.param(asking_for("analyst"), {"persona_id": "analyst"}, id="issued"),
        pytest.param(
            asking_for("analyst", claims={**DEVELOPER, "cognito:groups": "adjuster"}),
            {"persona_id": "analyst"},
            id="refused",
        ),
        # Traces hold ids only, and this could be a name or a password.
        pytest.param(asking_for("dana@example.com"), {}, id="unknown Persona"),
    ],
)
def test_a_trace_is_found_by_the_persona(
    service: PersonaTokenHandler,
    span: Span,
    event: dict[str, Any],
    searchable: dict[str, object],
) -> None:
    """Also when the request is refused, which is the one someone looks for."""
    service(event, None)

    attributes = dict(span.attributes or {})
    names = attributes.get("aws.xray.annotations", ())
    assert isinstance(names, tuple)
    assert {str(name): attributes[str(name)] for name in names} == searchable
    assert "dana@example.com" not in str(attributes)
