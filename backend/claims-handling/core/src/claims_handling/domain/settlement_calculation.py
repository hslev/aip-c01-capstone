"""What the Policy pays for judged Damaged Items: all the money, and no judgment.

For each coverage: Covered items at replacement cost, less depreciation where actual
cash value applies, less what is over the special limit and the 10% caps, less the
deductible once, and at most the coverage limit.
"""

from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction
from typing import TYPE_CHECKING, override

from claims_handling.domain.errors import FieldProblem, InvalidInput
from claims_handling.domain.item_amount import (
    Depreciation,
    depreciate,
    is_insured_to_value,
    round_half_up,
)
from claims_handling.domain.item_judgment import (
    Coverage,
    ItemOutcome,
    LimitGroup,
    NeededFact,
)
from claims_handling.domain.payout_rule import (
    CAP_PERCENT,
    SPECIAL_LIMIT_CENTS,
    PayoutRule,
)
from claims_handling.domain.settlement_sheet import BuildingType, ItemLocation

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from claims_handling.domain.claim_facts import ClaimFacts, CoverageTerms
    from claims_handling.domain.item_judgment import ItemJudgment
    from claims_handling.domain.policy_clause import ClauseId
    from claims_handling.domain.settlement_sheet import DamagedItem, DamagedItemId

_UNINSURED = frozenset({BuildingType.MULTI_FAMILY, BuildingType.NON_RESIDENTIAL})
_FACTS_IN_ORDER = tuple(NeededFact)


class DecidedBy(StrEnum):
    """Where the outcome of an item comes from."""

    AGENT = "agent"
    ADJUSTER = "adjuster"
    RULE = "rule"


class SettlementWarning(StrEnum):
    """What the calculation simplifies about a Claim, for the Adjuster to check."""

    CONDOMINIUM_AS_ONE_UNIT = "condominium_as_one_unit"
    # The proportional rule of VII.R.4.a.2 isn't calculated, and may pay more.
    UNDERINSURED = "underinsured"


@dataclass(kw_only=True)
class InvalidSettlementCalculationError(InvalidInput):
    """Judgments that don't fit the Damaged Items they are about."""

    problems: tuple[FieldProblem, ...]

    @override
    def __str__(self) -> str:
        return f"{len(self.problems)} problems with the judgments of the Damaged Items"

    @override
    def field_problems(self) -> tuple[FieldProblem, ...]:
        return self.problems


@dataclass(frozen=True, slots=True, kw_only=True)
class SettledItem:
    """One Damaged Item with its final outcome and amount."""

    item_id: DamagedItemId
    # As it was submitted, also where the outcome is now another.
    judgment: ItemJudgment
    outcome: ItemOutcome
    decided_by: DecidedBy
    # Those of the judgment, or of the rule that decided instead.
    clauses: tuple[ClauseId, ...]
    # For an Undetermined item: to judge its coverage, or to work out its amount.
    missing_facts: tuple[NeededFact, ...]
    replacement_cost_cents: int
    # None at replacement cost, and for an item that isn't Covered.
    depreciation: Depreciation | None
    # A Covered item after depreciation, before caps and deductible; else None.
    amount_cents: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Reduction:
    """Something the Policy takes off the total of one coverage, never $0."""

    rule: PayoutRule
    amount_cents: int
    # The limit, cap or whole deductible that it comes from.
    bound_cents: int

    @property
    def clause(self) -> ClauseId:
        """The clause behind it."""
        return self.rule.clause


@dataclass(frozen=True, slots=True, kw_only=True)
class CoverageTotals:
    """From the Covered items of one coverage to what is paid for them."""

    replacement_cost_cents: int
    # Of all its items together; each has its own clause.
    depreciation_cents: int
    # In the order they are taken off, up to the first that hangs on a blank fact.
    reductions: tuple[Reduction, ...]
    # A blank limit or deductible, where there is a Covered item to pay.
    missing_facts: tuple[NeededFact, ...]
    # None while a fact is missing.
    payable_cents: int | None
    # Undetermined items known to be on this side.
    left_out_items: int


@dataclass(frozen=True, slots=True, kw_only=True)
class SettlementCalculation:
    """The whole breakdown."""

    # In the order of the Damaged Items.
    items: tuple[SettledItem, ...]
    building: CoverageTotals
    contents: CoverageTotals
    warnings: tuple[SettlementWarning, ...]

    @property
    def payable_cents(self) -> int | None:
        """What both coverages pay together; None while either is open."""
        if self.building.payable_cents is None or self.contents.payable_cents is None:
            return None
        return self.building.payable_cents + self.contents.payable_cents

    @property
    def left_out_items(self) -> int:
        """Every Undetermined item, also one whose coverage isn't known."""
        return sum(item.outcome is ItemOutcome.UNDETERMINED for item in self.items)


