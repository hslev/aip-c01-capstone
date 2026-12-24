"""Failing a Step Functions task under a name its state machine knows (ADR 0003)."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Collection


def task_error(
    error: Exception, *, categories: Collection[type[Exception]], otherwise: str
) -> Exception:
    """Return the exception to raise for ``error``, named after its category.

    Step Functions matches ``Retry`` and ``Catch`` on the class name alone, so the
    class is made with the category's. Its message, the ``Cause``, is the leaf's name
    and never the leaf's own message. An error of no category, a bug, becomes
    ``otherwise``.

    Raise it ``from None``: Lambda prints an uncaught error with everything before it.
    """
    category = next(
        (cls.__name__ for cls in type(error).__mro__ if cls in categories), otherwise
    )
    named = type(category, (Exception,), {"__module__": __name__})
    return named(type(error).__name__)
