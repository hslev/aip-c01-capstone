"""Making one thing wrong in the fields of a Proof of Loss.

Each function returns the fields to replace and nothing else, so that a case has
exactly the one error its Source Record names.
"""

from datetime import date, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING

from claimgen.source_record import Defect, SourceField
from claimgen.truth import day, money, spoken_day

if TYPE_CHECKING:
    from random import Random

    from claimgen.truth import Fields

_CENT = Decimal("0.01")
_CLAIMED = ("coverage_a.amount_claimed", "coverage_b.amount_claimed")
_NET = "net_amount_claimed"


def leave_out(path: str, fields: Fields) -> tuple[Fields, Defect]:
    """A field the Policyholder forgot."""
    blank = SourceField(value=None, printed=None, pii=fields[path].pii)
    return {path: blank}, Defect(kind="missing", fields=(path,))


def misadd(fields: Fields, random: Random) -> tuple[Fields, Defect]:
    """A net amount that isn't the sum of the two above it."""
    wrong = amount(fields, _NET) + random.randint(1, 9) * 1000
    return {_NET: money(wrong)}, Defect(kind="net_mismatch", fields=(_NET,))


def claim_above_coverage(fields: Fields, random: Random) -> tuple[Fields, Defect]:
    """More than the policy covers, and added up correctly."""
    a, b = _CLAIMED
    above = amount(fields, "coverage_a.amount_of_coverage") + random.randint(5, 40) * (
        1000
    )
    changed = {a: money(above), _NET: money(above + amount(fields, b))}
    return changed, Defect(kind="over_coverage", fields=(a,))


def sign_too_early(fields: Fields, random: Random) -> tuple[Fields, Defect]:
    """A signature from before the loss it swears to."""
    signed = _date_of_loss(fields) - timedelta(days=random.randint(3, 30))
    return (
        {"date_signed": day(signed)},
        Defect(kind="signed_before_loss", fields=("date_signed",)),
    )


def say_the_date(fields: Fields) -> tuple[Fields, Defect]:
    """A date of loss in words and without a year, which is no date."""
    path = "date_of_loss"
    text = SourceField(value=None, printed=spoken_day(_date_of_loss(fields)))
    return {path: text}, Defect(kind="unparsable", fields=(path,))


def doubt_an_amount(fields: Fields) -> tuple[Fields, Defect]:
    """A question mark for a digit the Policyholder wasn't sure of."""
    path = _CLAIMED[1]
    # The last digit before the cents: $12,480.00 becomes $12,48?.00.
    printed = f"${amount(fields, path):,.2f}"
    text = SourceField(value=None, printed=f"{printed[:-4]}?{printed[-3:]}")
    return {path: text}, Defect(kind="unparsable", fields=(path,))


def leave_unsigned() -> tuple[Fields, Defect]:
    """No signature, on a form that is dated all the same."""
    path = "signature_present"
    return (
        {path: SourceField(value="false", printed=None)},
        Defect(kind="unsigned", fields=(path,)),
    )


def report_again(
    original: str, fields: Fields, random: Random
) -> tuple[Fields, Defect]:
    """A second form for the loss of case ``original``, from a newer estimate."""
    a, b = _CLAIMED
    # Always lower, so it can't pass the coverage.
    lower = [
        (amount(fields, path) * random.randint(930, 985) / 1000).quantize(_CENT)
        for path in (a, b)
    ]
    signed = date.fromisoformat(_value(fields, "date_signed")) + timedelta(
        days=random.randint(1, 5)
    )
    changed = {
        a: money(lower[0]),
        b: money(lower[1]),
        _NET: money(sum(lower, Decimal(0))),
        "date_signed": day(signed),
    }
    return changed, Defect(kind="likely_duplicate", duplicate_of=original)


def swap_for_an_invoice(fields: Fields) -> tuple[Fields, Defect]:
    """No Proof of Loss at all: its fields are blank, whatever the page says."""
    changed = {
        # The invoice names its customer; those are labelled as on any document.
        path: SourceField(
            value=None,
            printed=field.printed if field.pii is not None else None,
            pii=field.pii,
        )
        for path, field in fields.items()
    }
    return changed, Defect(kind="decoy")


def amount(fields: Fields, path: str) -> Decimal:
    """The true amount of a field that has one."""
    return Decimal(_value(fields, path))


def _date_of_loss(fields: Fields) -> date:
    return date.fromisoformat(_value(fields, "date_of_loss"))


def _value(fields: Fields, path: str) -> str:
    value = fields[path].value
    if value is None:
        msg = f"{path} is already blank"
        raise ValueError(msg)
    return value


__all__ = [
    "amount",
    "claim_above_coverage",
    "doubt_an_amount",
    "leave_out",
    "leave_unsigned",
    "misadd",
    "report_again",
    "say_the_date",
    "sign_too_early",
    "swap_for_an_invoice",
]
