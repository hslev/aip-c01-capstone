"""What an Eval Run keeps of the deployed system's answers, to score them offline.

A run is a folder: ``run.json``, and one file per case that finished or gave up.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict

from contracts.claims_handling.api import ClaimDetail, ClaimState, ProblemError

if TYPE_CHECKING:
    from pathlib import Path


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Submission(_Model):
    """How the API answered the Review."""

    status: int
    # The Claim's new state; None when the Review was refused.
    state: ClaimState | None = None
    # What a 422 names.
    errors: tuple[ProblemError, ...] = ()


class CaseRecording(_Model):
    """Everything one case is scored on."""

    case_id: str
    # Why it never got to the end, timed out included. Nothing else counts then.
    unfinished: str | None = None
    # As it was in Awaiting Review, without the link to the document.
    detail: ClaimDetail | None = None
    submission: Submission | None = None
    # The Redacted Copy's text, or None when there is none.
    redacted_copy: str | None = None


class RunInfo(_Model):
    """Which run it was, and on what."""

    run_id: str
    started_at: datetime
    manifest_sha256: str
    case_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordedRun:
    """A run as its folder holds it."""

    info: RunInfo
    cases: dict[str, CaseRecording]


def start_recording(folder: Path, info: RunInfo) -> None:
    """Make the folder, before the first case starts."""
    folder.mkdir(parents=True)
    _write(folder / "run.json", info)


def record_case(folder: Path, recording: CaseRecording) -> None:
    """Keep one case."""
    _write(folder / f"{recording.case_id}.json", recording)


def load_run(folder: Path) -> RecordedRun:
    """Read a recorded run. A case without a file counts as unfinished."""
    info = RunInfo.model_validate_json((folder / "run.json").read_bytes())
    return RecordedRun(
        info=info, cases={case_id: _load(folder, case_id) for case_id in info.case_ids}
    )


def _load(folder: Path, case_id: str) -> CaseRecording:
    path = folder / f"{case_id}.json"
    if not path.is_file():
        return CaseRecording(case_id=case_id, unfinished="the run ended before it did")
    return CaseRecording.model_validate_json(path.read_bytes())


def _write(path: Path, model: BaseModel) -> None:
    path.write_text(model.model_dump_json(indent=2) + "\n")