def calculate_settlement(
    items: Sequence[DamagedItem], judgments: Iterable[ItemJudgment], facts: ClaimFacts
) -> SettlementCalculation:
    """Work out what the Policy pays, with the clause behind every reduction.

    Raises:
        InvalidSettlementCalculationError: an item without a judgment or with two, a
            judgment of no item, or a depreciation larger than its item's cost.
    """
    judged = _match(items, tuple(judgments))
    settled = tuple(_settle(item, judged[item.id], facts) for item in items)
    garage = frozenset(
        item.id for item in items if item.location is ItemLocation.DETACHED_GARAGE
    )
    return SettlementCalculation(
        items=settled,
        building=_building_totals(settled, garage, facts.building),
        contents=_contents_totals(settled, facts.contents),
        warnings=_warnings(facts),
    )


def _match(
    items: Sequence[DamagedItem], judgments: Sequence[ItemJudgment]
) -> Mapping[DamagedItemId, ItemJudgment]:
    costs = {item.id: item.replacement_cost_cents for item in items}
    judged: dict[DamagedItemId, ItemJudgment] = {}
    problems: list[FieldProblem] = []
    for index, judgment in enumerate(judgments):
        cost = costs.get(judgment.item_id)
        field, code = "item_id", None
        if cost is None:
            code = "unknown"
        elif judgment.item_id in judged:
            code = "duplicate"
        elif not 0 <= (judgment.depreciation_cents or 0) <= cost:
            field, code = "depreciation_cents", "out_of_range"
        if code is not None:
            problems.append(FieldProblem(field=f"judgments/{index}/{field}", code=code))
        judged[judgment.item_id] = judgment
    unjudged = [
        FieldProblem(field=f"items/{index}", code="unjudged")
        for index, item in enumerate(items)
        if item.id not in judged
    ]
    if unjudged or problems:
        raise InvalidSettlementCalculationError(problems=(*unjudged, *problems))
    return judged


def _settle(
    item: DamagedItem, judgment: ItemJudgment, facts: ClaimFacts
) -> SettledItem:
    outcome, clauses = judgment.outcome, judgment.clauses
    decided_by = DecidedBy.ADJUSTER if judgment.is_by_adjuster else DecidedBy.AGENT
    missing = set(judgment.missing_facts)
    depreciation = None
    if outcome is ItemOutcome.COVERED:
        found = depreciate(item, judgment, facts)
        if isinstance(found, set):
            outcome = ItemOutcome.UNDETERMINED
            missing |= found
        else:
            depreciation = found
    # Whether the Policy insures the building comes first, unless an Adjuster decided.
    if judgment.coverage is Coverage.BUILDING and not judgment.is_by_adjuster:
        if facts.building_type in _UNINSURED:
            outcome, decided_by = ItemOutcome.NOT_COVERED, DecidedBy.RULE
            clauses = (PayoutRule.UNINSURED_BUILDING.clause,)
        elif facts.building_type is None:
            outcome = ItemOutcome.UNDETERMINED
            missing.add(NeededFact.BUILDING_TYPE)
    is_covered = outcome is ItemOutcome.COVERED
    taken = 0 if depreciation is None else depreciation.amount_cents
    return SettledItem(
        item_id=item.id,
        judgment=judgment,
        outcome=outcome,
        decided_by=decided_by,
        clauses=clauses,
        missing_facts=_in_order(missing) if outcome is ItemOutcome.UNDETERMINED else (),
        replacement_cost_cents=item.replacement_cost_cents,
        depreciation=depreciation if is_covered else None,
        amount_cents=item.replacement_cost_cents - taken if is_covered else None,
    )


def _in_order(facts: Iterable[NeededFact]) -> tuple[NeededFact, ...]:
    return tuple(sorted(facts, key=_FACTS_IN_ORDER.index))


@dataclass(frozen=True, slots=True)
class _Cap:
    """The most that some items of one coverage are paid together."""

    rule: PayoutRule
    items: tuple[SettledItem, ...]
    # None for a tenth of a limit nobody has said.
    bound_cents: int | None


def _tenth(limit_cents: int | None) -> int | None:
    if limit_cents is None:
        return None
    return round_half_up(Fraction(limit_cents * CAP_PERCENT, 100))


