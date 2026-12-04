"""Tests of the Word and PowerPoint capture."""

import os
import shutil
import subprocess
import zipfile
from collections.abc import Iterator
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


def docker_is_running() -> bool:
    """Return whether the `docker` command exists and its daemon answers."""
    if shutil.which("docker") is None:
        return False
    return (
        subprocess.run(["docker", "info"], capture_output=True, check=False).returncode
        == 0
    )


DOCKER = docker_is_running()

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


NS = (
    'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
    'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
)
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PPT = "application/vnd.openxmlformats-officedocument.presentationml"
SHAPE_TREE = (
    '<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
    "<p:grpSpPr/>{shapes}</p:spTree></p:cSld>"
)
TEXT_BOX = (
    '<p:sp><p:nvSpPr><p:cNvPr id="2" name="Text"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
    '<p:spPr><a:xfrm><a:off x="914400" y="914400"/><a:ext cx="5486400" cy="914400"/></a:xfrm>'
    '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
    '<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="en-GB" sz="4000">'
    '<a:latin typeface="Liberation Sans"/></a:rPr><a:t>{text}</a:t></a:r></a:p></p:txBody></p:sp>'
)


def rels(*items: tuple[str, str, str]) -> str:
    """Return a relationships part from (id, type, target) triples."""
    body = "".join(
        f'<Relationship Id="{i}" Type="{REL}/{t}" Target="{target}"/>'
        for i, t, target in items
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f"{body}</Relationships>"
    )


def write_pptx(path: Path) -> None:
    """Write a two-slide PowerPoint file that uses a font of the image."""
    parts = {
        "[Content_Types].xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            f'<Override PartName="/ppt/presentation.xml" ContentType="{PPT}.presentation.main+xml"/>'
            f'<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="{PPT}.slideMaster+xml"/>'
            f'<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="{PPT}.slideLayout+xml"/>'
            f'<Override PartName="/ppt/slides/slide1.xml" ContentType="{PPT}.slide+xml"/>'
            f'<Override PartName="/ppt/slides/slide2.xml" ContentType="{PPT}.slide+xml"/>'
            '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>'
            "</Types>"
        ),
        "_rels/.rels": rels(("rId1", "officeDocument", "ppt/presentation.xml")),
        "ppt/presentation.xml": (
            f'<?xml version="1.0" encoding="UTF-8"?><p:presentation {NS}>'
            '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
            '<p:sldIdLst><p:sldId id="256" r:id="rId2"/><p:sldId id="257" r:id="rId3"/></p:sldIdLst>'
            '<p:sldSz cx="9144000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/>'
            "</p:presentation>"
        ),
        "ppt/_rels/presentation.xml.rels": rels(
            ("rId1", "slideMaster", "slideMasters/slideMaster1.xml"),
            ("rId2", "slide", "slides/slide1.xml"),
            ("rId3", "slide", "slides/slide2.xml"),
        ),
        "ppt/slideMasters/slideMaster1.xml": (
            f'<?xml version="1.0" encoding="UTF-8"?><p:sldMaster {NS}>'
            + SHAPE_TREE.format(shapes="")
            + '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" '
            'accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
            '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>'
        ),
        "ppt/slideMasters/_rels/slideMaster1.xml.rels": rels(
            ("rId1", "slideLayout", "../slideLayouts/slideLayout1.xml"),
            ("rId2", "theme", "../theme/theme1.xml"),
        ),
        "ppt/slideLayouts/slideLayout1.xml": (
            f'<?xml version="1.0" encoding="UTF-8"?><p:sldLayout {NS} type="blank">'
            + SHAPE_TREE.format(shapes="")
            + "</p:sldLayout>"
        ),
        "ppt/slideLayouts/_rels/slideLayout1.xml.rels": rels(
            ("rId1", "slideMaster", "../slideMasters/slideMaster1.xml")
        ),
        "ppt/theme/theme1.xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="t"><a:themeElements>'
            '<a:clrScheme name="c"><a:dk1><a:srgbClr val="000000"/></a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>'
            '<a:dk2><a:srgbClr val="333333"/></a:dk2><a:lt2><a:srgbClr val="EEEEEE"/></a:lt2>'
            + "".join(
                f'<a:accent{i}><a:srgbClr val="4472C4"/></a:accent{i}>'
                for i in range(1, 7)
            )
            + '<a:hlink><a:srgbClr val="0000FF"/></a:hlink><a:folHlink><a:srgbClr val="800080"/></a:folHlink></a:clrScheme>'
            '<a:fontScheme name="f"><a:majorFont><a:latin typeface="Liberation Sans"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont>'
            '<a:minorFont><a:latin typeface="Liberation Sans"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont></a:fontScheme>'
            '<a:fmtScheme name="s"><a:fillStyleLst><a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill>'
            '<a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill><a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill></a:fillStyleLst>'
            '<a:lnStyleLst><a:ln w="6350"><a:solidFill><a:srgbClr val="000000"/></a:solidFill></a:ln>'
            '<a:ln w="6350"><a:solidFill><a:srgbClr val="000000"/></a:solidFill></a:ln>'
            '<a:ln w="6350"><a:solidFill><a:srgbClr val="000000"/></a:solidFill></a:ln></a:lnStyleLst>'
            "<a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle>"
            "<a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>"
            '<a:bgFillStyleLst><a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill>'
            '<a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill><a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill>'
            "</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>"
        ),
    }
    for number in (1, 2):
        parts[f"ppt/slides/slide{number}.xml"] = (
            f'<?xml version="1.0" encoding="UTF-8"?><p:sld {NS}>'
            + SHAPE_TREE.format(shapes=TEXT_BOX.format(text=f"Slide {number}"))
            + "</p:sld>"
        )
        parts[f"ppt/slides/_rels/slide{number}.xml.rels"] = rels(
            ("rId1", "slideLayout", "../slideLayouts/slideLayout1.xml")
        )
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in parts.items():
            archive.writestr(name, content)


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


