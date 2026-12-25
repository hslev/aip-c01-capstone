"""From the columns of an NFIP record to the values a Policyholder writes."""

from datetime import date

import pytest

from claimgen import Anchor, Anchors, SourceRecord, golden_set

pytestmark = pytest.mark.timeout(30)  # Faker loads its word lists.


def _record(**changes: object) -> SourceRecord:
    anchor = Anchor.model_validate(
        {
            "id": "1",
            "state": "LA",
            "reportedZipCode": "70112",
            "dateOfLoss": date(2021, 8, 29),
            "causeOfDamage": "1",
            "occupancyType": 11,
            "primaryResidenceIndicator": True,
            "rentalPropertyIndicator": False,
            "totalBuildingInsuranceCoverage": 250000,
            "totalContentsInsuranceCoverage": 10000,
            "buildingDeductibleCode": "F",
            "contentsDeductibleCode": "A",
            "buildingDamageAmount": 41250,
            "contentsDamageAmount": 90000,
            **changes,
        }
    )
    anchors = Anchors(refreshed_on=date(2026, 11, 16), seed=1, anchors=(anchor,) * 34)
    return golden_set(anchors, seed=1)[0]


def test_an_amount_claimed_is_the_damage_after_the_deductible() -> None:
    """The form's own script; cents are ours, as FEMA rounds to dollars."""
    fields = _record().fields

    assert fields["coverage_a.deductible"].printed == "$1,250.00"
    assert (fields["coverage_a.amount_claimed"].value or "").startswith("40000.")
    assert fields["date_of_loss"].printed == "08/29/2021"
    assert fields["property_state"].value == "LA"
    assert fields["property_zip"].value == "70112"


def test_an_amount_claimed_stops_at_the_coverage() -> None:
    """80,000 of damage after the deductible, on a 10,000 policy."""
    claimed = _record().fields["coverage_b.amount_claimed"]

    assert claimed.value == "10000.00"
    assert claimed.printed == "$10,000.00"


@pytest.mark.parametrize(
    ("code", "cause"),
    [
        ("1", "overflow_of_waters"),
        ("A", "overflow_of_waters"),
        ("4", "surface_water_runoff"),
        ("9", "shore_collapse"),
    ],
)
def test_a_cause_code_marks_an_option_of_the_form(code: str, cause: str) -> None:
    """NFIP's codes and the form's options are two vocabularies (#97)."""
    assert _record(causeOfDamage=code).fields["cause_of_loss"].value == cause


@pytest.mark.parametrize(
    ("occupancy_type", "building"),
    [
        (1, "single_family"),
        (12, "two_to_four_family"),
        (13, "multi_family"),
        (16, "condominium"),
        (18, "non_residential"),
    ],
)
def test_an_occupancy_code_marks_a_building_type(
    occupancy_type: int, building: str
) -> None:
    """The old and the Risk Rating 2.0 codes both occur since 2021."""
    record = _record(occupancyType=occupancy_type)

    assert record.fields["building_type"].value == building


@pytest.mark.parametrize(
    ("changes", "occupancy"),
    [
        ({}, "principal_residence"),
        ({"primaryResidenceIndicator": False}, "seasonal_residence"),
        ({"rentalPropertyIndicator": True}, "tenant_occupied"),
        ({"occupancyType": 18}, "owner_commercial"),
    ],
)
def test_the_residence_indicators_mark_a_use(
    changes: dict[str, object], occupancy: str
) -> None:
    """NFIP has two yes/no columns where the form has six options."""
    assert _record(**changes).fields["occupancy"].value == occupancy
