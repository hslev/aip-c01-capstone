"""A Proof of Loss for a Claim that is open already, and its Likely Duplicate."""

from http import HTTPStatus
from typing import TYPE_CHECKING, Any, get_args

import pytest

from claims_handling.application import ReviewSignalUnavailableError
from claims_handling.domain import Reading
from contracts.claims_handling.api import FieldKey

from .extraction import TASK_TOKEN, let_extraction_finish
from .requests import BY_UPLOAD, DANA, DETAILS, SAM, call, new_key

if TYPE_CHECKING:
    import io

    from .conftest import Api
    from .requests import Reply

# What `DETAILS` says, as a document would.
READ = {
    "policy_number": DETAILS["policy_number"],
    "policyholder_name": "Marisol Vance",
    "property_state": "FL",
    "date_of_loss": DETAILS["date_of_loss"],
    "net_amount_claimed": "$60,790.55",
}
DECISIONS = {
    "fields": {key: {"decision": "accept"} for key in get_args(FieldKey.__value__)}
}


def _open(api: Api, body: object = BY_UPLOAD, *, sub: str = DANA) -> dict[str, Any]:
    return call(api.handler, "POST", "/claims", body=body, key=new_key(), sub=sub).json


def _attach(
    api: Api, claim_id: str, *, key: str | None = None, sub: str = DANA
) -> Reply:
    path = f"/claims/{claim_id}/proof-of-loss"
    return call(api.handler, "POST", path, key=key or new_key(), sub=sub)


def _read(api: Api, claim_id: str, upload: dict[str, Any], **changes: str) -> None:
    let_extraction_finish(
        api.claims,
        {"claim_id": claim_id, "upload": upload},
        {
            key: Reading(raw=raw, confidence=None)
            for key, raw in {**READ, **changes}.items()
        },
    )


def _detail(api: Api, claim_id: str) -> dict[str, Any]:
    return call(api.handler, "GET", f"/claims/{claim_id}").json


def _submit(api: Api, claim_id: str, **body: object) -> Reply:
    path = f"/claims/{claim_id}/review"
    return call(api.handler, "POST", path, body={**DECISIONS, **body})


def test_a_claim_opened_by_form_takes_a_document(api: Api) -> None:
    """The grant is for this Claim, and the Claim says which upload it waits for."""
    claim_id = _open(api, DETAILS)["claim_id"]
    assert _detail(api, claim_id)["upload_id"] is None

    reply = _attach(api, claim_id)

    assert reply.status == HTTPStatus.CREATED
    assert reply.json["fields"]["key"] == (
        f"claims/{claim_id}/proof-of-loss/{reply.json['upload_id']}.pdf"
    )
    assert _detail(api, claim_id)["upload_id"] == reply.json["upload_id"]


def test_another_document_takes_the_claim_back_to_opened(api: Api) -> None:
    """What the first one said is gone from the screen, and its run has ended."""
    opened = _open(api)
    claim_id = opened["claim_id"]
    _read(api, claim_id, opened["upload"])

    reply = _attach(api, claim_id)

    detail = _detail(api, claim_id)
    assert (detail["state"], detail["fields"], detail["document"]) == (
        "opened",
        [],
        None,
    )
    assert reply.json["upload_id"] != opened["upload"]["upload_id"]
    assert [token for _, token in api.signals.superseded_runs] == [TASK_TOKEN]


def test_a_repeated_request_is_answered_with_the_same_upload(api: Api) -> None:
    """Else the browser could send the file to an upload that no longer counts."""
    claim_id, key = _open(api, DETAILS)["claim_id"], new_key()

    first = _attach(api, claim_id, key=key)
    again = _attach(api, claim_id, key=key)

    assert again.status == HTTPStatus.CREATED
    assert again.json["upload_id"] == first.json["upload_id"]


def test_one_key_is_good_for_one_claim(api: Api) -> None:
    """The answer would be an upload of the other Claim."""
    key = new_key()
    _attach(api, _open(api, DETAILS)["claim_id"], key=key)

    reply = _attach(api, _open(api, DETAILS)["claim_id"], key=key)

    assert reply.status == HTTPStatus.UNPROCESSABLE_ENTITY
    assert reply.json["errors"] == [
        {"path": "/header/Idempotency-Key", "code": "reused"}
    ]


