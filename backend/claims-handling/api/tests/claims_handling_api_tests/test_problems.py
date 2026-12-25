"""Every failure is a problem document that gives nothing away."""

import json
from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest

from claims_handling.application import ClaimsStoreFailedError, ClaimsUnavailableError
from claims_handling_api.handler import handler

from .requests import DETAILS, call, new_key

if TYPE_CHECKING:
    import io

    from .conftest import Api

NO_CLAIM = "/claims/0190163d-8694-739b-aea5-966c26f8ad91"


@pytest.mark.parametrize(
    ("change", "error"),
    [
        ({"policy_number": "123"}, ("/policy_number", "string_pattern_mismatch")),
        ({"region": "XX"}, ("/region", "literal_error")),
        ({"date_of_loss": "30/04"}, ("/date_of_loss", "date_from_datetime_parsing")),
        ({"colour": "red"}, ("/colour", "extra_forbidden")),
        ({"opened_by": "fax"}, ("/opened_by", "union_tag_invalid")),
    ],
)  # fmt: skip
def test_a_bad_detail_is_named_by_its_path(
    api: Api, change: dict[str, str], error: tuple[str, str]
) -> None:
    """The dialog marks the field, so it needs the path and a code, not a sentence."""
    reply = call(
        api.handler, "POST", "/claims", body={**DETAILS, **change}, key=new_key()
    )

    assert reply.status == HTTPStatus.UNPROCESSABLE_ENTITY
    assert reply.headers["Content-Type"] == "application/problem+json"
    assert reply.json["type"] == "InvalidInput"
    assert reply.json["errors"] == [{"path": error[0], "code": error[1]}]


def test_opening_without_a_key_is_refused(api: Api) -> None:
    """Without one a double click would open two Claims."""
    reply = call(api.handler, "POST", "/claims", body=DETAILS)

    assert reply.status == HTTPStatus.UNPROCESSABLE_ENTITY
    assert [e["path"] for e in reply.json["errors"]] == ["/header/idempotency-key"]


@pytest.mark.parametrize(
    ("query", "path"),
    [
        ({"cursor": ""}, "/query/cursor"),
        ({"cursor": "nonsense"}, "/query/cursor"),
        ({"cursor": "a" * 21 + "!"}, "/query/cursor"),
        ({"cursor": "\u00e9"}, "/query/cursor"),
        # Reads as a Claim's id, but isn't how a page writes it.
        ({"cursor": "A" * 21 + "B"}, "/query/cursor"),
        ({"cursor": "x" * 65}, "/query/cursor"),
        ({"limit": "0"}, "/query/limit"),
        ({"limit": "101"}, "/query/limit"),
    ],
)
def test_a_bad_page_request_is_refused(
    api: Api, query: dict[str, str], path: str
) -> None:
    """Falling back to the first page would repeat Claims without a sign."""
    reply = call(api.handler, "GET", "/claims", query=query)

    assert reply.status == HTTPStatus.UNPROCESSABLE_ENTITY
    assert [e["path"] for e in reply.json["errors"]] == [path]


@pytest.mark.parametrize("groups", [None, "", "claims-supervisor", "admin,analyst"])
def test_only_adjusters_get_in(api: Api, groups: str | None) -> None:
    """Every other role, a Claims Supervisor included, has no Claims to work."""
    reply = call(api.handler, "GET", "/claims", groups=groups)

    assert (reply.status, reply.json["type"]) == (403, "Forbidden")


@pytest.mark.parametrize(("size", "status"), [(64 * 1024, 422), (64 * 1024 + 1, 413)])
def test_a_body_over_64_kb_is_refused_unread(api: Api, size: int, status: int) -> None:
    """API Gateway lets 10 MB through, and parsing that would cost us."""
    reply = call(api.handler, "POST", "/claims", body="x" * size, key=new_key())

    assert (reply.status, reply.json["type"]) == (status, "InvalidInput")


@pytest.mark.parametrize(
    ("error", "status", "category"),
    [
        (ClaimsUnavailableError(dependency="aurora"), 503, "Unavailable"),
        (ClaimsStoreFailedError(dependency="aurora"), 502, "UpstreamFailed"),
        (RuntimeError("planted secret"), 500, "about:blank"),
    ],
)
def test_a_failure_of_ours_says_what_to_do_and_never_what_broke(
    api: Api,
    logs: io.StringIO,
    error: Exception,
    status: int,
    category: str,
) -> None:
    """The leaf's name goes to the log; the caller gets the category only."""
    api.claims.unavailable = error

    reply = call(api.handler, "GET", NO_CLAIM)
    logged = logs.getvalue()

    assert (reply.status, reply.json["type"]) == (status, category)
    assert type(error).__name__ not in reply.text
    assert type(error).__name__ in logged
    assert "planted" not in reply.text + logged


@pytest.mark.parametrize(
    ("error", "counted"),
    [
        (ClaimsUnavailableError(dependency="aurora"), []),
        (RuntimeError("planted secret"), [[1.0]]),
        (None, []),
    ],
)
def test_only_a_bug_is_counted_as_unexpected(
    api: Api,
    capsys: pytest.CaptureFixture[str],
    error: Exception | None,
    counted: list[list[float]],
) -> None:
    """Any one of these emails an operator; a pause of the database must not."""
    api.claims.unavailable = error

    call(api.handler, "GET", NO_CLAIM)

    lines = [json.loads(x) for x in capsys.readouterr().out.splitlines() if "_aws" in x]
    assert [line["UnexpectedErrors"] for line in lines] == counted
    assert "planted" not in str(lines)


def test_no_answer_may_be_cached(api: Api) -> None:
    """A browser or CDN that kept one could show it to the next user."""
    replies = [call(api.handler, "GET", path) for path in ("/claims", NO_CLAIM)]

    assert {reply.headers["Cache-Control"] for reply in replies} == {"no-store"}


def test_a_path_without_a_route_is_a_problem_too(api: Api) -> None:
    """The framework's own answer has another shape."""
    reply = call(api.handler, "GET", "/nothing")

    assert (reply.status, reply.json["type"]) == (404, "NotFound")


def test_a_broken_deployment_still_answers_in_shape(
    logs: io.StringIO,
) -> None:
    """Missing settings fail inside the handler, where the answer has a shape."""
    reply = call(handler, "GET", "/claims")

    assert (reply.status, reply.json["type"]) == (500, "about:blank")
    assert "ValidationError" in logs.getvalue()


def test_logs_name_the_route_and_never_the_person(api: Api, logs: io.StringIO) -> None:
    """Fake PII goes in through every door; none may reach a log line."""
    planted = ["FL12345678", "Dana", "dana@example.com", "planted"]
    call(api.handler, "POST", "/claims", body=DETAILS, key=new_key())
    call(api.handler, "POST", "/claims", body={"planted": "FL12345678"}, key=new_key())
    call(api.handler, "GET", "/claims", query={"cursor": "planted"})
    call(api.handler, "POST", "/claims", body='{"planted', key=new_key())
    call(api.handler, "GET", NO_CLAIM)

    logged = logs.getvalue()
    lines = [json.loads(line) for line in logged.splitlines()]

    assert not [text for text in planted if text in logged]
    assert {line["route"] for line in lines if "route" in line} == {
        "POST /claims",
        "GET /claims",
        "GET /claims/{claim_id}",
    }
    assert {line["status"] for line in lines if "route" in line} == {201, 404, 422}
