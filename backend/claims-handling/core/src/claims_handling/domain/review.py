"""Review: the Adjuster's word on every field, and the checks that guide it."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING, override

from claims_handling.domain.claim import ClaimState, FieldOrigin
from claims_handling.domain.errors import Conflict, FieldProblem, InvalidInput
from claims_handling.domain.extracted_field import normalise
from claims_handling.domain.field_definition import FIELD_DEFINITIONS, FieldKey

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping
    from datetime import datetime

    from claims_handling.domain.claim import ClaimId, FieldValue, UploadId
    from claims_handling.domain.field_definition import FieldDefinition

# Without these a Claim can't be worked on: whose, where, when, and how much.
REQUIRED_FIELDS = frozenset(
    {
        FieldKey.POLICY_NUMBER,
        FieldKey.POLICYHOLDER_NAME,
        FieldKey.PROPERTY_STATE,
        FieldKey.DATE_OF_LOSS,
        FieldKey.NET_AMOUNT_CLAIMED,
    }
)


class Decision(StrEnum):
    """What an Adjuster can say about a field."""

    ACCEPT = "accept"
    CORRECT = "correct"


class ValueOrigin(StrEnum):
    """Where a reviewed value comes from."""

    EXTRACTION = "extraction"
    FORM = "form"
    ADJUSTER = "adjuster"


@dataclass(frozen=True, slots=True, kw_only=True)
class FieldDecision:
    """One field as the Adjuster decided it."""

    key: FieldKey
    # What it should say, in their words; blank empties the field. None accepts it.
    correction: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewedField:
    """One field after Review: the decision, and the value that counts from now on."""

    key: FieldKey
    decision: Decision
    # Canonical text; None for a field that is meant to be blank.
    value: str | None
    origin: ValueOrigin


@dataclass(frozen=True, slots=True, kw_only=True)
class Review:
    """A complete Review of one Claim, ready to be stored."""

    claim_id: ClaimId
    # The upload whose fields were reviewed, so that a later one can't be meant.
    upload_id: UploadId | None
    fields: tuple[ReviewedField, ...]
    reviewed_at: datetime
    # True when there is a Likely Duplicate and the Adjuster says they checked it.
    is_duplicate_acknowledged: bool

    def value_of(self, key: FieldKey) -> str | None:
        """The reviewed value of ``key``."""
        return next(field.value for field in self.fields if field.key is key)


@dataclass(kw_only=True)
class IncompleteReviewError(InvalidInput):
    """A Review that leaves something open: which fields, and why."""

    problems: tuple[FieldProblem, ...]

    @override
    def __str__(self) -> str:
        return f"{len(self.problems)} fields aren't reviewed yet"

    @override
    def field_problems(self) -> tuple[FieldProblem, ...]:
        return self.problems


@dataclass(kw_only=True)
class NotAwaitingReviewError(Conflict):
    """The Claim isn't waiting for this Review, or not any more."""

    claim_id: ClaimId

    @override
    def __str__(self) -> str:
        return f"Claim {self.claim_id} isn't {ClaimState.AWAITING_REVIEW}"


@dataclass(kw_only=True)
class UnacknowledgedDuplicateError(InvalidInput):
    """A Review that doesn't say its Likely Duplicate was checked."""

    claim_id: ClaimId

    @override
    def __str__(self) -> str:
        return f"the Likely Duplicate of Claim {self.claim_id} isn't checked yet"

    @override
    def field_problems(self) -> tuple[FieldProblem, ...]:
        return (FieldProblem(field="duplicate_acknowledged", code="required"),)


