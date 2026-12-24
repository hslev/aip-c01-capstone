"""The true values of one loss: what its Policyholder means to write on the form."""

import calendar
from datetime import date, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING

from faker import Faker

from claimgen.anchors import DEDUCTIBLES
from claimgen.source_record import PiiType, SourceField

if TYPE_CHECKING:
    from random import Random

    from claimgen.anchors import Anchor

type Fields = dict[str, SourceField]

_CENT = Decimal("0.01")
# A Proof of Loss is due within 60 days of the loss.
_SIGNED_AFTER_DAYS = (5, 55)
# NFIP codes to the form's options: (code Claims Handling uses, text printed).
_WATERS = ("overflow_of_waters", "Overflow of inland or tidal waters")
_RUNOFF = (
    "surface_water_runoff",
    "Unusual and rapid accumulation or runoff of surface waters from any source",
)
_COLLAPSE = (
    "shore_collapse",
    "Land collapse/subsidence along a shore from erosion/undermining caused by "
    "waves/currents > anticip. levels",
)
_CAUSES = {
    **dict.fromkeys("123A", _WATERS),
    "4": _RUNOFF,
    **dict.fromkeys("789", _COLLAPSE),
}
_NON_RESIDENTIAL = (4, 6, 18, 19)
_BUILDINGS = {
    **dict.fromkeys((1, 11), ("single_family", "Residential single-family dwelling")),
    **dict.fromkeys((2, 12), ("two_to_four_family", "Residential 2-4 family building")),
    **dict.fromkeys(
        (3, 13), ("multi_family", "Residential multi-family (5-or-more) building")
    ),
    **dict.fromkeys((15, 16), ("condominium", "Residential condominium building")),
    **dict.fromkeys(
        _NON_RESIDENTIAL, ("non_residential", "Non-residential building (business)")
    ),
}

# Built once: each new Faker looks through all its providers on disk. Every
# Policyholder seeds it again, so no record depends on the one before.
_FAKER = Faker("en_US")


def true_fields(anchor: Anchor, random: Random) -> Fields:
    """Every field of a form without errors, all of it drawn from ``random``."""
    signed = anchor.date_of_loss + timedelta(days=random.randint(*_SIGNED_AFTER_DAYS))
    building = _coverage(
        anchor.total_building_insurance_coverage,
        anchor.building_deductible_code,
        anchor.building_damage_amount,
        random,
    )
    contents = _coverage(
        anchor.total_contents_insurance_coverage,
        anchor.contents_deductible_code,
        anchor.contents_damage_amount,
        random,
    )
    cause, building_type = (
        _CAUSES[anchor.cause_of_damage],
        _BUILDINGS[anchor.occupancy_type],
    )
    return {
        **_policyholder(anchor, random),
        "date_of_loss": day(anchor.date_of_loss),
        "cause_of_loss": SourceField(value=cause[0], printed=cause[1]),
        "building_type": SourceField(value=building_type[0], printed=building_type[1]),
        "occupancy": _occupancy(anchor),
        **{f"coverage_a.{name}": money(usd) for name, usd in building.items()},
        **{f"coverage_b.{name}": money(usd) for name, usd in contents.items()},
        "net_amount_claimed": money(
            building["amount_claimed"] + contents["amount_claimed"]
        ),
        "signature_present": SourceField(value="true", printed="Signed"),
        "date_signed": day(signed),
    }


def money(usd: Decimal) -> SourceField:
    """An amount as the form prints it."""
    return SourceField(value=f"{usd:.2f}", printed=f"${usd:,.2f}")


def day(value: date) -> SourceField:
    """A date as the form asks for it."""
    return SourceField(value=value.isoformat(), printed=f"{value:%m/%d/%Y}")


def spoken_day(value: date) -> str:
    """The same date as people say it, without the year: June 3rd."""
    teens = range(11, 14)
    ending = {1: "st", 2: "nd", 3: "rd"}.get(value.day % 10, "th")
    if value.day in teens:
        ending = "th"
    return f"{calendar.month_name[value.month]} {value.day}{ending}"


def _coverage(
    coverage: int, deductible_code: str, damage: int, random: Random
) -> dict[str, Decimal]:
    deductible = Decimal(DEDUCTIBLES[deductible_code])
    # FEMA publishes whole dollars; a contractor's estimate has cents.
    loss = Decimal(damage) + random.randrange(100) * _CENT
    return {
        "amount_of_coverage": Decimal(coverage),
        "deductible": deductible,
        "amount_claimed": min(max(loss - deductible, Decimal(0)), Decimal(coverage)),
    }


def _occupancy(anchor: Anchor) -> SourceField:
    if anchor.rental_property_indicator:
        value, printed = "tenant_occupied", "Tenant-occupied"
    elif anchor.occupancy_type in _NON_RESIDENTIAL:
        value, printed = "owner_commercial", "Owner-occupied (commercial use)"
    elif anchor.primary_residence_indicator:
        value, printed = "principal_residence", "Owner-occupied (principal residence)"
    else:
        value, printed = "seasonal_residence", "Owner-occupied (seasonal residence)"
    return SourceField(value=value, printed=printed)


def _policyholder(anchor: Anchor, random: Random) -> Fields:
    _FAKER.seed_instance(random.getrandbits(64))
    first, last = _FAKER.first_name(), _FAKER.last_name()
    # Numbers and domains reserved for fiction: they can't reach anybody.
    area, line = random.randint(201, 989), random.randint(100, 199)
    mailbox = f"{first}.{last}".lower().replace("'", "").replace(" ", "")
    email = f"{mailbox}@example.{random.choice(('com', 'org', 'net'))}"
    prefix = "".join(random.choices("ABCDEFGHJKLMNPRSTUVWXYZ", k=2))
    policy_number = f"{prefix}{random.randrange(10**8):08}"

    def address(text: str) -> SourceField:
        return SourceField(value=text, printed=text, pii=PiiType.ADDRESS)

    name = f"{first} {last}"
    return {
        "policy_number": SourceField(
            value=policy_number,
            printed=policy_number,
            pii=PiiType.NFIP_POLICY_NUMBER,
        ),
        "policyholder_name": SourceField(value=name, printed=name, pii=PiiType.NAME),
        "property_street": address(_FAKER.street_address()),
        # FEMA withholds every city ("Currently Unavailable").
        "property_city": address(_FAKER.city()),
        "property_state": address(anchor.state),
        "property_zip": address(anchor.reported_zip_code),
        "phone": SourceField(
            value=f"{area}5550{line}",
            printed=f"({area}) 555-0{line}",
            pii=PiiType.PHONE,
        ),
        "email": SourceField(value=email, printed=email, pii=PiiType.EMAIL),
    }


__all__ = ["Fields", "day", "money", "spoken_day", "true_fields"]
