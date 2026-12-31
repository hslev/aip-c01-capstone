"""Submitting a Review over HTTP."""

import json
from http import HTTPStatus
from typing import TYPE_CHECKING, Any, get_args

import pytest

from claims_handling.application import ExtractionFailure, ReviewSignalFailedError
from claims_handling.domain import Reading
from contracts.claims_handling.api import FieldKey

from .extraction import TASK_TOKEN, let_extraction_fail, let_extraction_finish
from .requests import BY_UPLOAD, DANA, SAM, call, new_key

if TYPE_CHECKING:
    import io

    from .conftest import Api
    from .requests import Reply

ACCEPT = {"decision": "accept"}
READ = {
    "policy_number": "TX87654321",
    "policyholder_name": "Marisol Vance",
    "property_state": "TX",
    "date_of_loss": "04/29/2026",
    "net_amount_claimed": "$60,790.55",
    "phone": "call me",
}


def _correct(value: str) -> dict[str, str]:
    return {"decision": "correct", "value": value}


def _decisions(**changes: object) -> dict[str, Any]:
    accepted = dict.fromkeys(get_args(FieldKey.__value__), ACCEPT)
    return {"fields": {**accepted, **changes}}


@pytest.fixture
def opened(api: Api) -> Reply:
    """A Claim whose document was read."""
    opened = call(api.handler, "POST", "/claims", body=BY_UPLOAD, key=new_key())
    let_extraction_finish(
        api.claims,
        opened.json,
        {key: Reading(raw=raw, confidence=None) for key, raw in READ.items()},
    )
    return opened


def _submit(api: Api, opened: Reply, body: object, *, sub: str = DANA) -> Reply:
    path = f"/claims/{opened.json['claim_id']}/review"
    return call(api.handler, "POST", path, body=body, sub=sub)


def test_a_submitted_review_answers_with_the_reviewed_claim(
    api: Api, opened: Reply
) -> None:
    """The slice in one request."""
    reply = _submit(api, opened, _decisions(phone=_correct("(239) 555-0142")))
    listed = call(api.handler, "GET", "/claims").json["claims"]
    detail = call(api.handler, "GET", f"/claims/{opened.json['claim_id']}").json

    assert (reply.status, reply.json["state"]) == (200, "reviewed")
    assert reply.json == listed[0]
    reviewed = {field["field"]: field for field in detail["reviewed"]}
    assert list(reviewed) == list(get_args(FieldKey.__value__)), "in the form's order"
    assert reviewed["phone"] == {
        "field": "phone",
        "decision": "correct",
        "value": "2395550142",
    }
    assert reviewed["date_of_loss"]["value"] == "2026-04-29"
    assert detail["fields"][6]["raw"] == "call me"
    assert [token for _, token in api.signals.sent] == [TASK_TOKEN]


def test_every_field_that_needs_attention_is_named(api: Api, opened: Reply) -> None:
    """One round trip shows the Adjuster all of them."""
    body = _decisions(
        policy_number=_correct(" "),
        date_of_loss=_correct("soon"),
        building_type=_correct("castle"),
    )
    del body["fields"]["email"]

    reply = _submit(api, opened, body)

    assert (reply.status, reply.json["type"]) == (422, "InvalidInput")
    assert {(e["path"], e["code"]) for e in reply.json["errors"]} == {
        ("/fields/policy_number", "required"),
        ("/fields/email", "undecided"),
        ("/fields/date_of_loss", "unparsable"),
        ("/fields/building_type", "unparsable"),
    }


@pytest.mark.parametrize(
    ("body", "path", "code"),
    [
        (_decisions(phone={}), "/fields/phone", "union_tag_not_found"),
        (_decisions(phone={"decision": "?"}), "/fields/phone", "union_tag_invalid"),
        (_decisions(phone={"decision": "correct"}), "/fields/phone", "missing"),
        (_decisions(phone=_correct("9" * 501)), "/fields/phone", "string_too_long"),
        (_decisions(colour=ACCEPT), "/fields/colour", "literal_error"),
        ({}, "/fields", "missing"),
        ({**_decisions(), "extra": 1}, "/extra", "extra_forbidden"),
    ],
)
def test_a_malformed_review_points_at_the_field_too(
    api: Api, opened: Reply, body: object, path: str, code: str
) -> None:
    """The page marks a field by its path, whichever check found it."""
    reply = _submit(api, opened, body)

    assert reply.status == HTTPStatus.UNPROCESSABLE_ENTITY
    assert reply.json["errors"] == [{"path": path, "code": code}]


