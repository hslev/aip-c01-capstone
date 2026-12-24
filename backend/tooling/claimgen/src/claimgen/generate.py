"""Writing the golden set's files."""

from hashlib import sha256
from importlib.metadata import version
from typing import TYPE_CHECKING

from claimgen.anchors import Anchors
from claimgen.golden_set import SMOKE_IDS, golden_set
from claimgen.manifest import Manifest, ManifestCase
from claimgen.noise import scan
from claimgen.render import render

if TYPE_CHECKING:
    from pathlib import Path


def generate(golden: Path) -> None:
    """Write every Source Record, its document, and the manifest over them."""
    anchors = Anchors.load(golden)
    cases = []
    for record in golden_set(anchors, anchors.seed):
        document = scan(record, render(record))
        folder = golden / record.id
        folder.mkdir(exist_ok=True)
        (folder / "source-record.json").write_bytes(record.to_json())
        (folder / "document.pdf").write_bytes(document)
        cases.append(
            ManifestCase(
                id=record.id,
                layout=record.layout,
                noise=record.noise,
                defect=record.defect,
                document_sha256=sha256(document).hexdigest(),
            )
        )
    Manifest(
        claimgen_version=version("claimgen"),
        seed=anchors.seed,
        nfip_refreshed_on=anchors.refreshed_on,
        cases=tuple(cases),
        smoke=SMOKE_IDS,
    ).save(golden)


__all__ = ["generate"]
