"""Every rule that fails an Eval Run, on made-up recordings."""

from typing import TYPE_CHECKING

import pytest

from contracts.claims_handling.api import ClaimWarning, ProblemError
from evals.gate import Baseline, judge, load_baseline, save_baseline
from evals.recording import CaseRecording, Submission
from evals.report import report
from evals.score import OtherGoldenSetError, score_run

from .recorded_run import (
    GOLDEN,
    case_of,
    perfect_case,
    perfect_detail,
    perfect_run,
    with_detail,
    with_field,
)

if TYPE_CHECKING:
    from contracts.claims_handling.api import FieldKey
    from evals.golden_set import Subset

# Without the decoy.
_TYPED = [f"pol-{n:03}" for n in (1, 2, 3, *range(5, 13))]


@pytest.fixture(scope="module")
def baseline(tmp_path_factory: pytest.TempPathFactory) -> Baseline:
    """A Baseline from a perfect run: nothing was ever really scored this well."""
    path = tmp_path_factory.mktemp("baseline") / "baseline.json"
    save_baseline(score_run(GOLDEN, perfect_run()), path)
    saved = load_baseline(path)
    assert saved is not None
    return saved


def _failures(
    baseline: Baseline | None, *changed: CaseRecording, subset: Subset = "full"
) -> tuple[str, ...]:
    run = perfect_run(subset, instead={case.case_id: case for case in changed})
    return judge(score_run(GOLDEN, run), baseline, is_new_baseline=False).failures


@pytest.mark.parametrize("subset", ["smoke", "full"])
def test_a_run_in_which_everything_is_right_passes(
    baseline: Baseline, subset: Subset
) -> None:
    """Every defect was noticed, and every Review answered as it should be."""
    score = score_run(GOLDEN, perfect_run(subset))

    assert judge(score, baseline, is_new_baseline=False).failures == ()
    assert score.overall.accuracy == 1.0
    assert score.is_full == (subset == "full")


def _wrong_everywhere(count: int, *, per_field: int) -> list[CaseRecording]:
    """``count`` wrong fields in gated cells, at most ``per_field`` of each field."""
    changed: dict[str, CaseRecording] = {}
    left = count
    keys = [
        key
        for key in case_of("pol-001").record.fields
        if key not in {"net_amount_claimed", "date_of_loss"}
    ]
    for key in keys:
        for case_id in _TYPED[:per_field]:
            if left == 0:
                break
            recording = changed.get(case_id, perfect_case(case_of(case_id)))
            assert recording.detail is not None
            fields = [
                f.model_copy(update={"normalised": None}) if f.field == key else f
                for f in recording.detail.fields
            ]
            detail = recording.detail.model_copy(update={"fields": fields})
            changed[case_id] = recording.model_copy(update={"detail": detail})
            left -= 1
    assert left == 0
    return list(changed.values())


def test_accuracy_more_than_two_points_below_the_baseline_fails(
    baseline: Baseline,
) -> None:
    """31 gated documents have 651 fields: 13 are 1.997 points, 14 are 2.15."""
    assert (baseline.gated.right, baseline.gated.total) == (651, 651)

    assert _failures(baseline, *_wrong_everywhere(13, per_field=2)) == ()
    (failure,) = _failures(baseline, *_wrong_everywhere(14, per_field=2))
    assert "more than 2 points below" in failure


def test_a_field_more_than_two_cases_below_the_baseline_fails(
    baseline: Baseline,
) -> None:
    """Three e-mail addresses hardly move the accuracy of everything."""
    key: FieldKey = "email"
    wrong = [with_field(case_id, key, "x@example.com") for case_id in _TYPED[:3]]

    assert _failures(baseline, *wrong[:2]) == ()
    (failure,) = _failures(baseline, *wrong)
    assert failure.startswith("email is right in 28 of 31 gated cases")


def test_handwriting_under_heavy_noise_never_fails_on_accuracy(
    baseline: Baseline,
) -> None:
    """It is reported: people can hardly read these four either."""
    cases = [case.id for case in GOLDEN.cases if not case.is_gated]
    wrong = [with_field(case_id, "email", None) for case_id in cases]
    score = score_run(GOLDEN, perfect_run(instead={c.case_id: c for c in wrong}))

    assert judge(score, baseline, is_new_baseline=False).failures == ()
    assert (score.cells["handwritten/heavy"].right, score.overall.right) == (80, 731)


