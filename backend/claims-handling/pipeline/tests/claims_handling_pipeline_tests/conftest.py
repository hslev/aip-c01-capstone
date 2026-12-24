"""Fixtures of more than one test file."""

import io
import logging

import pytest


@pytest.fixture
def logs(monkeypatch: pytest.MonkeyPatch) -> io.StringIO:
    """What the Lambda's own log handler writes; pytest adds others beside it."""
    (ours,) = [
        handler
        for handler in logging.getLogger().handlers
        if type(handler) is logging.StreamHandler
    ]
    written = io.StringIO()
    monkeypatch.setattr(ours, "stream", written)
    return written
