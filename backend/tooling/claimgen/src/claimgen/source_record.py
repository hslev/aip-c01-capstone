"""Source Record: the ground truth of one synthetic Proof of Loss.

claimgen's own model on purpose. Built from Claims Handling's code it would repeat
that code's mistakes, and an eval against it would prove nothing. A gate compares
the field paths with the blueprint that is deployed (``blueprint_drift``).
"""

from enum import StrEnum
from typing import TYPE_CHECKING, Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator

if TYPE_CHECKING:
    from pathlib import Path

_COVERAGE_AMOUNTS = ("amount_of_coverage", "deductible", "amount_claimed")
FIELD_PATHS = frozenset(
    {
        "policy_number",
        "policyholder_name",
        "property_street",
        "property_city",
        "property_state",
        "property_zip",
        "phone",
        "email",
        "date_of_loss",
        "cause_of_loss",
        "building_type",
        "occupancy",
        *(f"coverage_a.{amount}" for amount in _COVERAGE_AMOUNTS),
        *(f"coverage_b.{amount}" for amount in _COVERAGE_AMOUNTS),
        "net_amount_claimed",
        "signature_present",
        "date_signed",
    }
)


class PiiType(StrEnum):
    """The kinds of personal data a field can hold, as a redaction names them."""

    NAME = "NAME"
    ADDRESS = "ADDRESS"
    PHONE = "PHONE"
    EMAIL = "EMAIL"
    NFIP_POLICY_NUMBER = "NFIP_POLICY_NUMBER"


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class SourceField(_Model):
    """One field: what a correct reading of the page ends in, and what the page says."""

    # Canonical: an ISO date, dollars with two decimals, a code, true or false. None
    # when the right answer is a blank field.
    value: Annotated[str, StringConstraints(min_length=1)] | None
    # None when there is nothing to read. Text without a value can't be parsed, or
    # stands on a document that is no Proof of Loss.
    printed: Annotated[str, StringConstraints(min_length=1)] | None
    pii: PiiType | None = None


class Defect(_Model):
    """The one thing made wrong on purpose, which is also what an eval expects."""

    kind: Literal[
        "missing",
        "net_mismatch",
        "over_coverage",
        "signed_before_loss",
        "unparsable",
        "unsigned",
        "decoy",
        "likely_duplicate",
    ]
    # The fields it shows in; empty for a decoy, where it is all of them.
    fields: tuple[str, ...] = ()
    # The earlier case that reports the same loss.
    duplicate_of: str | None = None


type Layout = Literal["typed", "handwritten", "shifted"]
type Noise = Literal["none", "light", "heavy"]


class SourceRecord(_Model):
    """Everything known to be true about one document."""

    id: Annotated[str, StringConstraints(pattern=r"^pol-[0-9]{3}$")]
    # A decoy is a contractor's invoice: a document, but no Proof of Loss.
    document_kind: Literal["proof_of_loss", "decoy"]
    layout: Layout
    noise: Noise
    # None means the document has no error.
    defect: Defect | None
    # The NFIP record its date, place and amounts follow.
    nfip_anchor_id: str
    fields: dict[str, SourceField]

    @model_validator(mode="after")
    def _has_every_field(self) -> Self:
        if self.fields.keys() != FIELD_PATHS:
            differing = sorted(self.fields.keys() ^ FIELD_PATHS)
            msg = f"missing or unknown fields: {differing}"
            raise ValueError(msg)
        return self

    def to_json(self) -> bytes:
        """The bytes of ``source-record.json``: always the same for equal records."""
        return (self.model_dump_json(indent=2) + "\n").encode()


def load_record(directory: Path) -> SourceRecord:
    """Read the Source Record that lies beside a golden document."""
    text = (directory / "source-record.json").read_text()
    return SourceRecord.model_validate_json(text)


__all__ = [
    "FIELD_PATHS",
    "Defect",
    "Layout",
    "Noise",
    "PiiType",
    "SourceField",
    "SourceRecord",
    "load_record",
]
