"""The Policy's payout rules that code applies, each with the clause it comes from.

Coverage lists and exclusions aren't here: those are read and judged, not calculated.
A test holds every clause against the Policy's text.
"""

from enum import Enum

from claims_handling.domain.policy_clause import ClauseId

SPECIAL_LIMIT_CENTS = 250_000
# The most building coverage the NFIP sells for one dwelling.
MAX_BUILDING_LIMIT_CENTS = 25_000_000
# Of the dwelling's full replacement cost, for a house to be paid at replacement cost.
INSURED_TO_VALUE_PERCENT = 80
# Of the coverage limit, for a detached garage, improvements or a unit's interior.
CAP_PERCENT = 10


def _dollars(cents: int) -> str:
    return f"${cents // 100:,}"


class PayoutRule(Enum):
    """One rule: its clause, and the words in it that the rule stands on.

    The words are built from the figure the code calculates with, so neither the code
    nor the Policy can change it alone.
    """

    UNINSURED_BUILDING = (
        "I.A",
        "insures the following types of property only",
    )
    SINGLE_FAMILY_ONLY = (
        "VII.R.1.a",
        "Replacement Cost Loss Settlement, described in R.2 below, applies to a "
        "single-family dwelling",
    )
    PRINCIPAL_RESIDENCE_ONLY = ("VII.R.1.a.1", "your principal residence")
    INSURED_TO_VALUE = (
        "VII.R.1.a.2",
        f"{INSURED_TO_VALUE_PERCENT} percent or more of its full replacement cost "
        "immediately before the loss, or is the maximum amount of insurance available",
    )
    MAXIMUM_INSURANCE = (
        "VII.B.2",
        f"maximum coverage available under the Act, of "
        f"{_dollars(MAX_BUILDING_LIMIT_CENTS)}",
    )
    UNDERINSURED = (
        "VII.R.4.a",
        f"less than {INSURED_TO_VALUE_PERCENT} percent of its full replacement cost",
    )
    PROPORTIONAL = ("VII.R.4.a.2", "A proportion of the cost to repair or replace")
    TWO_TO_FOUR_FAMILY = ("VII.R.4.b", "A two-, three-, or four-family dwelling")
    NOT_SINGLE_FAMILY = (
        "VII.R.4.c",
        "not used exclusively for single-family dwelling purposes",
    )
    DETACHED_GARAGE = ("VII.R.4.d", "Detached garages")
    PERSONAL_PROPERTY = ("VII.R.4.e", "Personal property")
    APPLIANCE_OR_CARPET = ("VII.R.4.f", "Appliances, carpets, and carpet pads")
    OUTDOOR_EQUIPMENT = ("VII.R.4.g", "other outdoor equipment")
    NOT_PRINCIPAL_RESIDENCE = (
        "VII.R.4.i",
        "A dwelling that is not your principal residence",
    )
    SPECIAL_LIMIT = (
        "III.B.8",
        f"no more than {_dollars(SPECIAL_LIMIT_CENTS)} for any one loss",
    )
    GARAGE_CAP = (
        "III.A.3",
        f"no more than {CAP_PERCENT} percent of the limit of liability on the dwelling",
    )
    IMPROVEMENTS_CAP = (
        "III.B.6",
        f"not more than {CAP_PERCENT} percent of the limit of liability shown for "
        "personal property",
    )
    UNIT_INTERIOR_CAP = (
        "III.B.7",
        f"not more than {CAP_PERCENT} percent of the limit of liability shown for "
        "personal property",
    )
    DEDUCTIBLE = ("VI.A", "only that part of the loss that exceeds your deductible")
    SEPARATE_DEDUCTIBLES = ("VI.B", "separate deductibles apply")
    COVERAGE_LIMIT = ("VI.A", "subject to the limit of liability that applies")

    def __init__(self, clause: str, words: str) -> None:
        """Name the parts of the pair."""
        self.clause = ClauseId(clause)
        self.words = words
