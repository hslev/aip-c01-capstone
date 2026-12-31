"""The command a developer or the workflow starts."""

import json
from typing import TYPE_CHECKING

import pytest

from evals import cli
from evals.gate import load_baseline
from evals.golden_set import GoldenCase
from evals.recording import load_run

from .fake_site import FakeSite, FakeTimer
from .recorded_run import GOLDEN

if TYPE_CHECKING:
    from pathlib import Path


NOT_RUN = 2


@pytest.fixture
def _documents(monkeypatch: pytest.MonkeyPatch) -> None:
    """CI's checkout has only pointers."""
    monkeypatch.setattr(
        GoldenCase, "read_document", lambda case: b"%PDF of " + case.id.encode()
    )


class _Command:
    """`evals`, on a site in memory and folders of its own."""

    def __init__(self, folder: Path) -> None:
        self.site = FakeSite()
        self.runs = folder / "runs"
        self.baseline = folder / "baseline.json"

    def __call__(self, *argv: str) -> int:
        self.site = FakeSite()
        return cli.main(
            [*argv],
            cli.Setup(
                site=lambda _: self.site,
                timer=FakeTimer(),
                runs=self.runs,
                baseline=self.baseline,
            ),
        )

    def recorded(self) -> list[Path]:
        return sorted(self.runs.iterdir()) if self.runs.exists() else []


@pytest.fixture
def evals(tmp_path: Path, _documents: None) -> _Command:
    """Nothing recorded, and no Baseline."""
    return _Command(tmp_path)


def test_the_cost_is_printed_before_anything_is_touched(
    evals: _Command, capsys: pytest.CaptureFixture[str]
) -> None:
    """Time to press Ctrl-C."""
    assert evals("run", "smoke") == 0

    first, second, *_ = capsys.readouterr().out.splitlines()
    assert first.startswith("9 documents, about $0.48")
    assert second == "removed 3 Claims of earlier runs"


def test_a_run_leaves_its_recordings_score_and_summary(evals: _Command) -> None:
    """All of it is one folder, which CI keeps."""
    evals("run", "smoke")

    (folder,) = evals.recorded()
    assert set(load_run(folder).cases) == {c.id for c in GOLDEN.select("smoke")}
    assert json.loads((folder / "score.json").read_bytes())["overall"] == {
        "right": 168,
        "total": 168,
        "accuracy": 1.0,
    }
    assert (folder / "summary.md").read_text().startswith("# Eval Run")


def test_a_recorded_run_is_scored_again_offline(evals: _Command) -> None:
    """After a change to the scorer; nothing is asked or paid."""
    evals("run", "smoke")
    (folder,) = evals.recorded()
    before = (folder / "score.json").read_bytes()
    (folder / "score.json").unlink()

    assert evals("score", str(folder)) == 0

    assert (folder / "score.json").read_bytes() == before
    assert evals.site.events == []


def test_a_failed_gate_is_another_exit_code_than_no_run(evals: _Command) -> None:
    """A missing case fails; a missing folder is nothing to judge."""
    evals("run", "smoke")
    (folder,) = evals.recorded()
    (folder / "pol-005.json").unlink()

    assert evals("score", str(folder)) == 1
    assert evals("score", str(folder / "nowhere")) == NOT_RUN


def test_a_full_run_without_a_baseline_is_refused_before_it_costs_anything(
    evals: _Command, capsys: pytest.CaptureFixture[str]
) -> None:
    """It could only fail, so it says how to get the first Baseline."""
    assert evals("run", "full") == NOT_RUN

    assert "there is no Baseline yet" in capsys.readouterr().err
    assert evals.site.events == []


def test_a_passing_full_run_writes_the_baseline_only_when_told_to(
    evals: _Command,
) -> None:
    """And the next one is compared with it."""
    assert evals("run", "full", "--update-baseline") == 0
    written = evals.baseline.read_bytes()
    baseline = load_baseline(evals.baseline)
    assert baseline is not None
    assert baseline.run_id == evals.recorded()[0].name

    # A run's folder is named by the second it started in.
    evals.runs = evals.runs.with_name("later")
    assert evals("run", "full") == 0

    assert evals.baseline.read_bytes() == written


def test_a_failing_full_run_never_becomes_the_baseline(evals: _Command) -> None:
    """A timeout, a leak or a defect missed would be waved through ever after."""
    evals("run", "full", "--update-baseline")
    evals.baseline.unlink()
    (folder,) = evals.recorded()
    (folder / "pol-005.json").unlink()

    assert evals("score", str(folder), "--update-baseline") == 1

    assert not evals.baseline.exists()


@pytest.mark.parametrize(
    "argv",
    [
        ("run", "smoke", "--max-cases", "41"),
        ("run", "smoke", "--max-cases", "0"),
        ("run", "smoke", "--update-baseline"),
        ("run", "full", "--max-cases", "35", "--update-baseline"),
    ],
)
def test_too_many_documents_or_too_few_for_a_baseline_are_refused(
    evals: _Command, argv: tuple[str, ...]
) -> None:
    """Before anything is touched."""
    assert evals(*argv) == NOT_RUN
    assert evals.site.events == []


def test_fewer_documents_make_a_partial_run(evals: _Command) -> None:
    """The first ones, so a duplicate never comes without its first document."""
    assert evals("run", "full", "--max-cases", "3") == 0

    (folder,) = evals.recorded()
    assert list(load_run(folder).cases) == ["pol-001", "pol-002", "pol-003"]
