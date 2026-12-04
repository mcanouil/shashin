"""Tests of the PDF capture."""

import shutil
from pathlib import Path

import pypdfium2 as pdfium
import pytest
from PIL import Image

from shashin.manifest import Manifest, read_manifest
from shashin.pdf import capture_pdf, rasterise_pdf

FIXTURE = Path(__file__).parent / "fixtures" / "two-pages.pdf"


def manifest_for(tmp_path: Path, shot: str) -> Manifest:
    """Write a manifest whose build folder holds the fixture, and read it."""
    build = tmp_path / "_site"
    build.mkdir(exist_ok=True)
    shutil.copy(FIXTURE, build / "doc.pdf")
    (tmp_path / "shashin.yml").write_text(
        f"version: 1\nbuild: _site\noutput: images\nshots:\n  - {shot}\n",
        encoding="utf-8",
    )
    return read_manifest(tmp_path / "shashin.yml")


def test_rasterise_page_two_size(tmp_path: Path) -> None:
    out = tmp_path / "page.png"
    rasterise_pdf(FIXTURE, 2, out)
    with Image.open(out) as image:
        assert image.size == (220, 110)


def test_page_out_of_range_fails(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="two-pages.pdf.*page 3"):
        rasterise_pdf(FIXTURE, 3, tmp_path / "page.png")


def test_pdf_with_no_pages_fails(tmp_path: Path) -> None:
    empty = tmp_path / "empty.pdf"
    pdfium.PdfDocument.new().save(empty)
    with pytest.raises(SystemExit, match=r"empty\.pdf has no pages"):
        rasterise_pdf(empty, 1, tmp_path / "page.png")


def test_missing_pdf_fails(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match=r"gone\.pdf"):
        rasterise_pdf(tmp_path / "gone.pdf", 1, tmp_path / "page.png")


def test_unreadable_pdf_fails(tmp_path: Path) -> None:
    broken = tmp_path / "broken.pdf"
    broken.write_text("not a pdf", encoding="utf-8")
    with pytest.raises(SystemExit, match=r"broken\.pdf is not a readable PDF"):
        rasterise_pdf(broken, 1, tmp_path / "page.png")


def test_trim_applies_to_a_pdf_page(tmp_path: Path) -> None:
    manifest = manifest_for(
        tmp_path,
        "{name: doc, source: doc.pdf, kind: pdf, target: '2', trim: {margin: 0}}",
    )
    staging = tmp_path / "staging"
    staging.mkdir()
    capture_pdf(manifest, manifest.shots, staging)
    with Image.open(staging / "doc.png") as image:
        assert image.size == (220, 56)


def test_missing_source_fails_before_capture(tmp_path: Path) -> None:
    manifest = manifest_for(
        tmp_path,
        "{name: first, source: doc.pdf, kind: pdf}\n"
        "  - {name: second, source: gone.pdf, kind: pdf}",
    )
    staging = tmp_path / "staging"
    staging.mkdir()
    with pytest.raises(SystemExit, match=r"Shot second: .*gone\.pdf"):
        capture_pdf(manifest, manifest.shots, staging)
    assert not list(staging.iterdir())


def test_non_pdf_shot_fails(tmp_path: Path) -> None:
    manifest = manifest_for(tmp_path, "{name: doc, source: doc.pdf, kind: typst}")
    with pytest.raises(SystemExit, match="Shot doc: kind typst is not pdf"):
        capture_pdf(manifest, manifest.shots, tmp_path)
