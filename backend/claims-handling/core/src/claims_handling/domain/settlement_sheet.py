"""The settlement sheet: what the flood damaged, and the facts the Review left out."""

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, NewType, override
from uuid import UUID

from claims_handling.domain.claim import ClaimState
from claims_handling.domain.errors import Conflict, FieldProblem, InvalidInput
from claims_handling.domain.field_definition import FieldKey

if TYPE_CHECKING:
    from collections.abc import Iterable
    from datetime import datetime

    from claims_handling.domain.claim import ClaimId
    from claims_handling.domain.review import ReviewedField

# The browser makes it, so that an item keeps its id before it is first saved.
DamagedItemId = NewType("DamagedItemId", UUID)

MAX_ITEMS = 30
MAX_TEXT = 300
MAX_AGE_YEARS = 150
# $10 million. All money on the sheet is in whole cents.
MAX_AMOUNT_CENTS = 1_000_000_000


class ItemLocation(StrEnum):
    """Where a Damaged Item was, as far as the Policy tells places apart."""

    BASEMENT = "basement"
    BELOW_ELEVATED_FLOOR = "below_elevated_floor"
    LIVING_AREA = "living_area"
    DETACHED_GARAGE = "detached_garage"
    OUTSIDE = "outside"


class BuildingType(StrEnum):
    """What the building is, by the codes of the reviewed `building_type`."""

    SINGLE_FAMILY = "single_family"
    TWO_TO_FOUR_FAMILY = "two_to_four_family"
    MULTI_FAMILY = "multi_family"
    CONDOMINIUM = "condominium"
    NON_RESIDENTIAL = "non_residential"


class Occupancy(StrEnum):
    """Who uses the building, by the codes of the reviewed `occupancy`."""

    PRINCIPAL_RESIDENCE = "principal_residence"
    SEASONAL_RESIDENCE = "seasonal_residence"
    OWNER_COMMERCIAL = "owner_commercial"
    OWNER_MUNICIPAL = "owner_municipal"
    OWNER_UNOCCUPIED = "owner_unoccupied"
    TENANT_OCCUPIED = "tenant_occupied"


class BelowFloorLimits(StrEnum):
    """Whether it is an elevated building where the below-floor limits apply."""

    APPLY = "yes"
    DONT_APPLY = "no"
    UNKNOWN = "unknown"


def _text_problem(text: str) -> str | None:
    if not text.strip():
        return "required"
    # Postgres can't store it in JSON, and nobody types it.
    if "\0" in text:
        return "unparsable"
    return "too_long" if len(text) > MAX_TEXT else None


def _range_problem(number: int | None, smallest: int, largest: int) -> str | None:
    if number is None or smallest <= number <= largest:
        return None
    return "out_of_range"


@dataclass(kw_only=True)
class InvalidDamagedItemError(InvalidInput):
    """A Damaged Item that breaks a limit: which value, never what it says."""

    problems: tuple[FieldProblem, ...]

    @override
    def __str__(self) -> str:
        return f"{len(self.problems)} values of a Damaged Item can't be accepted"

    @override
    def field_problems(self) -> tuple[FieldProblem, ...]:
        return self.problems


@dataclass(frozen=True, slots=True, kw_only=True)
class DamagedItem:
    """One thing the flood damaged, or one piece of repair work."""

    id: DamagedItemId
    # Also how many there were, and how it was installed.
    description: str
    location: ItemLocation
    # For everything the description names, not per piece.
    replacement_cost_cents: int
    # None where the Adjuster doesn't know, or hasn't said yet.
    age_years: int | None
    condition_note: str | None

    def __post_init__(self) -> None:
        """Reject what the agent and the calculation couldn't work with."""
        found = (
            ("description", _text_problem(self.description)),
            (
                "replacement_cost_cents",
                _range_problem(self.replacement_cost_cents, 1, MAX_AMOUNT_CENTS),
            ),
            ("age_years", _range_problem(self.age_years, 0, MAX_AGE_YEARS)),
            (
                "condition_note",
                None
                if self.condition_note is None
                else _text_problem(self.condition_note),
            ),
        )
        problems = tuple(
            FieldProblem(field=field, code=code)
            for field, code in found
            if code is not None
        )
        if problems:
            raise InvalidDamagedItemError(problems=problems)


@dataclass(kw_only=True)
class InvalidSettlementFactsError(InvalidInput):
    """Settlement Facts that can't be accepted: which ones, and why."""

    problems: tuple[FieldProblem, ...]

    @override
    def __str__(self) -> str:
        return f"{len(self.problems)} Settlement Facts can't be accepted"

    @override
    def field_problems(self) -> tuple[FieldProblem, ...]:
        return self.problems


@dataclass(frozen=True, slots=True, kw_only=True)
class SettlementFacts:
    """What the Adjuster adds about the building and coverage; all of it optional.

    None means that nobody has said, never "no coverage" or "$0". These are only the
    Adjuster's additions: a value the Review has stays there and isn't repeated here.
    """

    full_replacement_cost_cents: int | None
    below_floor_limits: BelowFloorLimits
    coverage_a_limit_cents: int | None
    coverage_a_deductible_cents: int | None
    coverage_b_limit_cents: int | None
    coverage_b_deductible_cents: int | None
    building_type: BuildingType | None
    occupancy: Occupancy | None

    def __post_init__(self) -> None:
        """Reject amounts no house or policy has."""
        # A building costs something to rebuild; a limit or deductible may be $0.
        amounts = (
            ("full_replacement_cost_cents", self.full_replacement_cost_cents, 1),
            ("coverage_a_limit_cents", self.coverage_a_limit_cents, 0),
            ("coverage_a_deductible_cents", self.coverage_a_deductible_cents, 0),
            ("coverage_b_limit_cents", self.coverage_b_limit_cents, 0),
            ("coverage_b_deductible_cents", self.coverage_b_deductible_cents, 0),
        )
        problems = tuple(
            FieldProblem(field=f"facts/{field}", code=code)
            for field, amount, smallest in amounts
            if (code := _range_problem(amount, smallest, MAX_AMOUNT_CENTS)) is not None
        )
        if problems:
            raise InvalidSettlementFactsError(problems=problems)


