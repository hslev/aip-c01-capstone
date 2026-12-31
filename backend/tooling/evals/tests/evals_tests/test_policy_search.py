"""The Policy search suite: its command, its gate, and a judge that never gates."""

import json
from dataclasses import replace
from typing import TYPE_CHECKING, override

import pytest

from evals import cli
from evals.collect import RefusedError, SiteError
from evals.policy_search.command import PolicySearchSuite
from evals.policy_search.recording import SearchResult

from .fake_search_site import (
    NOTHING_USEFUL,
    QUESTIONS,
    FakeSearchSite,
    judge_output,
    passage,
)
from .fake_site import FakeTimer

if TYPE_CHECKING:
    from pathlib import Path

PASSED, FAILED, NOT_RUN = 0, 1, 2
_IDS = [question.id for question in QUESTIONS.questions]


class _Command:
    """`evals`, on a search in memory and folders of its own."""

    def __init__(self, folder: Path) -> None:
        self.site = FakeSearchSite()
        self.timer = FakeTimer()
        self.runs = folder / "runs"
        self.baseline = folder / "policy-search-baseline.json"

    def __call__(self, *argv: str) -> int:
        setup = cli.Setup(
            search_site=lambda _: self.site,
            timer=self.timer,
            runs=self.runs,
            search_baseline=self.baseline,
        )
        return cli.main([*argv], setup)

    def run(self, *flags: str) -> int:
        # A run's folder is named by the second it started in.
        self.runs = self.runs.with_name(f"{self.runs.name}+")
        self.site.events.clear()
        return self("run", "policy-search", *flags)

    @property
    def folder(self) -> Path:
        (folder,) = self.runs.iterdir()
        return folder

    @property
    def summary(self) -> str:
        return (self.folder / "summary.md").read_text()

    def miss(self, count: int) -> None:
        self.site.instead = {name: [NOTHING_USEFUL] for name in _IDS[:count]}


@pytest.fixture
def new(tmp_path: Path) -> _Command:
    """Nothing recorded, and no Baseline."""
    return _Command(tmp_path)


@pytest.fixture
def evals(new: _Command) -> _Command:
    """With a Baseline in which one question wasn't found."""
    new.miss(1)
    assert new.run("--update-baseline") == PASSED
    new.miss(0)
    return new


def test_without_a_baseline_a_run_is_refused_before_it_costs_anything(
    new: _Command, capsys: pytest.CaptureFixture[str]
) -> None:
    """It must not pass silently, and could only fail."""
    assert new.run() == NOT_RUN

    said = capsys.readouterr()
    assert "the Policy search has no Baseline yet" in said.err
    assert "--update-baseline" in said.err
    assert new.site.events == []


def test_a_recorded_run_without_a_baseline_fails_and_says_why(
    evals: _Command,
) -> None:
    """However well it did."""
    evals.run()
    evals.baseline.unlink()

    assert evals("score", str(evals.folder)) == FAILED
    assert "compared with nothing: the Policy search has no Baseline" in evals.summary


@pytest.mark.parametrize(("missed", "code"), [(0, PASSED), (2, PASSED), (3, FAILED)])
def test_a_run_may_find_one_question_fewer_than_the_baseline(
    evals: _Command, missed: int, code: int
) -> None:
    """The Baseline missed one."""
    evals.miss(missed)

    assert evals.run() == code


def test_a_run_has_to_pass_against_the_old_baseline_to_replace_it(
    evals: _Command,
) -> None:
    """Else a worse search could wave itself through."""
    before = evals.baseline.read_bytes()
    evals.miss(3)
    assert evals.run("--update-baseline") == FAILED
    assert evals.baseline.read_bytes() == before

    evals.miss(2)
    assert evals.run("--update-baseline") == PASSED
    assert json.loads(evals.baseline.read_bytes())["not_found"] == _IDS[:2]


def test_other_questions_need_a_new_baseline(
    evals: _Command, capsys: pytest.CaptureFixture[str]
) -> None:
    """Which is then compared with nothing."""
    old = json.loads(evals.baseline.read_bytes()) | {"questions_sha256": "other"}
    evals.baseline.write_text(json.dumps(old))

    assert evals.run() == NOT_RUN
    assert "scored on other Policy questions" in capsys.readouterr().err

    evals.miss(5)
    assert evals.run("--update-baseline") == PASSED
    assert "Compared with nothing" in evals.summary


def test_every_clause_has_to_be_among_the_first_five_passages(
    evals: _Command,
) -> None:
    """The agent sees no more of them."""
    question = QUESTIONS.questions[0]
    wanted = passage(question.clauses.required[0][0])
    others = [passage(f"I.{letter}") for letter in "ABCDE"]
    fifth = SearchResult(passages=(*others[:4], wanted))
    sixth = SearchResult(passages=(*others, wanted))

    evals.site.instead = {question.id: [fifth]}
    evals.run()
    assert "25 of 25 Policy questions" in evals.summary

    evals.site.instead = {question.id: [sixth]}
    evals.run()
    assert "24 of 25 Policy questions" in evals.summary


def test_a_question_that_needs_two_clauses_needs_both(evals: _Command) -> None:
    """Any alternative of each will do."""
    question = next(q for q in QUESTIONS.questions if len(q.clauses.required) > 1)
    first, second = question.clauses.required

    evals.site.instead = {
        question.id: [SearchResult(passages=(passage(first[-1]), passage(second[-1])))]
    }
    evals.run()
    assert "25 of 25" in evals.summary

    evals.site.instead = {question.id: [SearchResult(passages=(passage(first[0]),))]}
    evals.run()
    assert "24 of 25" in evals.summary
    assert " or ".join(second) in evals.summary


