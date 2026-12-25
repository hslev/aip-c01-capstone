"""Opening a Claim by upload over HTTP, and reading what the document says."""

from decimal import Decimal
from http import HTTPStatus
from typing import TYPE_CHECKING, get_args

from claims_handling.domain import Box, Reading
from contracts.claims_handling.api import FieldKey

from .conftest import TABLE
from .extraction import let_extraction_finish
from .requests import BY_UPLOAD, SAM, call, new_key

if TYPE_CHECKING:
    from .conftest import Api


def test_opening_by_upload_answers_with_the_claim_and_a_grant(api: Api) -> None:
    """One request is enough for the browser to start uploading."""
    opened = call(api.handler, "POST", "/claims", body=BY_UPLOAD, key=new_key())

    assert opened.status == HTTPStatus.CREATED
    assert (opened.json["state"], opened.json["opened_by"]) == ("opened", "upload")
    grant = opened.json["upload"]
    assert grant["fields"]["key"] == (
        f"claims/{opened.json['claim_id']}/proof-of-loss/{grant['upload_id']}.pdf"
    )
    assert grant["expires_at"].endswith("Z")


def test_a_retried_open_gets_the_same_claim_and_a_grant_that_works(api: Api) -> None:
    """The first grant may never have arrived, or have run out by now."""
    key = new_key()

    first = call(api.handler, "POST", "/claims", body=BY_UPLOAD, key=key)
    again = call(api.handler, "POST", "/claims", body=BY_UPLOAD, key=key)

    assert again.status == HTTPStatus.CREATED
    assert again.json["claim_id"] == first.json["claim_id"]
    assert again.json["upload"]["upload_id"] == first.json["upload"]["upload_id"]
    assert "policy" in again.json["upload"]["fields"]
    assert len(call(api.handler, "GET", "/claims").json["claims"]) == 1


def test_a_grant_is_never_kept(api: Api) -> None:
    """Whoever reads the table could upload with it."""
    call(api.handler, "POST", "/claims", body=BY_UPLOAD, key=new_key())

    (item,) = api.dynamodb.scan(TableName=TABLE)["Items"]

    assert "policy" not in str(item).lower()


def test_one_key_opens_by_form_or_by_upload_but_not_both(api: Api) -> None:
    """The second request is another Claim, not a retry of the first."""
    key = new_key()
    call(api.handler, "POST", "/claims", body=BY_UPLOAD, key=key)

    form = {
        "opened_by": "form",
        "policy_number": "FL12345678",
        "date_of_loss": "2026-04-30",
        "region": "FL",
    }
    reply = call(api.handler, "POST", "/claims", body=form, key=key)

    assert reply.status == HTTPStatus.UNPROCESSABLE_ENTITY


def test_the_detail_shows_every_field_as_read(api: Api) -> None:
    """The words, what they mean, how sure the reading is, and where it stands."""
    opened = call(api.handler, "POST", "/claims", body=BY_UPLOAD, key=new_key())
    path = f"/claims/{opened.json['claim_id']}"
    before = call(api.handler, "GET", path).json
    box = Box(page=1, left=0.1, top=0.2, width=0.3, height=0.01)
    let_extraction_finish(
        api.claims,
        opened.json,
        {
            "date_of_loss": Reading(
                raw="09/28/2026", confidence=Decimal("0.97"), boxes=(box,)
            ),
            "phone": Reading(raw="call me", confidence=Decimal("0.31")),
        },
    )
    after = call(api.handler, "GET", path).json

    assert (before["state"], before["fields"]) == ("opened", [])
    assert after["state"] == "awaiting_review"
    fields = {field["field"]: field for field in after["fields"]}
    assert list(fields) == list(get_args(FieldKey.__value__)), "in the form's order"
    assert fields["date_of_loss"] == {
        "field": "date_of_loss",
        "origin": "extraction",
        "raw": "09/28/2026",
        "normalised": "2026-09-28",
        "confidence": 0.97,
        "boxes": [{"page": 1, "left": 0.1, "top": 0.2, "width": 0.3, "height": 0.01}],
    }
    assert (fields["phone"]["raw"], fields["phone"]["normalised"]) == ("call me", None)
    assert (fields["email"]["raw"], fields["email"]["confidence"]) == (None, None)


def test_another_adjusters_fields_do_not_exist(api: Api) -> None:
    """The detail holds a Claimant's name and address."""
    opened = call(api.handler, "POST", "/claims", body=BY_UPLOAD, key=new_key())

    reply = call(api.handler, "GET", f"/claims/{opened.json['claim_id']}", sub=SAM)

    assert (reply.status, reply.json["type"]) == (404, "NotFound")
