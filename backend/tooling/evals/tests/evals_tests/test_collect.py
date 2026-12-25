"""How an Eval Run goes through its documents, on a site in memory."""

from typing import TYPE_CHECKING, override

import pytest

from evals.collect import Collector, SiteError
from evals.recording import load_run

from .fake_site import FakeSite, FakeTimer
from .recorded_run import GOLDEN, perfect_run

if TYPE_CHECKING:
    from pathlib import Path

    from evals.recording import RecordedRun


def _collect(site: FakeSite, folder: Path) -> RecordedRun:
    cases = GOLDEN.select("smoke")
    Collector(site=site, timer=FakeTimer(), tell=lambda _: None).collect(
        folder,
        perfect_run("smoke").info,
        cases,
        {case.id: b"%PDF of " + case.id.encode() for case in cases},
    )
    return load_run(folder)


def test_what_the_site_answers_is_recorded_without_the_link(tmp_path: Path) -> None:
    """The fake answers as the made-up run does, so both must be the same."""
    recorded = _collect(FakeSite(), tmp_path / "run")

    assert recorded == perfect_run("smoke")


def test_claims_of_earlier_runs_go_first_and_a_duplicate_comes_last(
    tmp_path: Path,
) -> None:
    """Otherwise its Likely Duplicate would be another Claim, or none."""
    site = FakeSite()

    _collect(site, tmp_path / "run")

    assert site.events[0] == "sweep"
    opened = [event for event in site.events if event.startswith("open")]
    assert opened[-1] == "open pol-029"
    assert site.events.index("read pol-017") < site.events.index("open pol-029")


def test_four_documents_are_on_their_way_at_once(tmp_path: Path) -> None:
    """Fewer would never get past the fake's barrier."""
    cases = [case for case in GOLDEN.select("smoke") if case.duplicate_of is None]
    site = FakeSite(at_once=4)
    Collector(site=site, timer=FakeTimer(), tell=lambda _: None).collect(
        tmp_path / "run",
        perfect_run("smoke").info,
        cases,
        {case.id: b"%PDF of " + case.id.encode() for case in cases},
    )

    assert len(site.reviews) == len(cases)


def test_a_document_that_is_never_read_times_out_alone(tmp_path: Path) -> None:
    """A run always ends with a score."""
    recorded = _collect(FakeSite(stuck={"pol-005"}), tmp_path / "run")

    unfinished = {case_id: case.unfinished for case_id, case in recorded.cases.items()}
    assert unfinished == {
        **dict.fromkeys(recorded.cases),
        "pol-005": "timed out after 10 minutes; last: the Claim, which is extracting",
    }


def test_a_run_ends_in_time_to_be_scored_when_nothing_is_ever_read(
    tmp_path: Path,
) -> None:
    """The workflow stops the job after an hour, and then there is no score at all."""
    cases = GOLDEN.select("full")
    site, timer = FakeSite(stuck={case.id for case in cases}), FakeTimer()

    Collector(site=site, timer=timer, tell=lambda _: None).collect(
        tmp_path / "run",
        perfect_run().info,
        cases,
        {case.id: b"%PDF of " + case.id.encode() for case in cases},
    )

    # Four go at once, and FakeTimer adds up what they wait together: when all of them
    # start their last 5 seconds in time, three of those come on top.
    assert timer.monotonic() <= 45 * 60 + 3 * 5
    reasons = [c.unfinished or "" for c in load_run(tmp_path / "run").cases.values()]
    assert len(reasons) == len(cases)
    assert all(reason.startswith("timed out") for reason in reasons)
    # What the run has no time for isn't started, let alone paid for.
    opened = [event for event in site.events if event.startswith("open")]
    not_started = [r for r in reasons if r.endswith("not started")]
    assert not_started
    assert len(opened) == len(cases) - len(not_started)


def test_a_busy_site_is_asked_again_with_the_same_key(tmp_path: Path) -> None:
    """Aurora takes a while to wake up, and one Claim a document is enough."""
    site = FakeSite()
    site.busy = 3

    recorded = _collect(site, tmp_path / "run")

    assert all(case.unfinished is None for case in recorded.cases.values())
    keys = [f"made-up:{case.id}" for case in GOLDEN.select("smoke")]
    assert set(site.keys) == set(keys)
    assert len(site.keys) == len(keys) + 3


def test_a_review_whose_answer_got_lost_counts_once_it_is_there(
    tmp_path: Path,
) -> None:
    """The second try gets a 409, because the first one did it."""
    site = FakeSite()
    site.is_answer_lost = True

    recorded = _collect(site, tmp_path / "run")

    submission = recorded.cases["pol-017"].submission
    assert submission is not None
    assert (submission.status, submission.state) == (200, "reviewed")


def test_nothing_is_uploaded_when_the_sweep_fails(tmp_path: Path) -> None:
    """The duplicates of an earlier run would spoil the score."""

    class _Unswept(FakeSite):
        @override
        def sweep(self) -> int:
            message = "the sweeper failed"
            raise SiteError(message)

    site = _Unswept()

    with pytest.raises(SiteError, match="the sweeper failed"):
        _collect(site, tmp_path / "run")

    assert site.events == []


def test_a_run_that_was_stopped_is_scored_as_unfinished(tmp_path: Path) -> None:
    """Its missing files must not look like fewer documents."""
    _collect(FakeSite(), tmp_path / "run")
    (tmp_path / "run/pol-021.json").unlink()

    recorded = load_run(tmp_path / "run")

    assert recorded.cases["pol-021"].unfinished == "the run ended before it did"