def test_page_out_of_range_names_the_shot_and_the_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    manifest = manifest_for(
        tmp_path, "  - name: a\n    source: doc.docx\n    kind: docx\n    target: '5'\n"
    )
    pdf = Path(__file__).parent / "fixtures" / "two-pages.pdf"
    monkeypatch.setattr(office, "ensure_image", lambda _version: None)
    monkeypatch.setattr(office, "convert_to_pdf", lambda *_args: pdf)
    with pytest.raises(SystemExit, match=r"Shot a \(doc.docx\), page 5.*no page 5"):
        capture_office(manifest, manifest.shots, tmp_path, "1.2.3")


def test_a_shared_document_is_converted_one_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    manifest = manifest_for(
        tmp_path,
        "  - name: a\n    source: doc.docx\n    kind: docx\n"
        "  - name: b\n    source: doc.docx\n    kind: docx\n    target: '2'\n"
        "  - name: c\n    source: other.docx\n    kind: docx\n",
    )
    shutil.copy(manifest.build / "doc.docx", manifest.build / "other.docx")
    pdf = Path(__file__).parent / "fixtures" / "two-pages.pdf"
    converted: list[str] = []

    def fake_convert(source: Path, _workdir: Path, _version: str) -> Path:
        converted.append(source.name)
        return pdf

    monkeypatch.setattr(office, "ensure_image", lambda _version: None)
    monkeypatch.setattr(office, "convert_to_pdf", fake_convert)
    staging = tmp_path / "staging"
    staging.mkdir()
    capture_office(manifest, manifest.shots, staging, "1.2.3")
    assert converted == ["doc.docx", "other.docx"]
    assert sorted(p.name for p in staging.iterdir()) == ["a.png", "b.png", "c.png"]


