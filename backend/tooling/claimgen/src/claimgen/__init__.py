"""Synthetic Proofs of Loss, each with the Source Record it was made from."""

from claimgen.anchors import Anchor, Anchors, NotEnoughAnchorsError, sample_anchors
from claimgen.golden_set import SMOKE_IDS, golden_set
from claimgen.manifest import Manifest, ManifestCase, load_manifest
from claimgen.render import render
from claimgen.source_record import (
    FIELD_PATHS,
    Defect,
    PiiType,
    SourceField,
    SourceRecord,
    load_record,
)

__all__ = [
    "FIELD_PATHS",
    "SMOKE_IDS",
    "Anchor",
    "Anchors",
    "Defect",
    "Manifest",
    "ManifestCase",
    "NotEnoughAnchorsError",
    "PiiType",
    "SourceField",
    "SourceRecord",
    "golden_set",
    "load_manifest",
    "load_record",
    "render",
    "sample_anchors",
]
