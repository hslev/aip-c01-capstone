"""Counting pages of what strangers upload."""

from io import BytesIO

import pytest
from pypdf import PdfWriter

from claims_handling_pipeline.pages import PdfPages


def _pdf(*, pages: int, locked: bool = False) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=612, height=792)
    if locked:
        writer.encrypt("some password", algorithm="RC4-128")
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


@pytest.mark.parametrize("pages", [1, 6])
def test_pages_are_counted(pages: int) -> None:
    """BDA bills for each one."""
    assert PdfPages().count(_pdf(pages=pages)) == pages


@pytest.mark.parametrize(
    "content",
    [b"%PDF-1.7 and nothing else", _pdf(pages=1)[:200], _pdf(pages=1, locked=True)],
    ids=["header only", "cut off", "locked"],
)
def test_a_pdf_nobody_can_open_has_no_page_count(content: bytes) -> None:
    """A bad file is an answer about the upload, not a crash of ours."""
    assert PdfPages().count(content) is None


def test_what_broke_the_parser_is_logged_by_name(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A bug of ours would look like a bad file otherwise. Its text may quote one."""
    PdfPages().count(b"%PDF-1.7 planted")

    (record,) = [
        r for r in caplog.records if r.name == "claims_handling_pipeline.pages"
    ]
    assert vars(record)["error_leaf"] == "PdfStreamError"
    assert "planted" not in str(vars(record))