@pytest.mark.parametrize("subset", ["smoke", "full"])
def test_a_personal_detail_left_in_a_redacted_copy_fails(
    baseline: Baseline, subset: Subset
) -> None:
    """The message names the field and never the value."""
    name = case_of("pol-021").record.fields["policyholder_name"].printed
    assert name is not None
    leaking = perfect_case(case_of("pol-021")).model_copy(
        update={"redacted_copy": f"Signed by {name.upper()}"}
    )

    failures = _failures(baseline, leaking, subset=subset)

    assert failures == ("pol-021: the redacted copy shows policyholder_name",)


def test_a_missing_redacted_copy_fails_unless_the_claim_says_why(
    baseline: Baseline,
) -> None:
    """Nobody would notice that nothing was checked."""
    missing = perfect_case(case_of("pol-021")).model_copy(
        update={"redacted_copy": None}
    )
    explained = with_detail("pol-021", redaction_failed=True).model_copy(
        update={"redacted_copy": None}
    )

    assert _failures(baseline, missing) == (
        "pol-021: there is no redacted copy, and nothing says why",
    )
    assert _failures(baseline, explained) == ()


_NET_MISMATCH = ClaimWarning(check="net_amount_mismatch", fields=[])


@pytest.mark.parametrize(
    ("recording", "reason"),
    [
        (with_field("pol-009", "net_amount_claimed", "1.00"), "is spurious"),
        (with_field("pol-008", "date_of_loss", None), "is missed"),
        (with_field("pol-013", "coverage_b.amount_claimed", "18481.67"), "spurious"),
        (with_field("pol-025", "signature_present", "true"), "signature"),
        (with_detail("pol-005", warnings=[]), "not exactly net_amount_mismatch"),
        (with_detail("pol-014", warnings=[]), "not exactly signed_before_loss"),
        (with_detail("pol-025", warnings=[]), "not exactly unsigned"),
        (
            with_detail("pol-018", warnings=[_NET_MISMATCH]),
            "not exactly claimed_above_coverage",
        ),
        (with_detail("pol-004", extraction_failure=None), "the decoy's"),
        (with_detail("pol-029", likely_duplicate=None), "Likely Duplicate of pol-017"),
        (
            with_detail(
                "pol-036",
                likely_duplicate=perfect_detail(case_of("pol-029")).likely_duplicate,
            ),
            "Likely Duplicate of pol-002",
        ),
        (
            with_detail(
                "pol-001",
                likely_duplicate=perfect_detail(case_of("pol-029")).likely_duplicate,
            ),
            "but isn't one",
        ),
        (
            with_detail("pol-001", fields=[], extraction_failure="failed"),
            "no field was read",
        ),
    ],
)
def test_a_defect_that_is_handled_wrongly_fails(
    baseline: Baseline, recording: CaseRecording, reason: str
) -> None:
    """One document is enough, whatever else fails with it."""
    failures = _failures(baseline, recording)

    (failure,) = [failure for failure in failures if reason in failure]
    assert failure.startswith(f"{recording.case_id}: ")


@pytest.mark.parametrize(
    ("case_id", "submission"),
    [
        ("pol-001", Submission(status=422)),
        ("pol-001", Submission(status=200, state="awaiting_review")),
        ("pol-009", Submission(status=200, state="reviewed")),
        (
            "pol-009",
            Submission(
                status=422,
                errors=tuple(
                    ProblemError(path=f"/fields/{field}", code="required")
                    for field in ("net_amount_claimed", "policy_number")
                ),
            ),
        ),
        ("pol-004", Submission(status=422)),
    ],
)
def test_a_review_answered_otherwise_fails(
    baseline: Baseline, case_id: str, submission: Submission
) -> None:
    """A 422 has to name exactly the fields the document doesn't give."""
    answered = perfect_case(case_of(case_id)).model_copy(
        update={"submission": submission}
    )

    (failure,) = _failures(baseline, answered)

    assert failure.startswith(f"{case_id}: the Review got {submission.status}")


