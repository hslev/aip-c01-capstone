"""One release's section of CHANGELOG.md: the GitHub Release body (#75).

git-cliff (``cliff.toml``) writes one ``## [x.y.z] - date`` section per
release. release.yml runs ``python -m repo_checks.release_notes <version>``
and passes what it prints to ``gh release create --notes-file``. A version
without a section fails, so a release never ships with empty notes.
"""

import re
import sys

from repo_checks.repo import repo_root

_SECTION = re.compile(r"^## \[(?P<version>[^\]]+)\][^\n]*\n", re.MULTILINE)


def release_notes(changelog: str, version: str) -> str:
    """The body of ``version``'s section in ``changelog``, without its heading.

    Raises:
        LookupError: ``changelog`` has no section for ``version``.
    """
    headings = list(_SECTION.finditer(changelog))
    for index, heading in enumerate(headings):
        if heading["version"] != version:
            continue
        end = headings[index + 1].start() if index + 1 < len(headings) else None
        return changelog[heading.end() : end].strip() + "\n"
    msg = f"CHANGELOG.md has no `## [{version}]` section; run `mise run release`"
    raise LookupError(msg)


def main(argv: list[str]) -> int:
    """Print the notes for the version in ``argv`` from the root CHANGELOG.md."""
    (version,) = argv
    changelog = (repo_root() / "CHANGELOG.md").read_text()
    sys.stdout.write(release_notes(changelog, version))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))


__all__ = ["main", "release_notes"]
