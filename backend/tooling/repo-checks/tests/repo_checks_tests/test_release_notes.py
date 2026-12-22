"""release.yml publishes exactly one CHANGELOG.md section as the GitHub Release body."""

import pytest

from repo_checks.release_notes import release_notes

_CHANGELOG = """# Changelog

Every release, newest first.

## [0.2.0] - 2027-01-10

### Features

- Add the triage agent ([#80](https://example.com/80))

## [0.1.0] - 2026-12-22

### Fixes

- Authenticate tflint --init in CI
"""


def test_the_newest_release_section_is_its_notes() -> None:
    """The Release body must hold that version's changes and none of the older ones."""
    assert release_notes(_CHANGELOG, "0.2.0") == (
        "### Features\n\n- Add the triage agent ([#80](https://example.com/80))\n"
    )


def test_the_last_section_runs_to_the_end_of_the_file() -> None:
    """The first release has no older section after it to stop at."""
    assert release_notes(_CHANGELOG, "0.1.0") == (
        "### Fixes\n\n- Authenticate tflint --init in CI\n"
    )


def test_a_version_missing_from_the_changelog_fails() -> None:
    """A release without its changelog section means the release PR was hand-made."""
    with pytest.raises(LookupError, match=r"0\.3\.0"):
        release_notes(_CHANGELOG, "0.3.0")
