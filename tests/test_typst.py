"""Tests of the Typst capture and the page trim."""

import shutil
import subprocess
from pathlib import Path

import pytest
from PIL import Image

from shashin.manifest import Manifest, Trim, read_manifest
from shashin.typst import (
    capture_typst,
    compile_command,
    expand_fonts,
    require_quarto,
    trim,
)

FIXTURE = Path(__file__).parent / "fixtures" / "page.typ"
needs_quarto = pytest.mark.skipif(
    shutil.which("quarto") is None,
    reason="Quarto 1.12.1 or newer is needed for `quarto typst compile`.",
)


def manifest_for(tmp_path: Path, fonts: str = "", name: str = "page") -> Manifest:
    """Write a manifest whose build folder holds the fixture, and read it."""
    build = tmp_path / "_site"
    build.mkdir(exist_ok=True)
    shutil.copy(FIXTURE, build / "page.typ")
    (tmp_path / "shashin.yml").write_text(
        f"version: 1\nbuild: _site\noutput: images\n{fonts}"
        f"shots:\n  - {{name: {name}, source: page.typ, kind: typst}}\n",
        encoding="utf-8",
    )
    return read_manifest(tmp_path / "shashin.yml")


def blank_with_box(box: tuple[int, int, int, int], size=(100, 200)) -> Image.Image:
    """A white image with one black rectangle."""
    image = Image.new("RGB", size, "white")
    image.paste((0, 0, 0), box)
    return image


def test_trim_crops_blank_margin(tmp_path: Path) -> None:
    """The crop keeps the full width and the margin around the content."""
    path = tmp_path / "a.png"
    blank_with_box((20, 50, 40, 90)).save(path)
    trim(path, Trim(margin=10), page=1)
    with Image.open(path) as image:
        assert image.size == (100, 40 + 20)


def test_trim_removes_header_only_after_page_one(tmp_path: Path) -> None:
    """The header band is left out of pages after the first."""
    spec = Trim(margin=0, header=30, footer=0)
    first, second = tmp_path / "1.png", tmp_path / "2.png"
    for path in (first, second):
        blank_with_box((20, 10, 40, 20)).save(path)
        with Image.open(path) as image:
            image.paste((0, 0, 0), (0, 60, 100, 70))
            image.save(path)
    trim(first, spec, page=1)
    trim(second, spec, page=2)
    with Image.open(first) as image:
        assert image.height == 60
    with Image.open(second) as image:
        assert image.height == 10


def test_trim_removes_footer_on_every_page(tmp_path: Path) -> None:
    """The footer band is left out of every page, including the first."""
    path = tmp_path / "a.png"
    blank_with_box((20, 10, 40, 20)).save(path)
    with Image.open(path) as image:
        image.paste((0, 0, 0), (0, 180, 100, 190))
        image.save(path)
    trim(path, Trim(margin=0, footer=30), page=1)
    with Image.open(path) as image:
        assert image.height == 10


def test_trim_blank_page_fails(tmp_path: Path) -> None:
    """A page with no content stops with the file name."""
    path = tmp_path / "blank.png"
    Image.new("RGB", (50, 50), "white").save(path)
    with pytest.raises(SystemExit, match="blank.png"):
        trim(path, Trim(), page=1)


def test_font_glob_expands(tmp_path: Path) -> None:
    """A glob in `fonts` becomes the folders that exist."""
    for name in ("one", "two"):
        (tmp_path / "fonts" / name).mkdir(parents=True)
    (tmp_path / "fonts" / "file.txt").write_text("x", encoding="utf-8")
    manifest = manifest_for(tmp_path, "fonts: [fonts/*]\n")
    assert expand_fonts(manifest) == [
        tmp_path / "fonts" / "one",
        tmp_path / "fonts" / "two",
    ]


def test_root_is_the_folder_of_the_source(tmp_path: Path) -> None:
    """Typst refuses a source outside its root, so the root is the source folder."""
    command = compile_command(tmp_path / "a" / "page.typ", 2, tmp_path / "o.png", [])
    assert command[command.index("--root") + 1] == str(tmp_path / "a")
    assert command[command.index("--pages") + 1] == "2"
    assert command[command.index("--ppi") + 1] == "110"


def test_missing_source_fails_before_capture(tmp_path: Path) -> None:
    """A source that is not under the build folder stops with the full path."""
    manifest = manifest_for(tmp_path)
    (tmp_path / "_site" / "page.typ").unlink()
    with pytest.raises(SystemExit, match="page.typ"):
        capture_typst(manifest, manifest.shots, tmp_path)


@needs_quarto
def test_unknown_font_fails(tmp_path: Path) -> None:
    """Typst falls back silently and lowercases the name, so the capture stops."""
    manifest = manifest_for(tmp_path)
    source = tmp_path / "_site" / "page.typ"
    source.write_text(
        '#set text(font: "Shashin Nonexistent Font")\nHello\n', encoding="utf-8"
    )
    with pytest.raises(SystemExit, match=r"(?i)page.*shashin nonexistent font"):
        capture_typst(manifest, manifest.shots, tmp_path)


