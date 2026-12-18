"""Planted violation: a test skipped without a quarantine issue and expiry."""

import pytest


@pytest.mark.skip(reason="flaky on CI")
def test_planted_flaky() -> None:
    """Stands in for a flaky test someone switched off."""
