"""The Golden Set's Policy questions, each with the clauses that a search must find."""

import hashlib
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

SETTLEMENT = Path(__file__).parents[3] / "golden/settlement"


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class NeededClauses(_Model):
    """What an answer needs."""

    # Each entry has to be found; any clause of an entry will do for it.
    required: tuple[tuple[str, ...], ...] = Field(min_length=1)


class PolicyQuestion(_Model):
    """One question in the words of a search, and its answer from the Policy."""

    id: str
    question: str
    # For the judge, which compares it with what was found.
    answer: str
    clauses: NeededClauses


class _QuestionFile(_Model):
    questions: tuple[PolicyQuestion, ...]


class _Manifest(BaseModel):
    # The folder's manifest also lists what other suites use.
    model_config = ConfigDict(frozen=True, extra="ignore")

    policy_questions: str


@dataclass(frozen=True, slots=True, kw_only=True)
class QuestionSet:
    """Every question, in the order of the file."""

    # Two scores can be compared only if this is the same. Of the questions alone, so
    # that another suite's new case doesn't cost a new Baseline here.
    questions_sha256: str
    questions: tuple[PolicyQuestion, ...]


def load_questions(folder: Path = SETTLEMENT) -> QuestionSet:
    """Read the questions that the folder's manifest names."""
    manifest = _Manifest.model_validate_json((folder / "manifest.json").read_bytes())
    content = (folder / manifest.policy_questions).read_bytes()
    return QuestionSet(
        questions_sha256=hashlib.sha256(content).hexdigest(),
        questions=_QuestionFile.model_validate_json(content).questions,
    )