@needs_quarto
def test_capture_typst_renders_page_one(tmp_path: Path) -> None:
    """A shot becomes `<name>.png` in staging, 110 pixels per inch."""
    manifest = manifest_for(tmp_path)
    staging = tmp_path / "staging"
    staging.mkdir()
    capture_typst(manifest, manifest.shots, staging)
    with Image.open(staging / "page.png") as image:
        assert image.size == (round(100 / 25.4 * 110), round(60 / 25.4 * 110))


def test_trim_reference_colour_comes_from_the_body(tmp_path: Path) -> None:
    """A coloured header band does not hide the content of the body."""
    path = tmp_path / "a.png"
    image = blank_with_box((20, 100, 40, 120))
    image.paste((0, 0, 0), (0, 0, 100, 30))
    image.save(path)
    trim(path, Trim(margin=0, header=30), page=2)
    with Image.open(path) as cropped:
        assert cropped.height == 20


def test_trim_bands_larger_than_the_page_fail(tmp_path: Path) -> None:
    """Bands that leave no body stop with the file name, not a Pillow error."""
    path = tmp_path / "small.png"
    blank_with_box((20, 50, 40, 90)).save(path)
    with pytest.raises(SystemExit, match="small.png"):
        trim(path, Trim(footer=500), page=1)


def test_font_glob_is_recursive(tmp_path: Path) -> None:
    """`**` matches folders at any depth."""
    (tmp_path / "assets" / "a" / "b").mkdir(parents=True)
    manifest = manifest_for(tmp_path, "fonts: [assets/**]\n")
    assert tmp_path / "assets" / "a" / "b" in expand_fonts(manifest)


def test_font_entry_matching_nothing_fails(tmp_path: Path) -> None:
    """An entry of `fonts` that expands to no folder stops with the entry."""
    manifest = manifest_for(tmp_path, "fonts: [missing/*]\n")
    with pytest.raises(SystemExit, match="missing"):
        expand_fonts(manifest)


def fake_run(monkeypatch: pytest.MonkeyPatch, **result: object) -> None:
    """Replace `subprocess.run` in the Typst module with a canned result."""

    def run(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        if "error" in result:
            raise result["error"]  # type: ignore[misc]
        return subprocess.CompletedProcess(
            command,
            int(result.get("returncode", 0)),  # type: ignore[call-overload]
            stdout="",
            stderr=str(result.get("stderr", "")),
        )

    monkeypatch.setattr("shashin.typst.subprocess.run", run)


def test_font_warning_fails_even_when_compile_succeeds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A fallback font stops the capture, whatever the exit code."""
    manifest = manifest_for(tmp_path)
    fake_run(monkeypatch, stderr="warning: unknown font family: some font\n")
    with pytest.raises(SystemExit, match="some font"):
        capture_typst(manifest, manifest.shots, tmp_path)


def test_compile_failure_carries_the_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed compile stops with the shot and the Typst log."""
    manifest = manifest_for(tmp_path)
    fake_run(monkeypatch, returncode=1, stderr="error: file not found")
    with pytest.raises(SystemExit, match=r"(?s)page.*file not found"):
        capture_typst(manifest, manifest.shots, tmp_path)


def test_missing_quarto_says_how_to_fix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without Quarto the message names Quarto and its version."""
    manifest = manifest_for(tmp_path)
    fake_run(monkeypatch, error=FileNotFoundError("quarto"))
    with pytest.raises(SystemExit, match="Quarto 1.12.1"):
        capture_typst(manifest, manifest.shots, tmp_path)


def test_font_folders_each_get_a_font_path(tmp_path: Path) -> None:
    """Each font folder becomes one `--font-path`, in order."""
    folders = [tmp_path / "one", tmp_path / "two"]
    command = compile_command(tmp_path / "page.typ", 1, tmp_path / "o.png", folders)
    values = [command[i + 1] for i, c in enumerate(command) if c == "--font-path"]
    assert values == [str(folder) for folder in folders]


def test_trim_transparent_page_keeps_content(tmp_path: Path) -> None:
    """A page with a transparent background trims to its content."""
    path = tmp_path / "t.png"
    image = Image.new("RGBA", (100, 200), (0, 0, 0, 0))
    image.paste((0, 0, 0, 255), (20, 50, 40, 90))
    image.save(path)
    trim(path, Trim(margin=0), page=1)
    with Image.open(path) as cropped:
        assert cropped.height == 40


def test_require_quarto_names_the_install_when_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    with pytest.raises(SystemExit, match="not on PATH.*quarto.org"):
        require_quarto()


@pytest.mark.parametrize(
    ("printed", "passes"),
    [("1.12.1\n", True), ("99.9.9\n", True), ("1.12.0\n", False), ("", False)],
)
def test_require_quarto_checks_the_version(
    monkeypatch: pytest.MonkeyPatch, printed: str, passes: bool
) -> None:
    monkeypatch.setattr(shutil, "which", lambda _name: "/bin/quarto")
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *_args, **_kwargs: subprocess.CompletedProcess([], 0, printed, ""),
    )
    if passes:
        require_quarto()
    else:
        with pytest.raises(SystemExit, match="1.12.1 or newer"):
            require_quarto()
