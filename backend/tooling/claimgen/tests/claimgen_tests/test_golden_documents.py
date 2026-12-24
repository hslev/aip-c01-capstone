"""The committed documents say what their Source Records say."""

import json
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import pytest
from pydantic import ValidationError
from pypdf import PdfReader

from claimgen import FIELD_PATHS, SourceRecord, load_record, render

_REPO = Path(__file__).resolve().parents[5]
_BLUEPRINT = _REPO / "infra/stacks/claims-handling/blueprints/proof-of-loss.json"
_GOLDEN = sorted((_REPO / "backend/tooling/evals/golden/proof-of-loss").glob("pol-*"))
_goldens = pytest.mark.parametrize("golden", _GOLDEN, ids=lambda path: path.name)


def _page_text(pdf: bytes) -> str:
    (page,) = PdfReader(BytesIO(pdf)).pages
    return " ".join(page.extract_text().split())


def test_the_source_record_has_the_fields_of_the_deployed_blueprint() -> None:
    """Both are written by hand, so a field renamed in one must fail here."""
    blueprint = json.loads(_BLUEPRINT.read_text())
    paths = set()
    for name, leaf in blueprint["properties"].items():
        if "$ref" in leaf:
            group = blueprint["definitions"][leaf["$ref"].rpartition("/")[2]]
            paths |= {f"{name}.{sub}" for sub in group["properties"]}
        else:
            paths.add(name)

    assert paths == FIELD_PATHS


@_goldens
def test_a_golden_document_shows_its_record_on_one_page(golden: Path) -> None:
    """The true value is only true of a page that prints it."""
    record = load_record(golden)
    text = _page_text((golden / "document.pdf").read_bytes())

    assert golden.name == record.id
    assert "NOT A FEMA FORM" in text
    missing = [
        path
        for path, field in record.fields.items()
        if path != "signature_present" and field.printed not in text
    ]
    assert missing == []


@_goldens
@pytest.mark.timeout(30)  # The first compile in a process loads the fonts.
def test_a_golden_document_is_what_its_record_renders_to(golden: Path) -> None:
    """A record edited without `golden` leaves a document that says otherwise."""
    committed = (golden / "document.pdf").read_bytes()

    assert _page_text(render(load_record(golden))) == _page_text(committed)


@_goldens
def test_a_golden_record_without_a_defect_adds_up(golden: Path) -> None:
    """The net amount is the sum of both amounts claimed, as the form asks."""
    fields = load_record(golden).fields
    claimed = [
        Decimal(fields[f"coverage_{part}.amount_claimed"].value) for part in "ab"
    ]

    assert Decimal(fields["net_amount_claimed"].value) == sum(claimed)


def test_a_record_that_lacks_a_field_is_refused() -> None:
    """An eval would otherwise skip the field without a word."""
    record = load_record(_GOLDEN[0]).model_dump(mode="json")
    del record["fields"]["phone"]

    with pytest.raises(ValidationError, match="phone"):
        SourceRecord.model_validate(record)