def review_fields(
    values: Iterable[FieldValue], decisions: Iterable[FieldDecision]
) -> tuple[ReviewedField, ...]:
    """Every field with its final value, in the order of the form.

    Raises:
        IncompleteReviewError: names every field without a decision, required but
            blank, or corrected to something that can't be read.
    """
    known = tuple(values)
    decided = {decision.key: decision for decision in decisions}
    reviewed: list[ReviewedField] = []
    problems: list[FieldProblem] = []
    for definition in FIELD_DEFINITIONS:
        outcome = _review(definition, known, decided.get(definition.key))
        if isinstance(outcome, ReviewedField):
            reviewed.append(outcome)
        else:
            problems.append(FieldProblem(field=definition.key.value, code=outcome))
    if problems:
        raise IncompleteReviewError(problems=tuple(problems))
    return tuple(reviewed)


def _review(
    definition: FieldDefinition,
    values: tuple[FieldValue, ...],
    decision: FieldDecision | None,
) -> ReviewedField | str:
    """The field after ``decision``, or the code of what is wrong with it."""
    if decision is None:
        return "undecided"
    if decision.correction is None:
        reviewed = _accept(definition.key, values)
    else:
        reviewed = _correct(definition, values, decision.correction)
        if reviewed is None:
            return "unparsable"
    if reviewed.value is None and definition.key in REQUIRED_FIELDS:
        return "required"
    return reviewed


def _accept(key: FieldKey, values: tuple[FieldValue, ...]) -> ReviewedField:
    standing = standing_value(key, values)
    return ReviewedField(
        key=key,
        decision=Decision.ACCEPT,
        value=None if standing is None else standing.normalised,
        origin=ValueOrigin.EXTRACTION
        if standing is None
        else ValueOrigin(standing.origin.value),
    )


def _correct(
    definition: FieldDefinition, values: tuple[FieldValue, ...], correction: str
) -> ReviewedField | None:
    value = None
    if correction.strip():
        value = normalise(definition, correction)
        if value is None:
            return None
    is_typed_before = value is not None and any(
        v.key is definition.key
        and v.origin is FieldOrigin.FORM
        and v.normalised == value
        for v in values
    )
    return ReviewedField(
        key=definition.key,
        decision=Decision.CORRECT,
        value=value,
        origin=ValueOrigin.FORM if is_typed_before else ValueOrigin.ADJUSTER,
    )


def standing_value(key: FieldKey, values: Iterable[FieldValue]) -> FieldValue | None:
    """The value that counts unless somebody corrects it.

    What the document says; what was typed only where the document says nothing that
    can be read. None when neither does.
    """
    readable = [v for v in values if v.key is key and v.normalised is not None]
    return min(
        readable, key=lambda v: v.origin is not FieldOrigin.EXTRACTION, default=None
    )


class CrossCheck(StrEnum):
    """What the values of a Claim can be warned about."""

    NET_AMOUNT_MISMATCH = "net_amount_mismatch"
    CLAIMED_ABOVE_COVERAGE = "claimed_above_coverage"
    SIGNED_BEFORE_LOSS = "signed_before_loss"
    SIGNED_LATE = "signed_late"
    UNSIGNED = "unsigned"
    UNDATED = "undated"


@dataclass(frozen=True, slots=True, kw_only=True)
class CrossCheckWarning:
    """What is wrong, and the fields to look at. It guides; it never blocks."""

    check: CrossCheck
    fields: tuple[FieldKey, ...]


_COVERAGES = (
    (FieldKey.COVERAGE_A_AMOUNT_CLAIMED, FieldKey.COVERAGE_A_AMOUNT_OF_COVERAGE),
    (FieldKey.COVERAGE_B_AMOUNT_CLAIMED, FieldKey.COVERAGE_B_AMOUNT_OF_COVERAGE),
)


# How long after the loss the Policy lets a Claimant send the sworn statement. FEMA
# extends it for some events, and signing isn't sending: the date can show that it is
# late, never that it is on time.
_SWORN_WITHIN = timedelta(days=60)

_SWORN_FIELDS = (
    FieldKey.SIGNATURE_PRESENT,
    FieldKey.DATE_SIGNED,
    FieldKey.DATE_OF_LOSS,
)