def _building_totals(
    items: tuple[SettledItem, ...],
    garage: frozenset[DamagedItemId],
    terms: CoverageTerms,
) -> CoverageTotals:
    in_garage = tuple(
        item for item in _covered(items, Coverage.BUILDING) if item.item_id in garage
    )
    caps = [_Cap(PayoutRule.GARAGE_CAP, in_garage, _tenth(terms.limit_cents))]
    return _totals(items, Coverage.BUILDING, caps, terms)


def _contents_totals(
    items: tuple[SettledItem, ...], terms: CoverageTerms
) -> CoverageTotals:
    covered = _covered(items, Coverage.CONTENTS)
    tenth = _tenth(terms.limit_cents)
    groups = (
        (LimitGroup.SPECIAL_LIMIT, PayoutRule.SPECIAL_LIMIT, SPECIAL_LIMIT_CENTS),
        (LimitGroup.TENANT_IMPROVEMENTS, PayoutRule.IMPROVEMENTS_CAP, tenth),
        (LimitGroup.UNIT_INTERIOR, PayoutRule.UNIT_INTERIOR_CAP, tenth),
    )
    caps = [
        _Cap(
            rule,
            tuple(item for item in covered if item.judgment.limit_group is group),
            bound,
        )
        for group, rule, bound in groups
    ]
    return _totals(items, Coverage.CONTENTS, caps, terms)


def _covered(
    items: tuple[SettledItem, ...], coverage: Coverage
) -> tuple[SettledItem, ...]:
    return tuple(
        item
        for item in items
        if item.outcome is ItemOutcome.COVERED and item.judgment.coverage is coverage
    )


def _worth(items: Iterable[SettledItem]) -> int:
    return sum(item.amount_cents or 0 for item in items)


def _totals(
    items: tuple[SettledItem, ...],
    coverage: Coverage,
    caps: Iterable[_Cap],
    terms: CoverageTerms,
) -> CoverageTotals:
    covered = _covered(items, coverage)
    replacement_cost = sum(item.replacement_cost_cents for item in covered)
    missing = _blank_terms(coverage, terms) if covered else ()
    reductions, left = _reduce(_worth(covered), caps, terms)
    return CoverageTotals(
        replacement_cost_cents=replacement_cost,
        depreciation_cents=replacement_cost - _worth(covered),
        reductions=reductions,
        missing_facts=missing,
        payable_cents=None if missing else left,
        left_out_items=sum(
            item.outcome is ItemOutcome.UNDETERMINED
            and item.judgment.coverage is coverage
            for item in items
        ),
    )


def _blank_terms(coverage: Coverage, terms: CoverageTerms) -> tuple[NeededFact, ...]:
    limit, deductible = (
        (NeededFact.COVERAGE_A_LIMIT, NeededFact.COVERAGE_A_DEDUCTIBLE)
        if coverage is Coverage.BUILDING
        else (NeededFact.COVERAGE_B_LIMIT, NeededFact.COVERAGE_B_DEDUCTIBLE)
    )
    blanks = ((limit, terms.limit_cents), (deductible, terms.deductible_cents))
    return tuple(fact for fact, cents in blanks if cents is None)


def _reduce(
    worth: int, caps: Iterable[_Cap], terms: CoverageTerms
) -> tuple[tuple[Reduction, ...], int]:
    """Take off what can be worked out, and stop at the first bound nobody has said."""
    steps = [
        *((cap.rule, cap.bound_cents, _worth(cap.items)) for cap in caps if cap.items),
        # These two hold for whatever is left by then.
        (PayoutRule.DEDUCTIBLE, terms.deductible_cents, None),
        (PayoutRule.COVERAGE_LIMIT, terms.limit_cents, None),
    ]
    reductions: list[Reduction] = []
    left = worth
    for rule, bound, held in steps:
        if bound is None:
            break
        amount = left if held is None else held
        over = max(0, amount - bound)
        taken = amount - over if rule is PayoutRule.DEDUCTIBLE else over
        if taken:
            reductions.append(
                Reduction(rule=rule, amount_cents=taken, bound_cents=bound)
            )
            left -= taken
    return tuple(reductions), left


def _warnings(facts: ClaimFacts) -> tuple[SettlementWarning, ...]:
    warnings: list[SettlementWarning] = []
    if facts.building_type is BuildingType.CONDOMINIUM:
        warnings.append(SettlementWarning.CONDOMINIUM_AS_ONE_UNIT)
    is_dwelling = facts.building_type not in {None, *_UNINSURED}
    # A $0 limit is no building coverage, not too little of it.
    is_bought = facts.building.limit_cents not in {None, 0}
    if is_dwelling and is_bought and is_insured_to_value(facts) is False:
        warnings.append(SettlementWarning.UNDERINSURED)
    return tuple(warnings)
