"""`mise run lfs:setup` adds Git LFS without losing the hooks already there (#116).

Coding agents' skills are refreshed by dotagents' `post-merge` hook, and a plain
`git lfs install` stops at that hook, so LFS's own `post-merge` never lands.
"""

import pytest

from repo_checks.scratch import ScratchRepo, scratch_repo

# Copies the repo and runs mise and git: well past the 1 s unit budget.
pytestmark = pytest.mark.timeout(600)

_LFS_HOOKS = ("pre-push", "post-checkout", "post-commit", "post-merge")
_DOTAGENTS_HOOK = """\
#!/bin/sh
# dotagents:post-merge
(
  echo ran > dotagents-ran
)
# dotagents:end
"""


def _hook(repo: ScratchRepo, name: str) -> str:
    return (repo.path / ".git" / "hooks" / name).read_text()


def test_setup_keeps_the_dotagents_hook_beside_the_lfs_hooks() -> None:
    """Both tools' `post-merge` must run after a merge, however often setup runs."""
    with scratch_repo(committed=True) as repo:
        post_merge = repo.path / ".git" / "hooks" / "post-merge"
        post_merge.write_text(_DOTAGENTS_HOOK)
        post_merge.chmod(0o755)

        first = repo.run("lfs:setup")
        again = repo.run("lfs:setup")

        assert first.exit_code == 0, first.output
        assert again.exit_code == 0, again.output
        assert _hook(repo, "post-merge").startswith(_DOTAGENTS_HOOK)
        for name in _LFS_HOOKS:
            assert _hook(repo, name).count(f'git lfs {name} "$@"') == 1
        run = repo.run_command("mise", "x", "--", str(post_merge), "0")
        assert run.exit_code == 0, run.output
        assert (repo.path / "dotagents-ran").is_file()
        clean = repo.run_command("git", "config", "--local", "filter.lfs.clean")
        assert clean.output.strip() == "git-lfs clean -- %f"


def test_setup_refuses_a_hook_it_cannot_extend() -> None:
    """Appending shell to, say, a Python hook would break it silently."""
    with scratch_repo(committed=True) as repo:
        hook = repo.path / ".git" / "hooks" / "pre-push"
        hook.write_text("#!/usr/bin/env python3\nprint('mine')\n")

        result = repo.run("lfs:setup")

        assert result.exit_code != 0
        assert "pre-push" in result.output
        assert _hook(repo, "pre-push").endswith("print('mine')\n")
