"""The Golden Set as an Eval Run needs it: what is on each document, and its bytes.

These are evals' own models of claimgen's files, so that a change there which the
scorer doesn't know of fails here instead of scoring something else.
"""

import hashlib
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal, override

from pydantic import BaseModel, ConfigDict

from contracts.claims_handling.api import FieldKey

type Layout = Literal["typed", "handwritten", "shifted"]
type Noise = Literal["none", "light", "heavy"]
type Subset = Literal["smoke", "full"]
type DefectKind = Literal[
    "missing",
    "net_mismatch",
    "over_coverage",
    "signed_before_loss",
    "unparsable",
    "unsigned",
    "decoy",
    "likely_duplicate",
]

PROOF_OF_LOSS = Path(__file__).parents[2] / "golden/proof-of-loss"


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class SourceField(_Model):
    """The truth about one field: its canonical value, and what the page shows."""

    # None when the right answer is a blank field.
    value: str | None
    # Text without a value can't be parsed, or stands on a decoy.
    printed: str | None
    pii: Literal["NAME", "ADDRESS", "PHONE", "EMAIL", "NFIP_POLICY_NUMBER"] | None


class Defect(_Model):
    """The one thing made wrong on purpose."""

    kind: DefectKind
    fields: tuple[FieldKey, ...]
    # The earlier case that reports the same loss.
    duplicate_of: str | None


class SourceRecord(_Model):
    """Everything known to be true about one document."""

    id: str
    document_kind: Literal["proof_of_loss", "decoy"]
    layout: Layout
    noise: Noise
    defect: Defect | None
    nfip_anchor_id: str
    fields: dict[FieldKey, SourceField]


class _ManifestCase(_Model):
    id: str
    layout: Layout
    noise: Noise
    defect: Defect | None
    document_sha256: str


class _Manifest(_Model):
    claimgen_version: str
    seed: int
    nfip_refreshed_on: date
    cases: tuple[_ManifestCase, ...]
    smoke: tuple[str, ...]


@dataclass(kw_only=True)
class DocumentNotFetchedError(Exception):
    """The file in the checkout isn't the document the manifest names."""

    case_id: str

    @override
    def __str__(self) -> str:
        return (
            f"{self.case_id}/document.pdf isn't the document in the manifest. If it is"
            " a Git LFS pointer, run"
            ' `git lfs pull --include="backend/tooling/evals/golden/**"`'
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class GoldenCase:
    """One document and the truth about it."""

    record: SourceRecord
    document: Path
    document_sha256: str

    @property
    def id(self) -> str:
        """Such as ``pol-001``."""
        return self.record.id

    @property
    def kind(self) -> DefectKind | None:
        """What was made wrong, or None for a clean case."""
        return None if self.record.defect is None else self.record.defect.kind

    @property
    def duplicate_of(self) -> str | None:
        """The case that has to be opened before this one."""
        return None if self.record.defect is None else self.record.defect.duplicate_of

    @property
    def is_gated(self) -> bool:
        """Heavy noise over handwriting is reported only (#104)."""
        return (self.record.layout, self.record.noise) != ("handwritten", "heavy")

    def read_document(self) -> bytes:
        """The PDF.

        Raises:
            DocumentNotFetchedError: something else is there.
        """
        content = self.document.read_bytes()
        if hashlib.sha256(content).hexdigest() != self.document_sha256:
            raise DocumentNotFetchedError(case_id=self.id)
        return content


@dataclass(frozen=True, slots=True, kw_only=True)
class GoldenSet:
    """Every case, in the order of the manifest."""

    # Two scores can be compared only if this is the same.
    manifest_sha256: str
    cases: tuple[GoldenCase, ...]
    smoke: frozenset[str]

    def select(self, subset: Subset) -> tuple[GoldenCase, ...]:
        """The cases of a smoke or a full run."""
        return tuple(
            case for case in self.cases if subset == "full" or case.id in self.smoke
        )


def load_golden_set(folder: Path = PROOF_OF_LOSS) -> GoldenSet:
    """Read the manifest and every Source Record; no document yet."""
    content = (folder / "manifest.json").read_bytes()
    manifest = _Manifest.model_validate_json(content)
    return GoldenSet(
        manifest_sha256=hashlib.sha256(content).hexdigest(),
        cases=tuple(
            GoldenCase(
                record=SourceRecord.model_validate_json(
                    (folder / case.id / "source-record.json").read_bytes()
                ),
                document=folder / case.id / "document.pdf",
                document_sha256=case.document_sha256,
            )
            for case in manifest.cases
        ),
        smoke=frozenset(manifest.smoke),
    )
