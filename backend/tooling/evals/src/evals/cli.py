"""``evals``: run a suite against the deployed system, and score what came back.

``smoke`` and ``full`` send the Golden Set's documents through it. ``policy-search``
asks its Policy questions with this checkout's search code.

Run it as ``mise run //backend/tooling/evals:run`` or ``:score``. A run needs the
applied stacks, the evals user (``mise run //infra:users:evals-adjuster``), the
documents from Git LFS, and credentials of the test-runner role or better. It costs
money; scoring a recorded run is free and needs none of these.
"""

import argparse
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from evals.collect import Collector, RealTimer, RefusedError, SiteError
from evals.deployed import DeployedSite
from evals.gate import (
    BASELINE,
    judge,
    load_baseline,
    save_baseline,
    why_not_comparable,
)
from evals.golden_set import DocumentNotFetchedError, load_golden_set
from evals.policy_search import gate as policy_search_gate
from evals.policy_search.command import PolicySearchSuite
from evals.policy_search.deployed import DeployedSearch
from evals.policy_search.recording import SUITE, is_search_run
from evals.recording import RunInfo, load_run
from evals.report import report
from evals.score import OtherGoldenSetError, score_run

if TYPE_CHECKING:
    from collections.abc import Callable

    from evals.collect import Site, Timer
    from evals.golden_set import GoldenCase, GoldenSet
    from evals.policy_search.deployed import SearchSite

RUNS = Path(__file__).parents[2] / "runs"

_PASSED, _FAILED, _NOT_RUN = 0, 1, 2
# However large the Golden Set gets, no run may cost more than this many documents.
CEILING = 40
# Dollars for one single-page document: Bedrock Data Automation at its dearest, and
# Comprehend for the redaction (#104, #115).
_EXTRACTION = 0.05
_REDACTION = 0.003


@dataclass(frozen=True, slots=True, kw_only=True)
class Setup:
    """What the suites reach, and where they keep things. Tests bring their own."""

    site: Callable[[str], Site] = DeployedSite
    search_site: Callable[[str], SearchSite] = DeployedSearch
    timer: Timer = field(default_factory=RealTimer)
    runs: Path = RUNS
    baseline: Path = BASELINE
    search_baseline: Path = policy_search_gate.BASELINE


def main(argv: list[str] | None = None, setup: Setup | None = None) -> int:
    """Run one command: 0 passed, 1 failed the gate, 2 there is nothing to judge."""
    arguments = _arguments(argv)
    setup = setup or Setup()
    try:
        if _is_policy_search(arguments):
            return _policy_search(setup, arguments)
        golden = load_golden_set()
        if arguments.command == "run":
            folder = _collect(
                arguments.subset,
                golden,
                _choose(arguments, golden, setup.baseline),
                runs=setup.runs,
                # Called after the cost was printed, as the first thing to ask AWS.
                collector=lambda: Collector(
                    site=setup.site(arguments.environment),
                    timer=setup.timer,
                    tell=_tell,
                ),
            )
        else:
            folder = arguments.folder
        return _judge(
            golden, folder, baseline=setup.baseline, is_new=arguments.update_baseline
        )
    except (
        DocumentNotFetchedError,
        FileNotFoundError,
        OtherGoldenSetError,
        RefusedError,
        SiteError,
    ) as error:
        print(error, file=sys.stderr)  # noqa: T201 -- CLI output (expires 2027-12-31)
        return _NOT_RUN


def _arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="evals", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="collect from the deployed system and score")
    run.add_argument("subset", choices=("smoke", "full", SUITE))
    run.add_argument(
        "--max-cases", type=int, help=f"upload only the first ones; at most {CEILING}"
    )
    run.add_argument("--environment", default="dev")
    score = commands.add_parser("score", help="score a recorded run again, offline")
    score.add_argument("folder", type=Path)
    for command in (run, score):
        command.add_argument(
            "--update-baseline",
            action="store_true",
            help="make this full run the Baseline if it passes",
        )
    return parser.parse_args(argv)


def _is_policy_search(arguments: argparse.Namespace) -> bool:
    if arguments.command == "run":
        return bool(arguments.subset == SUITE)
    return is_search_run(arguments.folder)


def _policy_search(setup: Setup, arguments: argparse.Namespace) -> int:
    suite = PolicySearchSuite(
        site=setup.search_site,
        timer=setup.timer,
        tell=_tell,
        runs=setup.runs,
        baseline=setup.search_baseline,
    )
    is_new = arguments.update_baseline
    if arguments.command == "score":
        is_passed = suite.score(arguments.folder, is_new_baseline=is_new)
    elif arguments.max_cases is not None:
        message = f"{SUITE} always asks every question, so it takes no --max-cases"
        raise RefusedError(message)
    else:
        is_passed = suite.run(arguments.environment, is_new_baseline=is_new)
    return _PASSED if is_passed else _FAILED


def _tell(line: str) -> None:
    print(line, flush=True)  # noqa: T201 -- CLI output (expires 2027-12-31)


def _choose(
    arguments: argparse.Namespace, golden: GoldenSet, baseline: Path
) -> tuple[GoldenCase, ...]:
    cases = golden.select(arguments.subset)
    if arguments.max_cases is not None:
        if arguments.max_cases < 1:
            message = "--max-cases has to be at least 1"
            raise RefusedError(message)
        if arguments.max_cases > CEILING:
            message = f"--max-cases is above the ceiling of {CEILING} documents a run"
            raise RefusedError(message)
        cases = cases[: arguments.max_cases]
    if len(cases) > CEILING:
        message = f"{len(cases)} documents are above the ceiling of {CEILING} a run"
        raise RefusedError(message)
    is_full = len(cases) == len(golden.cases)
    if arguments.update_baseline and not is_full:
        message = "only a full run can become the Baseline"
        raise RefusedError(message)
    if is_full and not arguments.update_baseline:
        obstacle = why_not_comparable(load_baseline(baseline), golden.manifest_sha256)
        if obstacle is not None:
            message = f"a full run would fail, because {obstacle}"
            raise RefusedError(message)
    return cases


def _collect(
    subset: str,
    golden: GoldenSet,
    cases: tuple[GoldenCase, ...],
    *,
    runs: Path,
    collector: Callable[[], Collector],
) -> Path:
    documents = {case.id: case.read_document() for case in cases}
    cost = len(cases) * (_EXTRACTION + _REDACTION)
    _tell(
        f"{len(cases)} documents, about ${cost:.2f} (at most ${_EXTRACTION} each for"
        f" Bedrock Data Automation and ${_REDACTION} for Comprehend)"
    )
    started_at = datetime.now(UTC)
    run_id = f"{started_at:%Y%m%dT%H%M%SZ}-{subset}"
    folder = runs / run_id
    info = RunInfo(
        run_id=run_id,
        started_at=started_at,
        manifest_sha256=golden.manifest_sha256,
        case_ids=tuple(case.id for case in cases),
    )
    collector().collect(folder, info, cases, documents)
    return folder


def _judge(golden: GoldenSet, folder: Path, *, baseline: Path, is_new: bool) -> int:
    score = score_run(golden, load_run(folder))
    verdict = judge(score, load_baseline(baseline), is_new_baseline=is_new)
    summary = report(score, verdict)
    (folder / "score.json").write_text(score.model_dump_json(indent=2) + "\n")
    (folder / "summary.md").write_text(summary)
    _tell(f"\n{summary}\nThe recordings and the score are in {folder}")
    if not verdict.is_passed:
        return _FAILED
    if is_new:
        save_baseline(score, baseline)
        _tell(f"{baseline} is written: commit it in a pull request of its own")
    return _PASSED
