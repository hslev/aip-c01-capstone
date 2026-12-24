"""Synthetic Proofs of Loss, each with the Source Record it was made from."""

from claimgen.render import render
from claimgen.source_record import (
    FIELD_PATHS,
    PiiType,
    SourceField,
    SourceRecord,
    load_record,
)

__all__ = [
    "FIELD_PATHS",
    "PiiType",
    "SourceField",
    "SourceRecord",
    "load_record",
    "render",
]
