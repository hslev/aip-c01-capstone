"""What reaches the logs: listed fields and our own message templates, nothing else."""

import io
import json
import logging
import warnings
from typing import TYPE_CHECKING, Any
from uuid import UUID

import pytest

from capstone_platform import configure_logging

if TYPE_CHECKING:
    from collections.abc import Iterator

# Fake PII, planted in every place a log record can carry text.
PLANTED = ("Mary Jones", "FL12345678", "mary.jones@example.com", "555-0100")
NAME, POLICY, EMAIL, PHONE = PLANTED
ITEM_ID = UUID("0190163d-8694-739b-aea5-966c26f8ad91")


@pytest.fixture
def stream() -> Iterator[io.StringIO]:
    """Logging configured onto a buffer; the root logger is put back afterwards."""
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    stream = io.StringIO()
    configure_logging(
        service="svc", first_party=("ours",), fields=("item_id",), stream=stream
    )
    yield stream
    logging.captureWarnings(capture=False)
    root.handlers[:], root.level = handlers, level


def _lines(stream: io.StringIO) -> list[dict[str, Any]]:
    return [json.loads(line) for line in stream.getvalue().splitlines()]


def _fail(error: Exception, *, cause: Exception) -> None:
    raise error from cause


def test_a_listed_field_is_logged_as_json(stream: io.StringIO) -> None:
    """Operators find an entry by id, so ids and technical fields must come through."""
    logging.getLogger("ours.api").info(
        "request handled", extra={"item_id": ITEM_ID, "status": 201}
    )

    (line,) = _lines(stream)
    assert line["message"] == "request handled"
    assert line["service"] == "svc"
    assert line["level"] == "INFO"
    assert line["item_id"] == str(ITEM_ID)
    assert line["status"] == 201  # noqa: PLR2004 -- the status logged three lines up (expires 2027-12-31)


def test_every_line_names_its_trace(stream: io.StringIO) -> None:
    """From an error in the log an operator goes on to what led to it."""
    traces = iter(["1-67891233-abcdef012345678912345678", None])
    configure_logging(
        service="svc",
        first_party=("ours",),
        stream=stream,
        trace_id=lambda: next(traces),
    )

    logging.getLogger("ours.api").error("request failed")
    logging.getLogger("ours.api").error("outside of a request")

    inside, outside = _lines(stream)
    assert inside["trace_id"] == "1-67891233-abcdef012345678912345678"
    assert "trace_id" not in outside


def test_planted_pii_never_comes_out(stream: io.StringIO) -> None:
    """Every path text can take into a record is closed, not only `extra`."""
    ours = logging.getLogger("ours.api")
    ours.warning("rejected %s", NAME, extra={"policyholder": NAME, "body": EMAIL})
    ours.info("nested", extra={"item_id": {"phone": PHONE}})
    ours.info("stack", stack_info=True, extra={"policy_number": POLICY})
    logging.getLogger("thirdparty").warning(f"POST failed for {EMAIL}")  # noqa: G004 -- libraries do this; that is the point (expires 2027-12-31)
    with warnings.catch_warnings():
        warnings.simplefilter("always")
        warnings.warn(f"odd value {POLICY}", stacklevel=1)
    try:
        _fail(RuntimeError(f"upstream said {NAME}, {PHONE}"), cause=ValueError(POLICY))
    except RuntimeError:
        ours.exception("request failed")

    out = stream.getvalue()
    assert len(_lines(stream)) == 6  # noqa: PLR2004 -- one line per call above (expires 2027-12-31)
    assert [planted for planted in PLANTED if planted in out] == []


def test_an_exception_is_logged_by_type_and_place(stream: io.StringIO) -> None:
    """Without its message, an error must still say what broke and where."""
    try:
        _fail(TimeoutError(NAME), cause=KeyError(POLICY))
    except TimeoutError:
        logging.getLogger("ours").exception("request failed")

    (line,) = _lines(stream)
    assert line["exception"] == ["TimeoutError", "KeyError"]
    assert any("test_logging.py" in frame for frame in line["stack"])


def test_a_library_message_is_withheld_but_its_place_is_kept(
    stream: io.StringIO,
) -> None:
    """A library's text can quote anything, so only where it came from is safe."""
    logging.getLogger("botocore.retry").error("Retry for bucket secret-name")

    (line,) = _lines(stream)
    assert "secret-name" not in json.dumps(line)
    assert line["logger"] == "botocore.retry"
    assert line["location"].startswith("test_logging:")