def test_a_case_that_never_finished_fails(baseline: Baseline) -> None:
    """It doesn't count as wrongly read as well."""
    unfinished = CaseRecording(case_id="pol-001", unfinished="timed out")

    assert _failures(baseline, unfinished) == ("pol-001: didn't finish: timed out",)


def test_more_false_warnings_than_the_baseline_fail(baseline: Baseline) -> None:
    """Only those on clean documents, and only when there are more."""
    warned = with_detail("pol-001", warnings=[_NET_MISMATCH])
    used_to_it = baseline.model_copy(update={"false_warnings": 1})

    (failure,) = _failures(baseline, warned)

    assert failure.startswith("1 false warnings on clean documents")
    assert _failures(used_to_it, warned) == ()


@pytest.mark.parametrize(
    ("has_baseline", "reason"),
    [(False, "there is no Baseline yet"), (True, "another Golden Set")],
)
def test_a_full_run_that_cannot_be_compared_fails_and_says_what_to_do(
    baseline: Baseline, *, has_baseline: bool, reason: str
) -> None:
    """A pass would look as if quality had been checked."""
    stale = baseline.model_copy(update={"manifest_sha256": "of other documents"})

    (failure,) = _failures(stale if has_baseline else None)

    assert reason in failure
    assert "--update-baseline" in failure


def test_a_smoke_run_needs_no_baseline_and_says_so() -> None:
    """Its rules are absolute, but false warnings can't be compared either."""
    wrong = with_field("pol-017", "email", None)
    run = perfect_run("smoke", instead={"pol-017": wrong})

    verdict = judge(score_run(GOLDEN, run), None, is_new_baseline=False)

    assert verdict.is_passed
    assert "there is no Baseline yet" in verdict.notes[0]


def test_a_new_baseline_is_judged_by_the_absolute_rules_only(
    baseline: Baseline,
) -> None:
    """The first one is whatever it is, but never one that leaks or is partial."""
    far_below = score_run(
        GOLDEN,
        perfect_run(instead={c.case_id: c for c in _wrong_everywhere(40, per_field=5)}),
    )
    timed_out = CaseRecording(case_id="pol-001", unfinished="timed out")
    broken = score_run(GOLDEN, perfect_run(instead={"pol-001": timed_out}))
    smoke = score_run(GOLDEN, perfect_run("smoke"))

    assert judge(far_below, baseline, is_new_baseline=True).is_passed
    assert not judge(broken, None, is_new_baseline=True).is_passed
    assert not judge(smoke, None, is_new_baseline=True).is_passed


def test_recordings_of_another_golden_set_are_not_scored() -> None:
    """They would be compared with the wrong truth."""
    run = perfect_run()
    info = run.info.model_copy(update={"manifest_sha256": "of other documents"})

    with pytest.raises(OtherGoldenSetError):
        score_run(GOLDEN, type(run)(info=info, cases=run.cases))


def test_the_report_says_why_and_gives_accuracy_by_field_and_by_cell(
    baseline: Baseline,
) -> None:
    """And no value from a document, because it is published."""
    wrong = with_field("pol-001", "email", "somebody@example.com", confidence=0.5)
    leaking = perfect_case(case_of("pol-021")).model_copy(
        update={"redacted_copy": case_of("pol-021").record.fields["email"].printed}
    )
    run = perfect_run(instead={"pol-001": wrong, "pol-021": leaking})
    score = score_run(GOLDEN, run)

    text = report(score, judge(score, baseline, is_new_baseline=False))

    assert text.startswith("# Eval Run made-up: FAILED\n")
    assert "- pol-021: the redacted copy shows email" in text
    assert "| all | 734 of 735 | 99.9% |" in text
    assert "| typed/none | 62 of 63 | 98.4% | 62 | 1 | 0 | 0 | 0 |" in text
    assert "| email | 34 of 35 | 97.1% | 34 | 1 | 0 | 0 | 0 |" in text
    assert "| handwritten/heavy (not gated) |" in text
    assert "| read wrongly | 1 of 1 | 100.0% |" in text
    assert "@example.com" not in text + score.model_dump_json()
