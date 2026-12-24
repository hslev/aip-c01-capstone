"""What the 36 Source Records hold, and that they can be made again."""

from collections import Counter
from decimal import Decimal
from itertools import product
from pathlib import Path

import pytest

from claimgen import (
    FIELD_PATHS,
    SMOKE_IDS,
    Anchors,
    PiiType,
    SourceRecord,
    golden_set,
    load_manifest,
)

GOLDEN = Path(__file__).resolve().parents[3] / "evals/golden/proof-of-loss"

# The first use of Faker loads every one of its word lists.
pytestmark = pytest.mark.timeout(30)


@pytest.fixture(scope="module")
def records() -> dict[str, SourceRecord]:
    """The golden set, made from the committed anchors and seed."""
    seed = load_manifest(GOLDEN).seed
    return {record.id: record for record in golden_set(Anchors.load(GOLDEN), seed)}


def _amount(record: SourceRecord, path: str) -> Decimal:
    value = record.fields[path].value
    assert value is not None, f"{record.id} has no {path}"
    return Decimal(value)


def test_the_same_anchors_and_seed_give_the_committed_records(
    records: dict[str, SourceRecord],
) -> None:
    """The ground truth can be checked by anyone, without the NFIP file."""
    committed = {
        path.parent.name: path.read_bytes()
        for path in GOLDEN.glob("pol-*/source-record.json")
    }

    assert {name: record.to_json() for name, record in records.items()} == committed


def test_another_seed_gives_other_policyholders() -> None:
    """Otherwise the seed in the manifest would explain nothing."""
    anchors = Anchors.load(GOLDEN)

    first, second = (golden_set(anchors, seed)[0].fields for seed in (1, 2))

    assert first["policy_number"] != second["policy_number"]
    assert first["policyholder_name"] != second["policyholder_name"]


def test_every_layout_and_noise_level_has_four_cases(
    records: dict[str, SourceRecord],
) -> None:
    """Accuracy is reported per cell, so the cells weigh the same."""
    cells = Counter((record.layout, record.noise) for record in records.values())
    layouts, noises = ("typed", "handwritten", "shifted"), ("none", "light", "heavy")
    assert cells == dict.fromkeys(product(layouts, noises), 4)


def test_eleven_cases_have_the_planned_defects(
    records: dict[str, SourceRecord],
) -> None:
    """The mix #98 decided; the other 25 are clean."""
    kinds = Counter(record.defect.kind for record in records.values() if record.defect)

    assert kinds == {
        "missing": 2,
        "net_mismatch": 1,
        "over_coverage": 1,
        "signed_before_loss": 1,
        "unparsable": 2,
        "unsigned": 1,
        "decoy": 1,
        "likely_duplicate": 2,
    }


def test_the_smoke_subset_covers_every_cell_and_whole_pairs(
    records: dict[str, SourceRecord],
) -> None:
    """Nine pages have to try everything; half a pair would duplicate nothing."""
    smoke = [records[case] for case in SMOKE_IDS]

    every_cell = {(record.layout, record.noise) for record in records.values()}
    assert sorted((r.layout, r.noise) for r in smoke) == sorted(every_cell)
    originals = {
        record.defect.duplicate_of
        for record in smoke
        if record.defect and record.defect.duplicate_of is not None
    }
    assert originals
    assert originals <= set(SMOKE_IDS)


def _warnings(record: SourceRecord) -> set[str]:
    """The cross-checks of #97, worked out from the values alone."""
    fields = {path: field.value for path, field in record.fields.items()}
    found = set()
    a, b, net = (
        fields[path]
        for path in (
            "coverage_a.amount_claimed",
            "coverage_b.amount_claimed",
            "net_amount_claimed",
        )
    )
    if (
        a is not None
        and b is not None
        and net is not None
        and Decimal(a) + Decimal(b) != Decimal(net)
    ):
        found.add("net_mismatch")
    for part in "ab":
        claimed = fields[f"coverage_{part}.amount_claimed"]
        coverage = fields[f"coverage_{part}.amount_of_coverage"]
        if (
            claimed is not None
            and coverage is not None
            and Decimal(claimed) > Decimal(coverage)
        ):
            found.add("over_coverage")
    signed, lost = fields["date_signed"], fields["date_of_loss"]
    if signed is not None and lost is not None and signed < lost:
        found.add("signed_before_loss")
    return found