def test_a_review_is_submitted_once_and_not_too_early(api: Api, opened: Reply) -> None:
    """The page reloads the Claim on 409, to see whether its own answer got lost."""
    unread = call(api.handler, "POST", "/claims", body=BY_UPLOAD, key=new_key())
    early = _submit(api, unread, _decisions())
    first = _submit(api, opened, _decisions(phone=_correct("")))
    again = _submit(api, opened, _decisions(phone=_correct("")))

    assert [reply.status for reply in (early, first, again)] == [409, 200, 409]


def test_another_adjusters_claim_cannot_be_reviewed(api: Api, opened: Reply) -> None:
    """Nor does the answer say that it exists."""
    assert _submit(api, opened, _decisions(), sub=SAM).status == HTTPStatus.NOT_FOUND


def test_a_run_that_cannot_be_told_is_an_error_in_the_log_only(
    api: Api, opened: Reply, logs: io.StringIO
) -> None:
    """The Review stands. Somebody has to stop the run, so the log names the Claim."""
    api.signals.failure = ReviewSignalFailedError(dependency="stepfunctions")

    reply = _submit(api, opened, _decisions(phone=_correct("")))

    assert (reply.status, reply.json["state"]) == (200, "reviewed")
    assert api.metrics.failed_signals == 1
    (line,) = [
        parsed
        for parsed in map(json.loads, logs.getvalue().splitlines())
        if parsed["message"] == "review signal failed"
    ]
    assert line["level"] == "ERROR"
    assert line["claim_id"] == opened.json["claim_id"]
    assert line["error_leaf"] == "ReviewSignalFailedError"


def test_the_task_token_never_leaves(
    api: Api, opened: Reply, logs: io.StringIO
) -> None:
    """It is a credential for the run."""
    path = f"/claims/{opened.json['claim_id']}"
    answers = [
        call(api.handler, "GET", path).text,
        _submit(api, opened, _decisions(phone=_correct(""))).text,
        call(api.handler, "GET", path).text,
        call(api.handler, "GET", "/claims").text,
    ]

    assert TASK_TOKEN not in "".join(answers) + logs.getvalue()


def test_the_detail_says_what_a_review_needs(api: Api) -> None:
    """Why there are no fields, which ones are needed, and where the document is."""
    opened = call(api.handler, "POST", "/claims", body=BY_UPLOAD, key=new_key())
    path = f"/claims/{opened.json['claim_id']}"
    before = call(api.handler, "GET", path).json
    let_extraction_fail(
        api.claims, opened.json, failure=ExtractionFailure.TOO_MANY_PAGES
    )

    after = call(api.handler, "GET", path).json

    assert (before["document"], before["extraction_failure"]) == (None, None)
    assert after["extraction_failure"] == "too_many_pages"
    assert (after["fields"], after["reviewed"], after["warnings"]) == ([], [], [])
    assert after["required_fields"] == [
        "policy_number",
        "policyholder_name",
        "property_state",
        "date_of_loss",
        "net_amount_claimed",
    ]
    key = opened.json["upload"]["fields"]["key"]
    assert after["document"]["url"].endswith(f"{key}?versionId=v")
    assert after["document"]["expires_at"].endswith("Z")


def test_the_detail_warns_of_fields_that_do_not_add_up(api: Api) -> None:
    """Computed for every answer, so it can't go stale."""
    opened = call(api.handler, "POST", "/claims", body=BY_UPLOAD, key=new_key())
    let_extraction_finish(
        api.claims,
        opened.json,
        {
            "date_of_loss": Reading(raw="04/29/2026", confidence=None),
            "date_signed": Reading(raw="04/28/2026", confidence=None),
            "signature_present": Reading(raw="true", confidence=None),
        },
    )

    detail = call(api.handler, "GET", f"/claims/{opened.json['claim_id']}").json

    assert detail["warnings"] == [
        {"check": "signed_before_loss", "fields": ["date_signed", "date_of_loss"]}
    ]


@pytest.mark.parametrize("is_redacted", [True, False])
def test_the_detail_says_when_there_is_no_redacted_copy(
    api: Api, *, is_redacted: bool
) -> None:
    """A note, no obstacle: the fields are there and the Review goes through."""
    opened = call(api.handler, "POST", "/claims", body=BY_UPLOAD, key=new_key())
    let_extraction_finish(
        api.claims,
        opened.json,
        {key: Reading(raw=raw, confidence=None) for key, raw in READ.items()},
        is_redacted=is_redacted,
    )

    detail = call(api.handler, "GET", f"/claims/{opened.json['claim_id']}").json
    submitted = _submit(api, opened, _decisions(phone=_correct("")))

    assert detail["redaction_failed"] is not is_redacted
    assert len(detail["fields"]) == len(get_args(FieldKey.__value__))
    assert "redacted/" not in json.dumps(detail), "a key is no business of the page"
    assert submitted.status == HTTPStatus.OK
