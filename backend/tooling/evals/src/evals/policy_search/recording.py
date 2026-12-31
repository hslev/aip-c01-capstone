"""What a run of the Policy search suite keeps, to score it offline.

A run is a folder: ``run.json``, ``searches.json``, and what the judge left:
``judge-job.json`` once a job was started, and its answer in ``judge-output.jsonl``.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict

if TYPE_CHECKING:
    from pathlib import Path

SUITE = "policy-search"


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class FoundPassage(_Model):
    """One passage as the search gave it."""

    id: str
    topic: str
    clause_ids: tuple[str, ...]
    text: str


class SearchResult(_Model):
    """What came back for one question."""

    # The search's own error category. Nothing else counts then.
    failed: str | None = None
    # Best first.
    passages: tuple[FoundPassage, ...] = ()
    waited_ms: int = 0


class SearchRunInfo(_Model):
    """Which run it was, and on which questions."""

    suite: Literal["policy-search"] = SUITE
    run_id: str
    started_at: datetime
    questions_sha256: str


class Searches(_Model):
    """Every question's result, by its id."""

    results: dict[str, SearchResult]


class JudgeJob(_Model):
    """A started evaluation job, so that a later ``score`` can fetch its result."""

    # Only the last part of its ARN: CI publishes this folder, and the ARN names the
    # account.
    id: str
    environment: str


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordedSearchRun:
    """A run as its folder holds it."""

    info: SearchRunInfo
    results: dict[str, SearchResult]
    job: JudgeJob | None
    # As Bedrock wrote it, or None while there is none.
    judged: str | None


def is_search_run(folder: Path) -> bool:
    """Whether the folder is of this suite, and not of another."""
    content = folder / "run.json"
    return content.is_file() and f'"{SUITE}"' in content.read_text()


def record_searches(
    folder: Path, info: SearchRunInfo, results: dict[str, SearchResult]
) -> None:
    """Make the folder, and keep what was found."""
    folder.mkdir(parents=True)
    _write(folder / "run.json", info)
    _write(folder / "searches.json", Searches(results=results))


def record_job(folder: Path, job: JudgeJob) -> None:
    """Keep where the judge's result will be, before waiting for it."""
    _write(folder / "judge-job.json", job)


def record_judged(folder: Path, output: str) -> None:
    """Keep the judge's result."""
    (folder / "judge-output.jsonl").write_text(output)


def load_search_run(folder: Path) -> RecordedSearchRun:
    """Read a recorded run."""
    job, judged = folder / "judge-job.json", folder / "judge-output.jsonl"
    return RecordedSearchRun(
        info=SearchRunInfo.model_validate_json((folder / "run.json").read_bytes()),
        results=Searches.model_validate_json(
            (folder / "searches.json").read_bytes()
        ).results,
        job=JudgeJob.model_validate_json(job.read_bytes()) if job.is_file() else None,
        judged=judged.read_text() if judged.is_file() else None,
    )


def _write(path: Path, model: BaseModel) -> None:
    path.write_text(model.model_dump_json(indent=2) + "\n")