BLANK_FACTS = SettlementFacts(
    full_replacement_cost_cents=None,
    below_floor_limits=BelowFloorLimits.UNKNOWN,
    coverage_a_limit_cents=None,
    coverage_a_deductible_cents=None,
    coverage_b_limit_cents=None,
    coverage_b_deductible_cents=None,
    building_type=None,
    occupancy=None,
)


def refuse_reviewed_facts(
    facts: SettlementFacts, reviewed: Iterable[ReviewedField]
) -> None:
    """Let the Adjuster fill only the gaps of the Review.

    Raises:
        InvalidSettlementFactsError: names every fact that the Review already has.
    """
    known = {field.key for field in reviewed if field.value is not None}
    fillable = (
        (
            "coverage_a_limit_cents",
            facts.coverage_a_limit_cents,
            FieldKey.COVERAGE_A_AMOUNT_OF_COVERAGE,
        ),
        (
            "coverage_a_deductible_cents",
            facts.coverage_a_deductible_cents,
            FieldKey.COVERAGE_A_DEDUCTIBLE,
        ),
        (
            "coverage_b_limit_cents",
            facts.coverage_b_limit_cents,
            FieldKey.COVERAGE_B_AMOUNT_OF_COVERAGE,
        ),
        (
            "coverage_b_deductible_cents",
            facts.coverage_b_deductible_cents,
            FieldKey.COVERAGE_B_DEDUCTIBLE,
        ),
        ("building_type", facts.building_type, FieldKey.BUILDING_TYPE),
        ("occupancy", facts.occupancy, FieldKey.OCCUPANCY),
    )
    problems = tuple(
        FieldProblem(field=f"facts/{field}", code="already_reviewed")
        for field, value, key in fillable
        if value is not None and key in known
    )
    if problems:
        raise InvalidSettlementFactsError(problems=problems)


@dataclass(kw_only=True)
class InvalidSettlementSheetError(InvalidInput):
    """Damaged Items that can't stand on one sheet together."""

    problems: tuple[FieldProblem, ...]

    @override
    def __str__(self) -> str:
        return f"{len(self.problems)} problems with the list of Damaged Items"

    @override
    def field_problems(self) -> tuple[FieldProblem, ...]:
        return self.problems


@dataclass(frozen=True, slots=True, kw_only=True)
class SheetContents:
    """Everything an Adjuster can change on the sheet, always saved as a whole."""

    items: tuple[DamagedItem, ...]
    facts: SettlementFacts

    def __post_init__(self) -> None:
        """Reject a list too long for one recommendation, or with an id twice."""
        problems: list[FieldProblem] = []
        if len(self.items) > MAX_ITEMS:
            problems.append(FieldProblem(field="items", code="too_long"))
        ids = [item.id for item in self.items]
        problems.extend(
            FieldProblem(field=f"items/{index}/id", code="duplicate")
            for index, item_id in enumerate(ids)
            if item_id in ids[:index]
        )
        if problems:
            raise InvalidSettlementSheetError(problems=tuple(problems))


@dataclass(kw_only=True)
class NotReviewedError(Conflict):
    """The sheet can't change now: the Review isn't over, or its Claim moved on."""

    claim_id: ClaimId

    @override
    def __str__(self) -> str:
        return f"Claim {self.claim_id} isn't {ClaimState.REVIEWED}"


@dataclass(kw_only=True)
class StaleSheetError(Conflict):
    """The sheet has changed since the caller last saw it."""

    claim_id: ClaimId

    @override
    def __str__(self) -> str:
        return f"the settlement sheet of Claim {self.claim_id} has changed since"


@dataclass(frozen=True, slots=True, kw_only=True)
class SettlementSheet:
    """The sheet of one Claim, with how often it has changed."""

    # 0 for a sheet nobody has saved yet.
    revision: int
    contents: SheetContents
    changed_at: datetime | None

    @classmethod
    def unsaved(cls) -> SettlementSheet:
        """What every Claim starts with."""
        return cls(
            revision=0,
            contents=SheetContents(items=(), facts=BLANK_FACTS),
            changed_at=None,
        )

    def replaced(
        self,
        claim_id: ClaimId,
        contents: SheetContents,
        *,
        seen_revision: int,
        at: datetime,
    ) -> SettlementSheet:
        """The sheet with ``contents`` instead, one revision later.

        Contents that are here already change nothing, whatever revision the caller
        saw, so that a request can be repeated after its answer got lost.

        Raises:
            StaleSheetError: the caller saw another revision than this one.
        """
        if contents == self.contents:
            return self
        if seen_revision != self.revision:
            raise StaleSheetError(claim_id=claim_id)
        return SettlementSheet(
            revision=self.revision + 1, contents=contents, changed_at=at
        )
