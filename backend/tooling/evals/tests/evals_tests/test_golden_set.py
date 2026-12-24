"""The committed Golden Set, as an Eval Run reads it."""

import hashlib
import shutil
from typing import TYPE_CHECKING

import pytest

from evals.golden_set import PROOF_OF_LOSS, DocumentNotFetchedError, load_golden_set

from .recorded_run import GOLDEN

if TYPE_CHECKING:
    from pathlib import Path


def test_a_smoke_run_has_nine_documents_and_a_full_run_all_of_them() -> None:
    """In both, a Likely Duplicate comes with the document it duplicates."""
    smoke, full = GOLDEN.select("smoke"), GOLDEN.select("full")

    assert (len(smoke), len(full)) == (9, 36)
    for chosen in (smoke, full):
        ids = [case.id for case in chosen]
        firsts = [case.duplicate_of for case in chosen if case.duplicate_of is not None]
        assert firsts
        assert set(firsts) <= set(ids)


def test_only_handwriting_under_heavy_noise_is_not_gated() -> None:
    """Four documents of the 36."""
    ungated = [case.record for case in GOLDEN.cases if not case.is_gated]

    assert [(r.layout, r.noise) for r in ungated] == [("handwritten", "heavy")] * 4


def test_a_pointer_instead_of_the_document_is_never_uploaded(tmp_path: Path) -> None:
    """A clone without Git LFS would pay for reading 36 text files."""
    folder = tmp_path / "golden"
    shutil.copytree(PROOF_OF_LOSS, folder)
    (folder / "pol-001/document.pdf").write_text("version https://git-lfs...")
    case = load_golden_set(folder).cases[0]

    with pytest.raises(DocumentNotFetchedError, match="git lfs pull"):
        case.read_document()


def test_the_document_named_in_the_manifest_is_read(tmp_path: Path) -> None:
    """The bytes are what the manifest's hash says."""
    content = b"%PDF the document"
    shutil.copytree(PROOF_OF_LOSS, tmp_path / "golden")
    manifest = tmp_path / "golden/manifest.json"
    manifest.write_text(
        manifest.read_text().replace(
            GOLDEN.cases[0].document_sha256, hashlib.sha256(content).hexdigest()
        )
    )
    (tmp_path / "golden/pol-001/document.pdf").write_bytes(content)

    changed = load_golden_set(tmp_path / "golden")

    assert changed.cases[0].read_document() == content
    assert changed.manifest_sha256 != GOLDEN.manifest_sha256
