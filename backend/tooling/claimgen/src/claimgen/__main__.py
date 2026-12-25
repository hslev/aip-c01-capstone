"""``python -m claimgen sample|generate``: make the golden set, by hand."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

from claimgen.anchors import sample_anchors
from claimgen.generate import generate


def main() -> int:
    """Run one of the two steps; 1 if the NFIP file isn't the pinned one."""
    parser = argparse.ArgumentParser(prog="claimgen")
    steps = parser.add_subparsers(dest="step", required=True)
    sample = steps.add_parser("sample", help="draw anchors.json from the NFIP file")
    sample.add_argument("golden", type=Path)
    sample.add_argument("nfip_file", type=Path)
    sample.add_argument("--pin", type=Path, required=True, help="nfip_pin.json")
    sample.add_argument("--seed", type=int, required=True)
    draw = steps.add_parser("generate", help="write records, documents and manifest")
    draw.add_argument("golden", type=Path)
    arguments = parser.parse_args()

    if arguments.step == "generate":
        generate(arguments.golden)
        return 0
    with arguments.nfip_file.open("rb") as file:
        found = hashlib.file_digest(file, lambda: hashlib.md5(usedforsecurity=False))
    if found.hexdigest() != json.loads(arguments.pin.read_text())["md5"]:
        sys.stderr.write(
            f"{arguments.nfip_file} isn't the pinned NFIP file; "
            "run `mise run nfip:fetch`\n"
        )
        return 1
    sample_anchors(arguments.nfip_file, arguments.seed).save(arguments.golden)
    return 0


if __name__ == "__main__":
    sys.exit(main())
