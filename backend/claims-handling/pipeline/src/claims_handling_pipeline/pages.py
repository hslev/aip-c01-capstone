"""Counting the pages of a PDF, without rendering anything of it."""

from io import BytesIO

from pypdf import PdfReader


class PdfPages:
    """Implements ``PageCounter`` with pypdf."""

    def count(self, pdf: bytes) -> int | None:
        """Open it and count; a locked document can't be read by anyone."""
        try:
            reader = PdfReader(BytesIO(pdf))
            return None if reader.is_encrypted else len(reader.pages)
        except Exception:  # noqa: BLE001 -- a stranger's bytes break pypdf in ways it doesn't list (expires 2027-12-31)
            return None
