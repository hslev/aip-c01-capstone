"""What a Score says of the fields the Adjuster is pointed to."""

from evals.comparison import Outcome
from evals.score import score_run

from .recorded_run import GOLDEN, perfect_run, with_field


def test_a_wrong_field_is_flagged_by_low_confidence_or_by_being_blank() -> None:
    """The two signals that tune the 80 % threshold, as #104 defines them."""
    run = perfect_run(
        instead={
            "pol-001": with_field("pol-001", "phone", None),
            "pol-002": with_field("pol-002", "phone", "2395550199", confidence=0.79),
            "pol-003": with_field("pol-003", "phone", "2395550199", confidence=0.8),
        }
    )

    recall = score_run(GOLDEN, run).flag_recall

    assert (recall.right, recall.total) == (2, 3)


def test_only_a_value_that_was_read_rightly_can_be_a_false_flag() -> None:
    """Blank on paper too, or without a confidence: neither says anything of 80 %."""
    case = next(c for c in GOLDEN.cases if c.id == "pol-001")
    phone = case.record.fields["phone"].value
    run = perfect_run(
        instead={"pol-001": with_field("pol-001", "phone", phone, confidence=0.5)}
    )

    score = score_run(GOLDEN, run)

    outcomes = [o for scored in score.cases for o in scored.fields.values()]
    assert score.false_flags.right == 1
    assert score.false_flags.total == outcomes.count(Outcome.CORRECT)
