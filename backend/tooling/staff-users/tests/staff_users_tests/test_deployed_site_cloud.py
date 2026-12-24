"""A merge to `main` is what the deployed site serves (#111).

Run it with `mise run //backend/tooling/staff-users:test:cloud`, in a clone with
history: the `apply` workflow does after each deploy. The build writes its commit
into the page (frontend/web/vite.config.ts).
"""

import os
import re
import subprocess
import time
from http import HTTPStatus
from pathlib import Path
from urllib.request import urlopen

import boto3
import pytest

pytestmark = pytest.mark.cloud

ENVIRONMENT = os.environ.get("STAFF_USERS_TEST_ENVIRONMENT", "dev")
_REPO = Path(__file__).resolve().parents[5]
_COMMIT = re.compile(r'<meta name="commit" content="([0-9a-f]{40})"')
_SCRIPT = re.compile(r'<script type="module"[^>]* src="(/assets/[^"]+)"')
# CloudFront's edges drop their old copy within a minute or two of a publish.
_INVALIDATION_S = 180


def _git(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 -- fixed argv, no shell (expires 2027-12-31)
        ["git", *arguments],  # noqa: S607 -- git from PATH, as in CI (expires 2027-12-31)
        cwd=_REPO,
        capture_output=True,
        text=True,
        check=False,
    )


def _merged_commit() -> str:
    """The commit whose deploy is under test: CI's own, or the tip of `main`."""
    head = _git("rev-parse", "origin/main").stdout.strip()
    return os.environ.get("GITHUB_SHA") or head


def _contains(served: str, merged: str) -> bool:
    """Whether the served commit is the merged one or came after it.

    The next merge may have been deployed meanwhile, and this clone may not have it.
    """
    if _git("cat-file", "-e", served).returncode != 0:
        _git("fetch", "--quiet", "origin", "main")
    return _git("merge-base", "--is-ancestor", merged, served).returncode == 0


def _page(url: str) -> str:
    with urlopen(url, timeout=30) as response:  # noqa: S310 -- our own https site (expires 2027-12-31)
        return str(response.read(), "utf-8")


def test_the_site_serves_the_merged_commit() -> None:
    """The page names that commit, and the app it points to is there."""
    parameter = f"/aip-c01-capstone/{ENVIRONMENT}/web/site-url"
    ssm = boto3.session.Session().client("ssm")
    site = ssm.get_parameter(Name=parameter)["Parameter"].get("Value", "")
    merged = _merged_commit()

    deadline = time.monotonic() + _INVALIDATION_S
    while True:
        page = _page(f"{site}/")
        served = _COMMIT.search(page)
        if served and _contains(served[1], merged):
            break
        shown = served[1] if served else "no commit"
        assert time.monotonic() < deadline, f"serves {shown}, not {merged}"
        time.sleep(5)

    script = _SCRIPT.search(page)
    assert script, page
    with urlopen(f"{site}{script[1]}", timeout=30) as response:  # noqa: S310 -- our own https site (expires 2027-12-31)
        assert response.status == HTTPStatus.OK
        assert "javascript" in response.headers["Content-Type"]
