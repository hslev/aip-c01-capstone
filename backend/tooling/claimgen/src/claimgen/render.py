"""Rendering a Source Record as the page a Policyholder would send in."""

from importlib.resources import as_file, files
from typing import TYPE_CHECKING

import typst

if TYPE_CHECKING:
    from claimgen.source_record import SourceRecord

_TEMPLATES = {"proof_of_loss": "proof-of-loss.typ", "decoy": "invoice.typ"}


def render(record: SourceRecord) -> bytes:
    """Return the PDF: one page in the record's layout, before any scan noise.

    Only the committed fonts are used, so every machine draws the same page.
    """
    with as_file(files("claimgen")) as package:
        return typst.compile(
            package / _TEMPLATES[record.document_kind],
            root=package,
            font_paths=[package / "fonts"],
            ignore_system_fonts=True,
            sys_inputs={"record": record.model_dump_json()},
        )


__all__ = ["render"]
