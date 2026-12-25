"""Counting the pages of a PDF, without rendering anything of it."""

import logging
from io import BytesIO

from pypdf import PdfReader

_log = logging.getLogger(__name__)


class PdfPages:
    """Implements ``PageCounter`` with pypdf."""

    def count(self, pdf: bytes) -> int | None:
        """Open it and count; a locked document can't be read by anyone."""
        try:
            reader = PdfReader(BytesIO(pdf))
            return None if reader.is_encrypted else len(reader.pages)
        except Exception as error:  # noqa: BLE001 -- a stranger's bytes break pypdf in ways it doesn't list (expires 2027-12-31)
            _log.warning(
                "the PDF can't be opened", extra={"error_leaf": type(error).__name__}
            )
            return None
