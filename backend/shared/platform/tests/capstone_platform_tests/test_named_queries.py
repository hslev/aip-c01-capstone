"""Named queries: how `.sql` files become a lookup by name."""

from typing import TYPE_CHECKING

import pytest

from capstone_platform.named_queries import load_queries

if TYPE_CHECKING:
    from pathlib import Path


def test_every_block_is_found_by_its_name(tmp_path: Path) -> None:
    """Adapters ask by name, whichever file a query lives in."""
    (tmp_path / "a.sql").write_text(
        "-- About these.\n\n-- name: one\nSELECT 1;\n\n-- name: two\nSELECT\n  2;\n"
    )
    (tmp_path / "b.sql").write_text("-- name: three\nSELECT 3;\n")

    assert load_queries(tmp_path) == {
        "one": "SELECT 1",
        "two": "SELECT\n  2",
        "three": "SELECT 3",
    }


@pytest.mark.parametrize(
    "text", ["-- name: one\nSELECT 1;\n-- name: one\nSELECT 2;\n", "SELECT 0;\n"]
)
def test_a_query_nobody_could_reach_is_refused(tmp_path: Path, text: str) -> None:
    """A repeated or missing name would silently drop a query."""
    (tmp_path / "a.sql").write_text(text)

    with pytest.raises(ValueError, match=r"a\.sql"):
        load_queries(tmp_path)
