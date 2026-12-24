"""The fields of a Proof of Loss: the one definition everything else follows.

The extraction blueprint is generated from it, the pipeline reads values by it and
the API names fields by it, so a field is added or renamed here and nowhere else.
"""

from dataclasses import dataclass
from enum import StrEnum


class FieldKey(StrEnum):
    """The fields of a Claim, by the name they are stored and sent under.

    A dot puts a field in a group: the form asks the same three amounts per coverage.
    """

    POLICY_NUMBER = "policy_number"
    POLICYHOLDER_NAME = "policyholder_name"
    PROPERTY_STREET = "property_street"
    PROPERTY_CITY = "property_city"
    PROPERTY_STATE = "property_state"
    PROPERTY_ZIP = "property_zip"
    PHONE = "phone"
    EMAIL = "email"
    DATE_OF_LOSS = "date_of_loss"
    CAUSE_OF_LOSS = "cause_of_loss"
    BUILDING_TYPE = "building_type"
    OCCUPANCY = "occupancy"
    COVERAGE_A_AMOUNT_OF_COVERAGE = "coverage_a.amount_of_coverage"
    COVERAGE_A_DEDUCTIBLE = "coverage_a.deductible"
    COVERAGE_A_AMOUNT_CLAIMED = "coverage_a.amount_claimed"
    COVERAGE_B_AMOUNT_OF_COVERAGE = "coverage_b.amount_of_coverage"
    COVERAGE_B_DEDUCTIBLE = "coverage_b.deductible"
    COVERAGE_B_AMOUNT_CLAIMED = "coverage_b.amount_claimed"
    NET_AMOUNT_CLAIMED = "net_amount_claimed"
    SIGNATURE_PRESENT = "signature_present"
    DATE_SIGNED = "date_signed"


class FieldKind(StrEnum):
    """What a field's value is, which decides its canonical text."""

    TEXT = "text"
    POLICY_NUMBER = "policy_number"
    REGION = "region"
    ZIP = "zip"
    PHONE = "phone"
    EMAIL = "email"
    DATE = "date"
    CHOICE = "choice"
    MONEY = "money"
    YES_NO = "yes_no"


@dataclass(frozen=True, slots=True, kw_only=True)
class Choice:
    """One checkbox of a question: the text printed beside it, and its stable code."""

    printed: str
    code: str


@dataclass(frozen=True, slots=True, kw_only=True)
class FieldDefinition:
    """One field: what it is, and where a reader finds it on the form."""

    key: FieldKey
    kind: FieldKind
    # For whoever reads the document, a person or a model.
    instruction: str
    choices: tuple[Choice, ...] = ()


_CAUSES = (
    Choice(
        printed="Unusual and rapid accumulation or runoff of surface waters from any "
        "source",
        code="surface_water_runoff",
    ),
    Choice(printed="Overflow of inland or tidal waters", code="overflow_of_waters"),
    Choice(
        printed="Mudflow from loss of brush cover and excessive rain", code="mudflow"
    ),
    Choice(
        printed="Water containment system break, backup or release (e.g., dam, "
        "reservoir, levee, water supply or sewer system)",
        code="containment_failure",
    ),
    Choice(
        printed="Land collapse/subsidence along a shore from erosion/undermining "
        "caused by waves/currents > anticip. levels",
        code="shore_collapse",
    ),
    Choice(
        printed="No flood damage (Loss Avoidance Measures only)",
        code="loss_avoidance_only",
    ),
)
# The form tells mixed use and both non-residential uses apart; a Claim doesn't.
_BUILDING_TYPES = (
    Choice(printed="Residential single-family dwelling", code="single_family"),
    Choice(printed="Residential 2-4 family building", code="two_to_four_family"),
    Choice(
        printed="Residential multi-family (5-or-more) building", code="multi_family"
    ),
    Choice(
        printed="Residential multi-family (mixed-use) building", code="multi_family"
    ),
    Choice(printed="Residential condominium building", code="condominium"),
    Choice(printed="Non-residential building (business)", code="non_residential"),
    Choice(
        printed="Non-residential building (other than a business)",
        code="non_residential",
    ),
)
_OCCUPANCIES = (
    Choice(printed="Owner-occupied (principal residence)", code="principal_residence"),
    Choice(printed="Owner-occupied (seasonal residence)", code="seasonal_residence"),
    Choice(printed="Owner-occupied (commercial use)", code="owner_commercial"),
    Choice(printed="Owner-occupied (municipal use)", code="owner_municipal"),
    Choice(printed="Owner-unoccupied", code="owner_unoccupied"),
    Choice(printed="Tenant-occupied", code="tenant_occupied"),
)