def test_a_sleeping_database_is_asked_once_more(evals: _Command) -> None:
    """Aurora pauses, and its waking says nothing about the search."""
    asleep = SearchResult(failed="Unavailable")
    fine = SearchResult(
        passages=(passage(QUESTIONS.questions[0].clauses.required[0][0]),)
    )
    evals.site.instead = {_IDS[0]: [asleep, fine]}

    assert evals.run() == PASSED
    assert evals.site.events[:2] == ["search 25", "search 1"]


def test_a_search_that_failed_fails_the_run(evals: _Command) -> None:
    """Not found and not asked are different things."""
    evals.site.instead = {_IDS[0]: [SearchResult(failed="UpstreamFailed")]}

    assert evals.run() == FAILED
    assert f"{_IDS[0]}: the search failed: UpstreamFailed" in evals.summary


def test_the_cost_comes_first_and_the_gate_before_the_judge(
    evals: _Command, capsys: pytest.CaptureFixture[str]
) -> None:
    """Time to press Ctrl-C, and no half hour of waiting for the verdict."""
    capsys.readouterr()
    evals.run()

    first, second, third, *_ = capsys.readouterr().out.splitlines()
    assert first.startswith("25 Policy questions, about $0.23")
    assert second == "passed: 25 of 25 questions got every clause they need"
    assert third == "the judge works on it: up to 30 minutes"


def test_the_judge_gets_question_answer_and_passages(evals: _Command) -> None:
    """In the form of a retrieve-only job with our own results."""
    evals.run()

    lines = [json.loads(line) for line in evals.site.judged_lines.splitlines()]
    assert len(lines) == len(_IDS)
    (turn,) = lines[0]["conversationTurns"]
    question = QUESTIONS.questions[0]
    assert turn["prompt"]["content"] == [{"text": question.question}]
    assert turn["referenceResponses"] == [{"content": [{"text": question.answer}]}]
    clause = question.clauses.required[0][0]
    assert turn["output"]["retrievedResults"]["retrievalResults"] == [
        {"content": {"text": f"the text of {clause}"}}
    ]


def test_the_judges_averages_are_reported_and_never_gate(evals: _Command) -> None:
    """The worst scores there are."""
    evals.site.judge_says = [None, None, judge_output(0.0, 0.25)]

    assert evals.run() == PASSED

    assert "| ContextRelevance | 0.00 |" in evals.summary
    assert "| ContextCoverage | 0.25 |" in evals.summary


def test_a_judge_that_fails_changes_no_verdict(evals: _Command) -> None:
    """At its start, or later."""
    evals.site.cannot_judge = True
    assert evals.run() == PASSED
    assert "AccessDeniedException" in evals.summary

    evals.site.cannot_judge = False
    evals.site.judge_says = [SiteError("the judge's job ended as Failed")]
    assert evals.run() == PASSED
    assert "ended as Failed" in evals.summary


def test_a_judges_output_that_cannot_be_read_is_kept_and_said(
    evals: _Command,
) -> None:
    """AWS doesn't document the file."""
    evals.site.judge_says = ['{"something": "else"}\nnot JSON\n']

    assert evals.run() == PASSED

    assert "neither metric" in evals.summary
    assert (evals.folder / "judge-output.jsonl").is_file()


def test_a_late_result_is_fetched_by_score(evals: _Command) -> None:
    """The run gives up after half an hour, and leaves the job going."""
    evals.site.judge_says = [None]
    before = evals.timer.monotonic()
    assert evals.run() == PASSED
    assert evals.timer.monotonic() - before == 30 * 60
    assert "No scores yet" in evals.summary
    assert "stop abc123def456" not in evals.site.events

    evals.site.judge_says = [judge_output(0.5, 0.75)]
    assert evals("score", str(evals.folder)) == PASSED
    assert "| ContextRelevance | 0.50 |" in evals.summary

    evals.site.events.clear()
    assert evals("score", str(evals.folder)) == PASSED
    assert "| ContextRelevance | 0.50 |" in evals.summary
    assert evals.site.events == []


def test_an_interrupted_wait_stops_the_judge_and_keeps_the_verdict(
    evals: _Command,
) -> None:
    """Nobody will read what it costs from then on."""

    class _Interrupted(FakeTimer):
        @override
        def sleep(self, seconds: float, /) -> None:
            raise KeyboardInterrupt

    evals.timer = _Interrupted()
    evals.site.judge_says = [None]

    with pytest.raises(KeyboardInterrupt):
        evals.run()

    assert evals.site.events[-1] == "stop abc123def456"
    assert "passed" in evals.summary


def test_the_suite_takes_no_max_cases(evals: _Command) -> None:
    """Fewer questions couldn't be compared."""
    assert evals.run("--max-cases", "3") == NOT_RUN
    assert evals.site.events == []


@pytest.mark.parametrize(("count", "is_refused"), [(40, False), (41, True)])
def test_more_than_40_questions_are_refused(
    new: _Command, count: int, *, is_refused: bool
) -> None:
    """Even for a new Baseline."""
    many = replace(
        QUESTIONS,
        questions=tuple(
            QUESTIONS.questions[0].model_copy(update={"id": f"policy-{n:02}"})
            for n in range(count)
        ),
    )
    suite = PolicySearchSuite(
        site=lambda _: new.site,
        timer=new.timer,
        tell=lambda _: None,
        runs=new.runs,
        baseline=new.baseline,
        questions=many,
    )

    if is_refused:
        with pytest.raises(RefusedError):
            suite.run("dev", is_new_baseline=True)
        assert new.site.events == []
    else:
        assert suite.run("dev", is_new_baseline=True)
