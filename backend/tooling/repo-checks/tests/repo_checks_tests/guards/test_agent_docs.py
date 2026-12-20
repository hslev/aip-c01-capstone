"""Agent instruction files stay lean and wired for every agent (#38)."""

from repo_checks.agent_docs import agent_doc_violations
from repo_checks.repo import repo_root

# The levels #38 agreed on; each must have an AGENTS.md + CLAUDE.md symlink.
_LEVELS = (
    ".",
    "backend",
    "backend/claims-handling",
    "backend/portfolio-analytics",
    "frontend",
    "infra",
)


def test_every_agreed_level_has_an_agents_md_with_a_claude_md_symlink() -> None:
    """Each agreed folder gives agents its context, whichever tool they run."""
    root = repo_root()

    for level in _LEVELS:
        assert (root / level / "AGENTS.md").is_file(), level
        claude = root / level / "CLAUDE.md"
        assert claude.is_symlink(), level
        assert claude.readlink().as_posix() == "AGENTS.md", level


def test_agent_docs_in_the_repo_are_within_budget_and_wired() -> None:
    """Keeps agent instructions short enough to read in full, and loaded by both."""
    assert agent_doc_violations(repo_root()) == []
