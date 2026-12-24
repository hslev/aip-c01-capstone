"""Making a clean page look printed, scanned or photocopied.

Augraphy is only installed with the ``noise`` extra (claimgen's ``generate`` task asks
for it): it pulls in numba, SciPy and OpenCV, which no gate needs. Hence the imports
by name, which also keep the type checker from asking for it.
"""

import importlib
import tempfile
from contextlib import chdir
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import typst
from pdf_oxide import PdfDocument

if TYPE_CHECKING:
    from claimgen.source_record import SourceRecord

_DPI = 200
# pdf_oxide could also pack the image, but it puts a margin around it, and a scanner
# wouldn't shrink the page.
_FULL_PAGE = """
#set document(title: "Synthetic specimen", date: none)
#set page(paper: "us-letter", margin: 0pt)
#image("page.jpg", width: 100%, height: 100%)
"""
_JPEG_QUALITY = {"light": 80, "heavy": 60}


def scan(record: SourceRecord, pdf: bytes) -> bytes:
    """The page as an image-only PDF, as noisy as the record says."""
    if record.noise == "none":
        return pdf
    # Augraphy leaves a cache folder in the working directory.
    with tempfile.TemporaryDirectory() as scratch, chdir(scratch):
        cv2: Any = importlib.import_module("cv2")
        numpy: Any = importlib.import_module("numpy")
        png = PdfDocument.from_bytes(pdf).render_page(0, dpi=_DPI, format="png")
        page = cv2.imdecode(numpy.frombuffer(png, numpy.uint8), cv2.IMREAD_COLOR)
        height, width = page.shape[:2]
        noisy = _pipeline(record.noise, _seed(record))(page)
        # Some effects grow the page or drop its colours.
        if noisy.ndim == 2:  # noqa: PLR2004 -- rows and columns, no colour axis (expires 2027-12-31)
            noisy = cv2.cvtColor(noisy, cv2.COLOR_GRAY2BGR)
        noisy = cv2.resize(noisy, (width, height), interpolation=cv2.INTER_AREA)
        quality = [cv2.IMWRITE_JPEG_QUALITY, _JPEG_QUALITY[record.noise]]
        cv2.imwrite("page.jpg", noisy, quality)
        Path("page.typ").write_text(_FULL_PAGE)
        return typst.compile("page.typ", ignore_system_fonts=True)


def _seed(record: SourceRecord) -> int:
    """Every page has its own specks, and the same ones when it is drawn again."""
    return int(record.id.rpartition("-")[2])


def _pipeline(noise: Literal["light", "heavy"], seed: int) -> Any:  # noqa: ANN401 -- Augraphy isn't installed where types are checked (expires 2027-12-31)
    a: Any = importlib.import_module("augraphy")
    if noise == "light":
        # A home printer and a flatbed scanner.
        ink = [a.InkBleed(intensity_range=(0.1, 0.2), severity=(0.1, 0.2), p=1)]
        paper = [
            a.NoiseTexturize(sigma_range=(2, 4), turbulence_range=(2, 4), p=1),
        ]
        post = [
            a.Geometric(rotate_range=(-1, 1), p=1),
            a.Brightness(brightness_range=(0.95, 1.05), p=1),
            a.SubtleNoise(subtle_range=6, p=1),
        ]
    else:
        # A photocopy of a creased, badly printed page.
        ink = [
            a.InkBleed(intensity_range=(0.3, 0.5), severity=(0.3, 0.4), p=1),
            a.LowInkRandomLines(count_range=(5, 10), use_consistent_lines=False, p=1),
        ]
        paper = [
            a.NoiseTexturize(sigma_range=(4, 8), turbulence_range=(3, 6), p=1),
        ]
        post = [
            a.Folding(fold_count=2, fold_noise=0.05, gradient_width=(0.1, 0.2), p=1),
            a.Geometric(rotate_range=(-2, 2), p=1),
            a.DirtyDrum(line_width_range=(1, 3), noise_intensity=0.2, p=1),
            a.SubtleNoise(subtle_range=12, p=1),
        ]
    return a.AugraphyPipeline(
        ink_phase=ink, paper_phase=paper, post_phase=post, random_seed=seed
    )


__all__ = ["scan"]
