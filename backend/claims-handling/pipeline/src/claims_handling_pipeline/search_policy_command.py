"""The Policy search as a command: JSON on stdin, JSON on stdout.

``{"searches": [{"question": ..., "topic": ...}]}`` in, ``{"results": [...]}`` out, in
the same order. A result is what the function would answer, or
``{"failed": <category>}``.

The evals start it as ``python -m claims_handling_pipeline.search_policy_command``, with
the deployed function's role and environment, so they measure this checkout's code
without importing it.
"""

import json
import logging
import sys
from typing import TYPE_CHECKING, TextIO

from claims_handling_pipeline.search_policy import search_policy
from claims_handling_pipeline.task import Handler, build_policy_index

if TYPE_CHECKING:
    from collections.abc import Callable

    from capstone_platform import HandlerRunner
    from claims_handling_pipeline.compose import PolicyIndex


def answer_searches(
    searches: TextIO,
    results: TextIO,
    *,
    build: Callable[[], tuple[PolicyIndex, HandlerRunner]] = build_policy_index,
) -> None:
    """Search once for each question, through the same handler as in Lambda."""
    search = Handler("search_policy", search_policy, build=build)
    answers: list[dict[str, object]] = []
    for event in json.load(searches)["searches"]:
        try:
            answers.append(search(event, None))
        except Exception as error:  # noqa: BLE001 -- the handler's errors are named by category only (expires 2027-12-31)
            answers.append({"failed": type(error).__name__})
    json.dump({"results": answers}, results)


if __name__ == "__main__":
    # The log goes to stdout in Lambda; here that is the answer's.
    for handler in logging.getLogger().handlers:
        if isinstance(handler, logging.StreamHandler):
            handler.setStream(sys.stderr)
    answer_searches(sys.stdin, sys.stdout)
