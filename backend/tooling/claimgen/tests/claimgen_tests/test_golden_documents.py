"""The committed documents belong to their Source Records, and show what they say.

A checkout without Git LFS content holds pointers instead of PDFs, and CI is one.
What a page shows is therefore tested on a page rendered here; the committed files
are tested by their hash, which a pointer states too.
"""

import re
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import pytest
from pydantic import ValidationError
from pypdf import PdfReader

from claimgen import SMOKE_IDS, SourceRecord, load_manifest, load_record, render

_GOLDEN = Path(__file__).resolve().parents[3] / "evals/golden/proof-of-loss"
_CASES = sorted(_GOLDEN.glob("pol-*"))
_cases = pytest.mark.parametrize("case", _CASES, ids=lambda path: path.name)
_MISSING_FIELD = [
    case
    for case in _CASES
    if getattr(load_record(case).defect, "kind", None) == "missing"
]
_POINTER = re.compile(rb"version https://git-lfs[^\n]*\noid sha256:([0-9a-f]{64})\n")


def _committed_sha256(document: bytes) -> str:
    pointer = _POINTER.match(document)
    return str(pointer[1], "ascii") if pointer else sha256(document).hexdigest()


def _page_text(pdf: bytes) -> str:
    (page,) = PdfReader(BytesIO(pdf)).pages
    return " ".join(page.extract_text().split())


@_cases
@pytest.mark.timeout(30)  # The first compile in a process loads the fonts.
def test_a_document_shows_its_record_on_one_stamped_page(case: Path) -> None:
    """The true value is only true of a page that prints it."""
    record = load_record(case)

    text = _page_text(render(record))

    assert "SYNTHETIC SPECIMEN – NOT A" in text  # noqa: RUF001 -- as the stamp has it (expires 2027-12-31)
    missing = [
        path
        for path, field in record.fields.items()
        if path != "signature_present"
        and field.printed is not None
        and field.printed not in text
    ]
    assert missing == []


@pytest.mark.parametrize("case", _MISSING_FIELD, ids=lambda path: path.name)
def test_a_field_left_out_is_nowhere_on_the_page(case: Path) -> None:
    """A value printed twice would let a reader find what should be missing."""
    record = load_record(case)
    assert record.defect
    (path,) = record.defect.fields
    sound = next(r for r in map(load_record, _CASES) if not r.defect)
    original = sound.fields[path].printed
    assert original is not None
    with_value = record.model_copy(
        update={
            "fields": record.fields
            | {path: record.fields[path].model_copy(update={"printed": original})}
        }
    )
    assert original in _page_text(render(with_value))
    assert original not in _page_text(render(record))


def test_the_manifest_lists_the_committed_documents_and_records() -> None:
    """A document drawn from another record, or left behind, must not be scored."""
    manifest = load_manifest(_GOLDEN)

    committed = {
        case.name: _committed_sha256((case / "document.pdf").read_bytes())
        for case in _CASES
    }

    assert {case.id: case.document_sha256 for case in manifest.cases} == committed
    assert manifest.smoke == SMOKE_IDS
    for case in manifest.cases:
        record = load_record(_GOLDEN / case.id)
        assert (record.id, record.layout, record.noise, record.defect) == (
            case.id,
            case.layout,
            case.noise,
            case.defect,
        )


def test_every_committed_document_is_a_single_page() -> None:
    """Data Automation bills by the page. A pointer has no pages, so it isn't asked."""
    files = {case.name: (case / "document.pdf").read_bytes() for case in _CASES}
    documents = {name: file for name, file in files.items() if not _POINTER.match(file)}

    pages = {
        name: len(PdfReader(BytesIO(file)).pages) for name, file in documents.items()
    }

    assert pages == dict.fromkeys(documents, 1)


def test_a_record_that_lacks_a_field_is_refused() -> None:
    """An eval would otherwise skip the field without a word."""
    record = load_record(_CASES[0]).model_dump(mode="json")
    del record["fields"]["phone"]

    with pytest.raises(ValidationError, match="phone"):
        SourceRecord.model_validate(record)