def _field(
    key: FieldKey,
    kind: FieldKind,
    instruction: str,
    choices: tuple[Choice, ...] = (),
) -> FieldDefinition:
    return FieldDefinition(key=key, kind=kind, instruction=instruction, choices=choices)


def _amount(key: FieldKey, column: str, row: str) -> FieldDefinition:
    return _field(
        key,
        FieldKind.MONEY,
        f"The dollar amount in the {column} column of the {row} row, as written.",
    )


_COVERAGE_A = "COVERAGE A - BUILDING PROPERTY"
_COVERAGE_B = "COVERAGE B - PERSONAL PROPERTY"

# In the order of the form, which is the order an Adjuster reads them in.
FIELD_DEFINITIONS: tuple[FieldDefinition, ...] = (
    _field(
        FieldKey.POLICY_NUMBER,
        FieldKind.POLICY_NUMBER,
        "The flood policy number after POLICY NO., as written.",
    ),
    _field(
        FieldKey.POLICYHOLDER_NAME,
        FieldKind.TEXT,
        "The full name after POLICYHOLDER, as written.",
    ),
    _field(
        FieldKey.PROPERTY_STREET,
        FieldKind.TEXT,
        "The street line after PROPERTY ADDRESS, without city, state or ZIP. "
        "Not the mailing address.",
    ),
    _field(
        FieldKey.PROPERTY_CITY,
        FieldKind.TEXT,
        "The city of the property address. Not the mailing address.",
    ),
    _field(
        FieldKey.PROPERTY_STATE,
        FieldKind.REGION,
        "The two-letter state code of the property address. Not the mailing address.",
    ),
    _field(
        FieldKey.PROPERTY_ZIP,
        FieldKind.ZIP,
        "The ZIP code of the property address. Not the mailing address.",
    ),
    _field(
        FieldKey.PHONE,
        FieldKind.PHONE,
        "The policyholder's phone number after PHONE NO. Not the agent's.",
    ),
    _field(
        FieldKey.EMAIL,
        FieldKind.EMAIL,
        "The policyholder's email address after EMAIL #1.",
    ),
    _field(
        FieldKey.DATE_OF_LOSS,
        FieldKind.DATE,
        "The date after DATE OF LOSS, as written (MM/DD/YYYY).",
    ),
    _field(
        FieldKey.CAUSE_OF_LOSS,
        FieldKind.CHOICE,
        "The text of the marked option under How flood loss happened.",
        _CAUSES,
    ),
    _field(
        FieldKey.BUILDING_TYPE,
        FieldKind.CHOICE,
        "The text of the marked option under Building type.",
        _BUILDING_TYPES,
    ),
    _field(
        FieldKey.OCCUPANCY,
        FieldKind.CHOICE,
        "The text of the marked option under Ownership/use.",
        _OCCUPANCIES,
    ),
    _amount(FieldKey.COVERAGE_A_AMOUNT_OF_COVERAGE, "AMOUNT OF COVERAGE", _COVERAGE_A),
    _amount(FieldKey.COVERAGE_A_DEDUCTIBLE, "DEDUCTIBLE", _COVERAGE_A),
    _amount(FieldKey.COVERAGE_A_AMOUNT_CLAIMED, "AMOUNT CLAIMED", _COVERAGE_A),
    _amount(FieldKey.COVERAGE_B_AMOUNT_OF_COVERAGE, "AMOUNT OF COVERAGE", _COVERAGE_B),
    _amount(FieldKey.COVERAGE_B_DEDUCTIBLE, "DEDUCTIBLE", _COVERAGE_B),
    _amount(FieldKey.COVERAGE_B_AMOUNT_CLAIMED, "AMOUNT CLAIMED", _COVERAGE_B),
    _field(
        FieldKey.NET_AMOUNT_CLAIMED,
        FieldKind.MONEY,
        "The dollar amount after NET AMOUNT CLAIMED, as written.",
    ),
    _field(
        FieldKey.SIGNATURE_PRESENT,
        FieldKind.YES_NO,
        "Is there a signature on the POLICYHOLDER SIGNATURE line? A printed name "
        "elsewhere is not a signature.",
    ),
    _field(
        FieldKey.DATE_SIGNED,
        FieldKind.DATE,
        "The date after DATE SIGNED, as written (MM/DD/YYYY).",
    ),
)

# For sorting values by where they stand on the form.
FORM_ORDER = {
    definition.key: place for place, definition in enumerate(FIELD_DEFINITIONS)
}
