"""Source Record: the ground truth of one synthetic Proof of Loss.

claimgen's own model on purpose. Built from Claims Handling's code it would repeat
that code's mistakes, and an eval against it would prove nothing. A test compares
the field paths with the blueprint that is deployed.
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
    """One field: its true value, and what the page says."""

    # Canonical: an ISO date, dollars with two decimals, a code, true or false.
    value: Annotated[str, StringConstraints(min_length=1)]
    printed: Annotated[str, StringConstraints(min_length=1)]
    pii: PiiType | None = None


class SourceRecord(_Model):
    """Everything known to be true about one document."""

    id: Annotated[str, StringConstraints(pattern=r"^pol-[0-9]{3}$")]
    layout: Literal["typed"]
    # What was made wrong on purpose; None means the document has no error.
    defect: str | None
    # The NFIP record its amounts follow; None when they are written by hand.
    nfip_anchor_id: str | None
    fields: dict[str, SourceField]

    @model_validator(mode="after")
    def _has_every_field(self) -> Self:
        if self.fields.keys() != FIELD_PATHS:
            differing = sorted(self.fields.keys() ^ FIELD_PATHS)
            msg = f"missing or unknown fields: {differing}"
            raise ValueError(msg)
        return self


def load_record(directory: Path) -> SourceRecord:
    """Read the Source Record that lies beside a golden document."""
    text = (directory / "source-record.json").read_text()
    return SourceRecord.model_validate_json(text)
