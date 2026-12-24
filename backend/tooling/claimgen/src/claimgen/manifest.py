"""The manifest: what is in the golden set, and what it was made from."""

from datetime import date
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict

from claimgen.source_record import Defect, Layout, Noise

if TYPE_CHECKING:
    from pathlib import Path


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ManifestCase(_Model):
    """One case, with enough to pick it without opening its Source Record."""

    id: str
    layout: Layout
    noise: Noise
    defect: Defect | None
    # Of the real document. A Git LFS pointer names the same hash, so a checkout
    # without the documents can still tell which ones belong to the set.
    document_sha256: str


class Manifest(_Model):
    """``manifest.json``."""

    # The version that drew the documents, not the one in this checkout.
    claimgen_version: str
    seed: int
    nfip_refreshed_on: date
    cases: tuple[ManifestCase, ...]
    # The ids a quick, cheap Eval Run uses.
    smoke: tuple[str, ...]

    def save(self, golden: Path) -> None:
        """Write it into the golden set's folder."""
        text = self.model_dump_json(indent=2) + "\n"
        (golden / "manifest.json").write_text(text)


def load_manifest(golden: Path) -> Manifest:
    """Read the manifest of a golden set."""
    return Manifest.model_validate_json((golden / "manifest.json").read_bytes())


__all__ = ["Manifest", "ManifestCase", "load_manifest"]
