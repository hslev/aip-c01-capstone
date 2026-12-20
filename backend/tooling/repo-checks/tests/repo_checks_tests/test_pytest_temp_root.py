"""Concurrent pytest runs never share a temp root (root ``conftest.py``).

`check` runs every package's pytest at once. In pytest's shared
``pytest-of-<user>`` root each run prunes the others' numbered dirs, and the
resulting removal warnings fail runs under ``filterwarnings = error``.
"""

import getpass
import tempfile
from pathlib import Path


def test_tmp_path_lives_outside_the_shared_pytest_temp_root(tmp_path: Path) -> None:
    """A run's temp dirs must be its own, so no other run can prune them mid-test."""
    shared_root = (
        Path(tempfile.gettempdir()).resolve() / f"pytest-of-{getpass.getuser()}"
    )

    assert not tmp_path.resolve().is_relative_to(shared_root)