def test_only_the_cross_check_cases_break_a_cross_check(
    records: dict[str, SourceRecord],
) -> None:
    """A second, accidental error would be scored as a false warning."""
    checks = {"net_mismatch", "over_coverage", "signed_before_loss"}

    for record in records.values():
        kind = record.defect.kind if record.defect else None
        assert _warnings(record) == checks & {kind}, record.id


def test_a_field_is_blank_only_where_the_defect_says_so(
    records: dict[str, SourceRecord],
) -> None:
    """The scorer expects a value everywhere else."""
    for record in records.values():
        blank = {path for path, field in record.fields.items() if field.value is None}
        kind = record.defect.kind if record.defect else None
        if kind == "decoy":
            assert blank == FIELD_PATHS
        elif kind in {"missing", "unparsable"}:
            assert record.defect
            assert blank == set(record.defect.fields)
            printed = {record.fields[path].printed is not None for path in blank}
            assert printed == {kind == "unparsable"}
        else:
            assert blank == set(), record.id


def test_only_the_unsigned_case_and_the_decoy_lack_a_signature(
    records: dict[str, SourceRecord],
) -> None:
    """The form is dated either way, so the signature is the only difference."""
    unsigned = {
        name
        for name, record in records.items()
        if record.fields["signature_present"].value != "true"
    }

    defects = {name: record.defect for name, record in records.items()}
    assert unsigned == {
        name
        for name, defect in defects.items()
        if defect and defect.kind in {"unsigned", "decoy"}
    }


def test_a_likely_duplicate_repeats_an_earlier_loss_on_another_looking_page(
    records: dict[str, SourceRecord],
) -> None:
    """Same policy and date of loss is the rule; same amounts would be a copy."""
    pairs = [
        (record, records[record.defect.duplicate_of])
        for record in records.values()
        if record.defect and record.defect.duplicate_of is not None
    ]

    assert [second.id for second, _ in pairs] == ["pol-029", "pol-036"]
    for second, first in pairs:
        assert first.id < second.id
        assert first.defect is None
        for path in ("policy_number", "policyholder_name", "date_of_loss"):
            assert second.fields[path] == first.fields[path]
        assert (first.layout, first.noise) != (second.layout, second.noise)
        for path in ("coverage_a.amount_claimed", "net_amount_claimed"):
            assert _amount(second, path) != _amount(first, path)


def test_no_other_two_cases_look_like_the_same_loss(
    records: dict[str, SourceRecord],
) -> None:
    """An unplanned Likely Duplicate would be scored as a wrong one."""
    paired = {
        record.id
        for record in records.values()
        if record.defect and record.defect.duplicate_of is not None
    }
    numbers = [
        record.fields["policy_number"].printed
        for record in records.values()
        if record.id not in paired
        and record.fields["policy_number"].printed is not None
    ]

    assert len(numbers) == len(set(numbers))


def test_every_field_about_a_person_is_labelled(
    records: dict[str, SourceRecord],
) -> None:
    """The redaction eval looks for the labelled values and no others."""
    expected = {
        "policyholder_name": PiiType.NAME,
        "property_street": PiiType.ADDRESS,
        "property_city": PiiType.ADDRESS,
        "property_state": PiiType.ADDRESS,
        "property_zip": PiiType.ADDRESS,
        "phone": PiiType.PHONE,
        "email": PiiType.EMAIL,
        "policy_number": PiiType.NFIP_POLICY_NUMBER,
    }

    for record in records.values():
        labels = {
            p: field.pii for p, field in record.fields.items() if field.pii is not None
        }
        assert labels == expected, record.id


def test_contact_details_belong_to_nobody(records: dict[str, SourceRecord]) -> None:
    """555-01xx numbers and example.com addresses are reserved for fiction."""
    for record in records.values():
        assert "555-01" in (record.fields["phone"].printed or "")
        email = record.fields["email"].printed or ""
        assert email.rpartition("@")[2] in {"example.com", "example.org", "example.net"}


def test_every_case_follows_an_nfip_record(records: dict[str, SourceRecord]) -> None:
    """Amounts, dates and places come from real losses, in every kind of Region."""
    anchors = {anchor.id: anchor for anchor in Anchors.load(GOLDEN).anchors}

    for record in records.values():
        assert record.nfip_anchor_id in anchors
    states = {anchor.state for anchor in anchors.values()}
    assert {"DC", "PR"} <= states
    assert "UN" not in states
