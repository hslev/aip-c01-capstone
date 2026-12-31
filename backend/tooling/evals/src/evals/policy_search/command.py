"""One run of the Policy search suite, and scoring a recorded one."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from evals.collect import RefusedError, SiteError
from evals.policy_search.gate import (
    judge,
    load_baseline,
    save_baseline,
    why_not_comparable,
)
from evals.policy_search.judging import judge_input
from evals.policy_search.questions import load_questions
from evals.policy_search.recording import (
    SearchRunInfo,
    load_search_run,
    record_job,
    record_judged,
    record_searches,
)
from evals.policy_search.report import report
from evals.policy_search.score import score_searches

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from evals.collect import Timer
    from evals.gate import Verdict
    from evals.policy_search.deployed import SearchSite
    from evals.policy_search.questions import QuestionSet
    from evals.policy_search.recording import SearchResult

# However many questions there are, no run may cost more than this many.
CEILING = 40
# Dollars for one question: the reranker, and Nova Pro's two metrics at about 2,500
# tokens in and 500 out each (#164).
_SEARCH = 0.002
_JUDGE = 0.0072
# The search's own word for a database that is still waking up.
_WORTH_A_RETRY = "Unavailable"
_JUDGE_S = 1800
_POLL_S = 30


@dataclass(frozen=True, slots=True, kw_only=True)
class PolicySearchSuite:
    """The suite, on one site and with one Baseline."""

    # Called after the cost was printed, as the first thing to ask AWS.
    site: Callable[[str], SearchSite]
    timer: Timer
    tell: Callable[[str], None]
    runs: Path
    baseline: Path
    questions: QuestionSet = field(default_factory=load_questions)

    def run(self, environment: str, *, is_new_baseline: bool) -> bool:
        """Search, decide, and only then wait for the judge.

        Returns:
            Whether the run passed. The judge has no say in it.

        Raises:
            RefusedError: there are too many questions, or nothing to compare with.
            SiteError: nothing could be searched.
        """
        self._refuse_what_is_useless(is_new_baseline=is_new_baseline)
        count = len(self.questions.questions)
        self.tell(
            f"{count} Policy questions, about ${count * (_SEARCH + _JUDGE):.2f}"
            f" (${_SEARCH} each for the reranker and ${_JUDGE} for the judge)"
        )
        started_at = datetime.now(UTC)
        run_id = f"{started_at:%Y%m%dT%H%M%SZ}-policy-search"
        folder = self.runs / run_id
        site = self.site(environment)
        results = self._search(site)
        info = SearchRunInfo(
            run_id=run_id,
            started_at=started_at,
            questions_sha256=self.questions.questions_sha256,
        )
        record_searches(folder, info, results)
        verdict = self._decide(folder, is_new_baseline=is_new_baseline)
        # Whoever stops the run while it waits still has its summary.
        self._write(folder, verdict, _late(folder))
        note = self._wait_for_judge(site, folder, run_id, results)
        self._show(folder, verdict, note)
        return verdict.is_passed

    def score(self, folder: Path, *, is_new_baseline: bool) -> bool:
        """Score a recorded run again; asks AWS only for a judge's late result."""
        verdict = self._decide(folder, is_new_baseline=is_new_baseline)
        self._show(folder, verdict, self._fetch_late_result(folder))
        return verdict.is_passed

    def _refuse_what_is_useless(self, *, is_new_baseline: bool) -> None:
        count = len(self.questions.questions)
        if count > CEILING:
            message = f"{count} questions are above the ceiling of {CEILING} a run"
            raise RefusedError(message)
        if is_new_baseline:
            return
        obstacle = why_not_comparable(
            load_baseline(self.baseline), self.questions.questions_sha256
        )
        if obstacle is not None:
            message = f"a run would fail, because {obstacle}"
            raise RefusedError(message)

    def _search(self, site: SearchSite) -> dict[str, SearchResult]:
        texts = {
            question.id: question.question for question in self.questions.questions
        }
        results = dict(zip(texts, site.search(texts.values()), strict=True))
        again = [
            question_id
            for question_id, result in results.items()
            if result.failed == _WORTH_A_RETRY
        ]
        if again:
            self.tell(f"{len(again)} searches found the database asleep: once more")
            found = site.search(texts[question_id] for question_id in again)
            results |= dict(zip(again, found, strict=True))
        return results

    def _decide(self, folder: Path, *, is_new_baseline: bool) -> Verdict:
        score = score_searches(self.questions, load_search_run(folder))
        verdict = judge(
            score, load_baseline(self.baseline), is_new_baseline=is_new_baseline
        )
        self.tell(
            f"{'passed' if verdict.is_passed else 'FAILED'}: {score.found} of"
            f" {score.total} questions got every clause they need"
        )
        if verdict.is_passed and is_new_baseline:
            save_baseline(score, self.baseline)
            self.tell(
                f"{self.baseline} is written: commit it in a pull request of its own"
            )
        return verdict

    def _show(self, folder: Path, verdict: Verdict, judge_note: str) -> None:
        summary = self._write(folder, verdict, judge_note)
        self.tell(f"\n{summary}\nThe recordings and the score are in {folder}")

    def _write(self, folder: Path, verdict: Verdict, judge_note: str) -> str:
        score = score_searches(self.questions, load_search_run(folder))
        summary = report(score, verdict, judge_note=judge_note)
        (folder / "score.json").write_text(score.model_dump_json(indent=2) + "\n")
        (folder / "summary.md").write_text(summary)
        return summary

    def _wait_for_judge(
        self,
        site: SearchSite,
        folder: Path,
        run_id: str,
        results: dict[str, SearchResult],
    ) -> str:
        """Returns what to say if there is no score."""
        lines = judge_input(self.questions.questions, results)
        if not lines:
            return "Nothing was found, so there was nothing to judge."
        try:
            job = site.start_judge(run_id, lines)
        except SiteError as error:
            return f"No scores: {error}."
        record_job(folder, job)
        self.tell(f"the judge works on it: up to {_JUDGE_S // 60} minutes")
        until = self.timer.monotonic() + _JUDGE_S
        try:
            while (output := site.judged(run_id, job)) is None:
                if self.timer.monotonic() >= until:
                    return _late(folder)
                self.timer.sleep(_POLL_S)
        except SiteError as error:
            return f"No scores: {error}."
        except KeyboardInterrupt:
            site.stop_judge(job)
            raise
        record_judged(folder, output)
        return _UNREADABLE

    def _fetch_late_result(self, folder: Path) -> str:
        run = load_search_run(folder)
        if run.judged is not None:
            return _UNREADABLE
        if run.job is None:
            return "No scores: the run started no judge."
        try:
            output = self.site(run.job.environment).judged(run.info.run_id, run.job)
        except SiteError as error:
            return f"No scores: {error}."
        if output is None:
            return _late(folder)
        record_judged(folder, output)
        return _UNREADABLE


_UNREADABLE = (
    "No scores: judge-output.jsonl holds neither metric where the scorer looks for it."
)


def _late(folder: Path) -> str:
    return (
        "No scores yet: the judge still works. Fetch them later with"
        f" `mise run //backend/tooling/evals:score runs/{folder.name}`."
    )
