"""Tests of the Word and PowerPoint capture."""

import os
import shutil
import subprocess
import zipfile
from importlib.resources import files
from pathlib import Path

import pytest
from PIL import Image

from shashin import office
from shashin.manifest import Manifest, read_manifest
from shashin.office import (
    capture_office,
    convert_to_pdf,
    ensure_image,
    image_tag,
    run_command,
)

DOCKER = shutil.which("docker") is not None

CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
    "</Types>"
)
RELATIONSHIPS = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
    "</Relationships>"
)
DOCUMENT = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
    '<w:p><w:r><w:rPr><w:rFonts w:ascii="Liberation Sans" w:hAnsi="Liberation Sans"/></w:rPr>'
    "<w:t>Page one</w:t></w:r></w:p>"
    '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'
    '<w:p><w:r><w:rPr><w:rFonts w:ascii="Liberation Sans" w:hAnsi="Liberation Sans"/></w:rPr>'
    "<w:t>Page two</w:t></w:r></w:p>"
    "</w:body></w:document>"
)


def write_docx(path: Path) -> None:
    """Write a two-page Word document that uses a font of the image."""
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", CONTENT_TYPES)
        archive.writestr("_rels/.rels", RELATIONSHIPS)
        archive.writestr("word/document.xml", DOCUMENT)


def manifest_for(tmp_path: Path, shots: str) -> Manifest:
    """Write a manifest whose build folder holds a Word document, and read it."""
    build = tmp_path / "_site"
    build.mkdir(exist_ok=True)
    write_docx(build / "doc.docx")
    (tmp_path / "shashin.yml").write_text(
        f"version: 1\nbuild: _site\noutput: images\nshots:\n{shots}",
        encoding="utf-8",
    )
    return read_manifest(tmp_path / "shashin.yml")


def test_image_tag_ties_to_version() -> None:
    assert image_tag("1.2.3") == "shashin-office:1.2.3"


def test_missing_docker_message(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(office.shutil, "which", lambda _name: None)
    with pytest.raises(SystemExit, match="install Docker"):
        ensure_image("1.2.3")


def test_run_command_has_no_network_and_a_read_only_source(tmp_path: Path) -> None:
    source = tmp_path / "in" / "doc.docx"
    workdir = tmp_path / "out"
    command = run_command(source, workdir, "1.2.3")
    assert command[command.index("--network") + 1] == "none"
    assert f"{source.parent.resolve()}:/input:ro" in command
    assert f"{workdir.resolve()}:/output" in command
    assert "shashin-office:1.2.3" in command
    assert command[-1] == "/input/doc.docx"


def test_run_command_uses_the_host_user(tmp_path: Path) -> None:
    command = run_command(tmp_path / "doc.docx", tmp_path / "out", "1.2.3")
    assert command[command.index("--user") + 1] == f"{os.getuid()}:{os.getgid()}"
    assert "HOME=/tmp" in command
    assert "/tmp" in command[command.index("--tmpfs") + 1]


def test_dockerfile_is_in_the_installed_package() -> None:
    dockerfile = files("shashin").joinpath("docker", "Dockerfile")
    text = dockerfile.read_text(encoding="utf-8")
    assert text.startswith("FROM debian:") and "-slim" in text.splitlines()[0]
    assert "libreoffice-writer" in text
    assert "libreoffice-impress" in text


def test_capture_office_rejects_other_kinds(tmp_path: Path) -> None:
    manifest = manifest_for(
        tmp_path, "  - name: a\n    source: doc.docx\n    kind: pdf\n"
    )
    with pytest.raises(SystemExit, match="Shot a: kind pdf is not docx or pptx"):
        capture_office(manifest, manifest.shots, tmp_path, "1.2.3")


def test_capture_office_missing_source_names_the_shot(tmp_path: Path) -> None:
    manifest = manifest_for(
        tmp_path, "  - name: a\n    source: gone.docx\n    kind: docx\n"
    )
    with pytest.raises(SystemExit, match="Shot a.*gone.docx"):
        capture_office(manifest, manifest.shots, tmp_path, "1.2.3")


@pytest.mark.skipif(not DOCKER, reason="Docker is not installed")
def test_docx_page_one_to_png(tmp_path: Path) -> None:
    version = "0.0.0-test"
    ensure_image(version)
    try:
        manifest = manifest_for(
            tmp_path,
            "  - name: first\n    source: doc.docx\n    kind: docx\n"
            "  - name: second\n    source: doc.docx\n    kind: docx\n    target: '2'\n",
        )
        staging = tmp_path / "staging"
        staging.mkdir()
        capture_office(manifest, manifest.shots, staging, version)
        assert sorted(p.name for p in staging.iterdir()) == ["first.png", "second.png"]
        with Image.open(staging / "first.png") as image:
            assert image.size[0] > 100
        pdf = convert_to_pdf(manifest.build / "doc.docx", tmp_path, version)
        assert pdf.stat().st_uid == os.getuid()
    finally:
        subprocess.run(
            ["docker", "rmi", "-f", image_tag(version)],
            check=False,
            capture_output=True,
        )