def cross_check(values: Iterable[FieldValue]) -> tuple[CrossCheckWarning, ...]:
    """Every contradiction between the standing values, and a flawed sworn statement.

    A value that is missing contradicts nothing. Computed whenever somebody looks and
    never stored, so it can't go stale.
    """
    known = tuple(values)
    found: list[CrossCheckWarning] = []
    if _is_net_amount_off(known):
        found.append(
            CrossCheckWarning(
                check=CrossCheck.NET_AMOUNT_MISMATCH,
                fields=(
                    FieldKey.NET_AMOUNT_CLAIMED,
                    *(claimed for claimed, _ in _COVERAGES),
                ),
            )
        )
    for claimed, coverage in _COVERAGES:
        amount, limit = _amount(claimed, known), _amount(coverage, known)
        if amount is not None and limit is not None and amount > limit:
            found.append(
                CrossCheckWarning(
                    check=CrossCheck.CLAIMED_ABOVE_COVERAGE, fields=(claimed, coverage)
                )
            )
    signed = standing_value(FieldKey.DATE_SIGNED, known)
    lost = standing_value(FieldKey.DATE_OF_LOSS, known)
    # ISO dates sort as text.
    if signed and lost and (signed.normalised or "") < (lost.normalised or ""):
        found.append(
            CrossCheckWarning(
                check=CrossCheck.SIGNED_BEFORE_LOSS,
                fields=(FieldKey.DATE_SIGNED, FieldKey.DATE_OF_LOSS),
            )
        )
    # Until a document was read, nobody has looked for a signature or its date.
    if any(v.key is FieldKey.SIGNATURE_PRESENT for v in known):
        standing = [standing_value(key, known) for key in _SWORN_FIELDS]
        found += _check_sworn_statement(
            {value.key: value.normalised for value in standing if value is not None}
        )
    return tuple(found)


def check_reviewed(fields: Iterable[ReviewedField]) -> tuple[CrossCheckWarning, ...]:
    """What still matters after the Review: a flawed sworn statement.

    The contradictions guided the Review, which took them into account.
    """
    return _check_sworn_statement({field.key: field.value for field in fields})


def _check_sworn_statement(
    values: Mapping[FieldKey, str | None],
) -> tuple[CrossCheckWarning, ...]:
    found: list[CrossCheckWarning] = []
    signed, lost = values.get(FieldKey.DATE_SIGNED), values.get(FieldKey.DATE_OF_LOSS)
    if (
        signed is not None
        and lost is not None
        and date.fromisoformat(signed) - date.fromisoformat(lost) > _SWORN_WITHIN
    ):
        found.append(
            CrossCheckWarning(
                check=CrossCheck.SIGNED_LATE,
                fields=(FieldKey.DATE_SIGNED, FieldKey.DATE_OF_LOSS),
            )
        )
    if values.get(FieldKey.SIGNATURE_PRESENT) != "true":
        found.append(
            CrossCheckWarning(
                check=CrossCheck.UNSIGNED, fields=(FieldKey.SIGNATURE_PRESENT,)
            )
        )
    if signed is None:
        found.append(
            CrossCheckWarning(check=CrossCheck.UNDATED, fields=(FieldKey.DATE_SIGNED,))
        )
    return tuple(found)


def _is_net_amount_off(values: tuple[FieldValue, ...]) -> bool:
    net = _amount(FieldKey.NET_AMOUNT_CLAIMED, values)
    claimed = [_amount(key, values) for key, _ in _COVERAGES]
    if net is None or all(amount is None for amount in claimed):
        return False
    # A blank amount is a coverage nobody claims under; an unreadable one is unknown.
    unknown = any(
        amount is None and any(v.key is key and v.raw is not None for v in values)
        for amount, (key, _) in zip(claimed, _COVERAGES, strict=True)
    )
    return not unknown and net != sum(amount or Decimal(0) for amount in claimed)


def _amount(key: FieldKey, values: tuple[FieldValue, ...]) -> Decimal | None:
    standing = standing_value(key, values)
    if standing is None or standing.normalised is None:
        return None
    return Decimal(standing.normalised)
