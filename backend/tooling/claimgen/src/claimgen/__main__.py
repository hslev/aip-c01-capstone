"""``python -m claimgen <directory>...``: write ``document.pdf`` beside each record."""

import sys
from pathlib import Path

from claimgen.render import render
from claimgen.source_record import load_record

if __name__ == "__main__":
    for argument in sys.argv[1:]:
        directory = Path(argument)
        (directory / "document.pdf").write_bytes(render(load_record(directory)))
