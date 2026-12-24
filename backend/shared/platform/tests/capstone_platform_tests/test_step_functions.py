"""What a state machine sees of a task's failure."""

import pytest

from capstone_platform import task_error


class NotNow(Exception):  # noqa: N818 -- a category, named for its meaning (expires 2027-12-31)
    """A category."""


class QueueFullError(NotNow):
    """A leaf."""


CATEGORIES = [NotNow]


def test_the_state_machine_sees_the_category_and_the_leafs_name_only() -> None:
    """It retries on the class name, and its history keeps the message for 90 days."""
    error = task_error(
        QueueFullError("Marisol Vance"), categories=CATEGORIES, otherwise="Broken"
    )

    assert type(error).__name__ == "NotNow"
    assert str(error) == "QueueFullError"


def test_a_bug_gets_a_name_the_state_machine_knows_too() -> None:
    """An unlisted name would match no Retry and no Catch."""
    error = task_error(KeyError("planted"), categories=CATEGORIES, otherwise="Broken")

    assert (type(error).__name__, str(error)) == ("Broken", "KeyError")


def test_it_can_be_raised_and_caught() -> None:
    """Lambda reports the class of what was raised."""
    with pytest.raises(Exception, match="QueueFullError") as caught:
        raise task_error(QueueFullError(), categories=CATEGORIES, otherwise="Broken")

    assert caught.type.__name__ == "NotNow"
