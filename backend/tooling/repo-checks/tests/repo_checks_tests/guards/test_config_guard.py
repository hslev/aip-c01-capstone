"""The Ruff and ty config holds the agreed standard (#31) and can't be relaxed."""

from repo_checks.config_guard import config_violations
from repo_checks.repo import repo_root


def test_root_ruff_and_ty_config_holds_the_agreed_standard() -> None:
    """A clean repo has no config-guard violations."""
    assert config_violations(repo_root()) == []