def test_build_announces_itself(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    results = iter([0, 1, 0])
    monkeypatch.setattr(office.shutil, "which", lambda _name: "/usr/bin/docker")
    monkeypatch.setattr(
        office.subprocess,
        "run",
        lambda *_args, **_kwargs: subprocess.CompletedProcess(
            [], next(results), "", ""
        ),
    )
    ensure_image("1.2.3")
    assert (
        "[shashin] Building the Docker image shashin-office:1.2.3"
        in capsys.readouterr().out
    )


def test_build_failure_names_the_tag_and_repeats_stderr(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    results = iter(
        [
            subprocess.CompletedProcess([], 0, "", ""),
            subprocess.CompletedProcess([], 1, "", ""),
            subprocess.CompletedProcess([], 100, "", "E: Unable to locate package"),
        ]
    )
    monkeypatch.setattr(office.shutil, "which", lambda _name: "/usr/bin/docker")
    monkeypatch.setattr(
        office.subprocess,
        "run",
        lambda *_args, **_kwargs: next(results),
    )
    with pytest.raises(
        SystemExit, match="(?s)shashin-office:1.2.3 failed.*Unable to locate"
    ):
        ensure_image("1.2.3")


def test_conversion_failure_names_the_source_and_falls_back_to_stdout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(office.shutil, "which", lambda _name: "/usr/bin/docker")
    monkeypatch.setattr(
        office.subprocess,
        "run",
        lambda *_args, **_kwargs: subprocess.CompletedProcess(
            [], 1, "Error: source file could not be loaded", ""
        ),
    )
    with pytest.raises(
        SystemExit, match=r"(?s)doc\.docx.*source file could not be loaded"
    ):
        convert_to_pdf(tmp_path / "doc.docx", tmp_path, "1.2.3")


@pytest.fixture(scope="module")
def office_image() -> Iterator[str]:
    """Build the image of a test version, and remove it after the tests."""
    version = "0.0.0-test"
    ensure_image(version)
    yield version
    subprocess.run(
        ["docker", "rmi", "-f", image_tag(version)], check=False, capture_output=True
    )


@pytest.mark.skipif(
    not DOCKER, reason="Docker is not installed or its daemon is not running"
)
def test_docx_page_one_to_png(tmp_path: Path, office_image: str) -> None:
    manifest = manifest_for(
        tmp_path,
        "  - name: first\n    source: doc.docx\n    kind: docx\n"
        "  - name: second\n    source: doc.docx\n    kind: docx\n    target: '2'\n",
    )
    staging = tmp_path / "staging"
    staging.mkdir()
    capture_office(manifest, manifest.shots, staging, office_image)
    assert sorted(p.name for p in staging.iterdir()) == ["first.png", "second.png"]
    with Image.open(staging / "first.png") as image:
        assert image.size[0] > 100
    pdf = convert_to_pdf(manifest.build / "doc.docx", tmp_path, office_image)
    assert pdf.stat().st_uid == os.getuid()


@pytest.mark.skipif(
    not DOCKER, reason="Docker is not installed or its daemon is not running"
)
def test_pptx_slides_to_png(tmp_path: Path, office_image: str) -> None:
    build = tmp_path / "_site"
    build.mkdir()
    write_pptx(build / "deck.pptx")
    (tmp_path / "shashin.yml").write_text(
        "version: 1\nbuild: _site\noutput: images\nshots:\n"
        "  - name: one\n    source: deck.pptx\n    kind: pptx\n"
        "  - name: two\n    source: deck.pptx\n    kind: pptx\n    target: '2'\n",
        encoding="utf-8",
    )
    manifest = read_manifest(tmp_path / "shashin.yml")
    staging = tmp_path / "staging"
    staging.mkdir()
    capture_office(manifest, manifest.shots, staging, office_image)
    sizes = {}
    for name in ("one", "two"):
        with Image.open(staging / f"{name}.png") as image:
            sizes[name] = image.size
    assert sizes["one"] == sizes["two"]
    assert sizes["one"][0] > sizes["one"][1] > 100


def test_require_docker_daemon_names_a_stopped_daemon(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(shutil, "which", lambda _name: "/usr/bin/docker")
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *_args, **_kwargs: subprocess.CompletedProcess([], 1, b"", b"down"),
    )
    with pytest.raises(SystemExit, match="Start Docker"):
        office.require_docker_daemon()