def test_a_request_without_a_key_replaces_nothing(api: Api) -> None:
    """A retry of it would replace the upload it just got."""
    claim_id = _open(api, DETAILS)["claim_id"]

    reply = call(api.handler, "POST", f"/claims/{claim_id}/proof-of-loss")

    assert reply.status == HTTPStatus.UNPROCESSABLE_ENTITY
    assert _detail(api, claim_id)["upload_id"] is None


def test_a_reviewed_claim_keeps_its_document(api: Api) -> None:
    """The Adjuster's word stands on it."""
    opened = _open(api)
    _read(api, opened["claim_id"], opened["upload"])
    assert _submit(api, opened["claim_id"]).status == HTTPStatus.OK

    reply = _attach(api, opened["claim_id"])

    assert (reply.status, reply.json["type"]) == (409, "Conflict")


def test_another_adjusters_claim_takes_no_document(api: Api) -> None:
    """Nor does the answer say that it exists."""
    claim_id = _open(api, DETAILS)["claim_id"]

    assert _attach(api, claim_id, sub=SAM).status == HTTPStatus.NOT_FOUND


def test_a_superseded_run_that_cannot_be_told_is_an_error_in_the_log_only(
    api: Api, logs: io.StringIO
) -> None:
    """The Adjuster can upload all the same."""
    opened = _open(api)
    _read(api, opened["claim_id"], opened["upload"])
    api.signals.failure = ReviewSignalUnavailableError(dependency="stepfunctions")

    reply = _attach(api, opened["claim_id"])

    assert reply.status == HTTPStatus.CREATED
    assert "ReviewSignalUnavailableError" in logs.getvalue()
    assert TASK_TOKEN not in logs.getvalue()


def test_a_review_of_a_replaced_document_is_a_conflict(api: Api) -> None:
    """In another tab the Adjuster still looks at the old one."""
    opened = _open(api)
    claim_id = opened["claim_id"]
    _read(api, claim_id, opened["upload"])
    later = _attach(api, claim_id).json
    _read(api, claim_id, later)

    old = _submit(api, claim_id, upload_id=opened["upload"]["upload_id"])
    new = _submit(api, claim_id, upload_id=later["upload_id"])

    assert (old.status, new.status) == (409, 200)


def test_a_likely_duplicate_is_named_but_stays_out_of_reach(api: Api) -> None:
    """Enough to ask the colleague who has it."""
    theirs = _open(api, DETAILS, sub=SAM)
    opened = _open(api)
    claim_id = opened["claim_id"]
    assert _detail(api, claim_id)["likely_duplicate"] is None
    _read(api, claim_id, opened["upload"])

    duplicate = _detail(api, claim_id)["likely_duplicate"]

    assert set(duplicate) == {"claim_number", "opener"}
    assert duplicate["claim_number"] == theirs["claim_number"]
    path = f"/claims/{theirs['claim_id']}"
    assert call(api.handler, "GET", path).status == HTTPStatus.NOT_FOUND


def test_opening_a_claim_and_the_list_say_that_it_may_be_a_duplicate(api: Api) -> None:
    """The Adjuster learns of it before anybody sends a document."""
    theirs = _open(api, DETAILS, sub=SAM)

    opened = _open(api, DETAILS)
    (listed,) = call(api.handler, "GET", "/claims").json["claims"]

    named = {"claim_number": theirs["claim_number"], "opener": "Dana Reyes"}
    assert opened["likely_duplicate"] == named
    assert listed["likely_duplicate"] == named


@pytest.mark.parametrize("body", [{}, {"duplicate_acknowledged": False}])
def test_a_likely_duplicate_nobody_checked_blocks_the_review(
    api: Api, body: dict[str, object]
) -> None:
    """The screen disables its button; this is for whoever gets past it."""
    _open(api, DETAILS)
    opened = _open(api)
    claim_id = opened["claim_id"]
    _read(api, claim_id, opened["upload"])

    refused = _submit(api, claim_id, **body)

    assert refused.status == HTTPStatus.UNPROCESSABLE_ENTITY
    assert refused.json["errors"] == [
        {"path": "/duplicate_acknowledged", "code": "required"}
    ]
    assert _submit(api, claim_id, duplicate_acknowledged=True).status == HTTPStatus.OK
