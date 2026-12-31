"""What every Lambda handler does around its own work (ADR 0003)."""

import logging
from typing import TYPE_CHECKING, Any

from capstone_platform.aws_refusals import refusal_fields
from capstone_platform.step_functions import task_error

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Coroutine, Mapping

    from capstone_platform.handler_runner import HandlerRunner

_log = logging.getLogger(__name__)


class LambdaShell[UseCases]:
    """Wires the use cases on the first event, and lets no error out as it is.

    Lambda prints an uncaught error with its message, which may quote a document or
    a token. So this is the one place that catches everything: the log gets the names
    of the error and its category, and so does whoever called the function.
    """

    def __init__(
        self,
        *,
        build: Callable[[], tuple[UseCases, HandlerRunner]],
        failed: str,
        categories: Collection[type[Exception]],
        otherwise: str,
    ) -> None:
        """Keep ``build``: the first event pays for it, inside the catch-all.

        ``failed`` is the message of the log line, which runbooks search for.
        ``categories`` and ``otherwise`` are those of ``task_error``.
        """
        self._build = build
        self._failed = failed
        self._categories = categories
        self._otherwise = otherwise
        self._built: tuple[UseCases, HandlerRunner] | None = None

    def run[Result](
        self,
        work: Callable[[UseCases], Coroutine[Any, Any, Result]],
        *,
        fields: Mapping[str, object],
        instead: Result | None = None,
    ) -> Result:
        """Do the handler's work once, and give its result.

        ``fields`` go to the log line of a failure. They are read when it fails, so
        the work may still add an id. ``instead`` answers a failure, for a caller that
        wants an answer in any case.

        Raises:
            Exception: named after its category, with the leaf's name as its message,
                unless there is an ``instead``.
        """
        try:
            if self._built is None:
                self._built = self._build()
            use_cases, runner = self._built
            return runner.run(work(use_cases))
        except Exception as error:  # noqa: BLE001 -- the entrypoints' one catch-all (expires 2027-12-31)
            failure = task_error(
                error, categories=self._categories, otherwise=self._otherwise
            )
            _log.exception(
                self._failed,
                extra={
                    **fields,
                    **refusal_fields(error),
                    "error_category": type(failure).__name__,
                    "error_leaf": type(error).__name__,
                },
            )
            if instead is not None:
                return instead
            raise failure from None
