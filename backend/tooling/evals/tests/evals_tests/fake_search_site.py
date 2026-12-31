"""The deployed Policy search in memory: it finds every clause a question needs."""

import json
from typing import TYPE_CHECKING

from evals.collect import SiteError
from evals.policy_search.questions import load_questions
from evals.policy_search.recording import FoundPassage, JudgeJob, SearchResult

if TYPE_CHECKING:
    from collections.abc import Iterable

    from evals.policy_search.questions import PolicyQuestion

QUESTIONS = load_questions()


def passage(*clause_ids: str) -> FoundPassage:
    """A passage with these clauses."""
    return FoundPassage(
        id=f"passage-{clause_ids[0]}",
        topic="exclusions",
        clause_ids=clause_ids,
        text=f"the text of {clause_ids[0]}",
    )


def everything_needed(question: PolicyQuestion) -> SearchResult:
    """One passage for each clause the question needs, by its first alternative."""
    needed = [alternatives[0] for alternatives in question.clauses.required]
    return SearchResult(passages=tuple(passage(clause) for clause in needed))


NOTHING_USEFUL = SearchResult(passages=(passage("I.A"),))


def judge_output(relevance: float, coverage: float) -> str:
    """Two lines as a job might write them: AWS doesn't document the real ones."""
    line = {
        "conversationTurns": [
            {
                "results": [
                    {"metricName": "Builtin.ContextRelevance", "result": relevance},
                    {"metricName": "Builtin.ContextCoverage", "result": coverage},
                ]
            }
        ]
    }
    return 2 * (json.dumps(line) + "\n")


class FakeSearchSite:
    """Answers as told, and remembers what it was asked."""

    def __init__(self) -> None:
        """Every clause is found, and the judge is done at once."""
        # By question id: every result in turn, the last one ever after.
        self.instead: dict[str, list[SearchResult]] = {}
        # None is a judge that still works.
        self.judge_says: list[str | SiteError | None] = [judge_output(0.8, 0.9)]
        self.cannot_judge = False
        self.events: list[str] = []
        self.judged_lines = ""

    def search(self, questions: Iterable[str]) -> tuple[SearchResult, ...]:
        """Look each question up by its text."""
        asked = list(questions)
        self.events.append(f"search {len(asked)}")
        by_text = {question.question: question for question in QUESTIONS.questions}
        return tuple(self._result(by_text[text]) for text in asked)

    def start_judge(self, run_id: str, lines: str) -> JudgeJob:
        """Take the passages."""
        assert run_id
        self.events.append("start judge")
        if self.cannot_judge:
            message = "the judge couldn't be started: AccessDeniedException"
            raise SiteError(message)
        self.judged_lines = lines
        return JudgeJob(id="abc123def456", environment="dev")

    def judged(self, run_id: str, job: JudgeJob) -> str | None:
        """The next answer, and the last one ever after."""
        assert run_id
        assert job.id == "abc123def456"
        self.events.append("ask judge")
        says = self.judge_says[0]
        if len(self.judge_says) > 1:
            self.judge_says.pop(0)
        if isinstance(says, SiteError):
            raise says
        return says

    def stop_judge(self, job: JudgeJob) -> None:
        """Remember it."""
        self.events.append(f"stop {job.id}")

    def _result(self, question: PolicyQuestion) -> SearchResult:
        results = self.instead.get(question.id)
        if results is None:
            return everything_needed(question)
        return results.pop(0) if len(results) > 1 else results[0]
