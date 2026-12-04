"""Rasterise PDF pages with pypdfium2."""

from collections.abc import Sequence
from pathlib import Path

import pypdfium2 as pdfium

from shashin.manifest import Manifest, Shot
from shashin.publish import expected_file
from shashin.typst import PPI, trim

POINTS_PER_INCH = 72
PDFIUM_SUCCESS = 0


def rasterise_pdf(pdf: Path, page: int, out: Path, ppi: int = PPI) -> None:
    """Draw one page of a PDF to a PNG.

    Args:
        pdf: The PDF file.
        page: The page number, counted from 1.
        out: The PNG to write.
        ppi: The pixels for each inch of the page.

    Raises:
        SystemExit: The PDF is missing, unreadable or empty, or it has no page `page`.
    """
    try:
        document = pdfium.PdfDocument(pdf)
    except FileNotFoundError as error:
        raise SystemExit(f"{pdf} does not exist.") from error
    except pdfium.PdfiumError as error:
        if error.err_code == PDFIUM_SUCCESS:
            raise SystemExit(f"{pdf} has no pages.") from error
        raise SystemExit(f"{pdf} is not a readable PDF: {error}") from error
    with document:
        count = len(document)
        if not 1 <= page <= count:
            raise SystemExit(
                f"{pdf} has {count} page(s) and no page {page}. "
                "Set `target` to a page that exists."
            )
        try:
            image = document[page - 1].render(scale=ppi / POINTS_PER_INCH).to_pil()
        except pdfium.PdfiumError as error:
            raise SystemExit(f"{pdf}, page {page}: {error}") from error
    image.save(out)


def capture_pdf(manifest: Manifest, shots: Sequence[Shot], staging: Path) -> None:
    """Rasterise one page of each `pdf` shot to `<name>.png` in staging.

    Args:
        manifest: The manifest, whose build folder holds the PDF sources.
        shots: The shots to capture. Every shot must have the `pdf` kind.
        staging: The folder that receives the images. A shot with `trim` is
            cropped in place.

    Raises:
        SystemExit: A shot is not a PDF shot, a source is missing, or the page
            does not exist. The message names the shot or the file.
    """
    for shot in shots:
        if shot.kind != "pdf":
            raise SystemExit(f"Shot {shot.name}: kind {shot.kind} is not pdf.")
        source = manifest.build / shot.source
        if not source.is_file():
            raise SystemExit(
                f"Shot {shot.name}: the render did not produce {source}. "
                "Check the `source` of the shot and render again."
            )
    for shot in shots:
        out = staging / expected_file(shot)
        page = int(shot.target)
        rasterise_pdf(manifest.build / shot.source, page, out)
        if shot.trim is not None:
            trim(out, shot.trim, page)
