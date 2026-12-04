"""Tests of the command line."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest
from PIL import Image

import shashin.browser
import shashin.cli
from shashin.cli import main

FIXTURE = Path(__file__).parent / "fixtures" / "two-pages.pdf"
PDF_SHOTS = (
    "  - {name: one, source: doc.pdf, kind: pdf, target: 1}\n"
    "  - {name: two, source: doc.pdf, kind: pdf, target: 2}\n"
)


def git(root: Path, *args: str) -> None:
    """Run a git command in `root`."""
    subprocess.run(
        ["git", "-C", str(root), *args],
        check=True,
        capture_output=True,
        env={"PATH": os.environ["PATH"], "HOME": str(root)},
    )


def write_manifest(root: Path, shots: str = PDF_SHOTS, build: str = "_site") -> Path:
    """Write a manifest with the given shots, and return its path."""
    manifest = root / "shashin.yml"
    manifest.write_text(
        f"version: 1\nbuild: {build}\noutput: images\nshots:\n{shots}",
        encoding="utf-8",
    )
    return manifest


def make_build(folder: Path) -> Path:
    """Make a build folder that holds the PDF fixture as `doc.pdf`."""
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy(FIXTURE, folder / "doc.pdf")
    return folder


def make_repo(root: Path) -> Path:
    """Make a git checkout with a tracked manifest, and return the manifest."""
    git(root, "init", "-q")
    manifest = write_manifest(root)
    git(root, "add", "shashin.yml")
    return manifest


@pytest.fixture
def no_tools(monkeypatch: pytest.MonkeyPatch) -> None:
    """Hide every browser and every command on `PATH`."""
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    monkeypatch.setattr(shashin.cli, "find_browser", lambda _explicit: None)
    monkeypatch.setattr(shashin.browser, "playwright_chromium_installed", lambda: False)


def test_capture_only_keeps_digest_and_orphans(tmp_path: Path) -> None:
    """A partial run replaces its shots and leaves the rest of the output alone."""
    manifest = write_manifest(tmp_path)
    make_build(tmp_path / "_site")
    output = tmp_path / "images"
    output.mkdir()
    (output / "inputs.sha256").write_text("old\n", encoding="utf-8")
    (output / "orphan.png").write_bytes(b"orphan")

    assert main(["capture", str(manifest), "--only", "two"]) == 0

    with Image.open(output / "two.png") as image:
        assert image.size == (220, 110)
    assert not (output / "one.png").exists()
    assert (output / "inputs.sha256").read_text(encoding="utf-8") == "old\n"
    assert (output / "orphan.png").read_bytes() == b"orphan"


def test_capture_only_unknown_name_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A name that no shot has stops the run and names the shot."""
    manifest = write_manifest(tmp_path)
    make_build(tmp_path / "_site")

    assert main(["capture", str(manifest), "--only", "three"]) == 1
    assert "three" in capsys.readouterr().err
    assert not (tmp_path / "images").exists()


def test_capture_build_option_replaces_the_build_folder(tmp_path: Path) -> None:
    """`--build` takes the sources from another folder, and a full run writes the digest."""
    manifest = make_repo(tmp_path)
    other = make_build(tmp_path / "elsewhere")

    assert main(["capture", str(manifest), "--build", str(other)]) == 0

    output = tmp_path / "images"
    assert sorted(p.name for p in output.iterdir()) == [
        "inputs.sha256",
        "one.png",
        "two.png",
    ]
    assert main(["digest", str(manifest), "--check"]) == 0


def test_capture_stops_before_any_capture_when_a_source_is_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A missing source stops the run before the first capture."""
    shots = PDF_SHOTS + "  - {name: gone, source: gone.pdf, kind: pdf}\n"
    manifest = write_manifest(tmp_path, shots)
    make_build(tmp_path / "_site")

    assert main(["capture", str(manifest), "--only", "one", "gone"]) == 1

    error = capsys.readouterr().err
    assert "gone" in error
    assert str(tmp_path / "_site" / "gone.pdf") in error
    assert not (tmp_path / "images").exists()


def test_digest_check_exit_codes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`digest --check` exits 1 with no digest or a stale one, and 0 after `digest`."""
    manifest = make_repo(tmp_path)

    assert main(["digest", str(manifest), "--check"]) == 1
    assert main(["digest", str(manifest)]) == 0
    assert (tmp_path / "images" / "inputs.sha256").is_file()
    assert main(["digest", str(manifest), "--check"]) == 0

    manifest.write_text(manifest.read_text(encoding="utf-8") + "# edit\n")
    capsys.readouterr()
    assert main(["digest", str(manifest), "--check"]) == 1
    assert "stale" in capsys.readouterr().err


@pytest.mark.usefixtures("no_tools")
def test_check_lists_missing_prerequisites(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """`check` names each missing prerequisite with the command to run."""
    shots = (
        "  - {name: t, source: a.typ, kind: typst}\n"
        "  - {name: p, source: a.pdf, kind: pdf}\n"
        "  - {name: d, source: a.docx, kind: docx}\n"
        "  - {name: v, source: a.html, kind: video, steps: [{wait: 100}]}\n"
    )
    manifest = write_manifest(tmp_path, shots)

    assert main(["check", str(manifest)]) == 1

    output = capsys.readouterr().out
    assert "playwright install chromium" in output
    assert "ffmpeg" in output
    assert "Docker" in output
    assert "Quarto" in output


@pytest.mark.usefixtures("no_tools")
def test_check_names_only_what_the_kinds_need(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A manifest of PDF shots needs no browser, Docker, ffmpeg or Quarto."""
    manifest = make_repo(tmp_path)

    assert main(["check", str(manifest)]) == 0
    assert "missing" not in capsys.readouterr().out


@pytest.mark.usefixtures("no_tools")
def test_check_needs_a_git_checkout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The digest of a full run needs git, so `check` names a missing checkout."""
    manifest = write_manifest(tmp_path)

    assert main(["check", str(manifest)]) == 1
    assert "git checkout" in capsys.readouterr().out


def test_capture_build_option_keeps_the_digest_of_the_manifest(
    tmp_path: Path,
) -> None:
    """A digest written with `--build` matches the one `digest --check` computes."""
    git(tmp_path, "init", "-q")
    manifest = tmp_path / "shashin.yml"
    manifest.write_text(
        f"version: 1\nbuild: _site\noutput: images\ninputs: [.]\nshots:\n{PDF_SHOTS}",
        encoding="utf-8",
    )
    make_build(tmp_path / "_site")
    git(tmp_path, "add", ".")
    other = make_build(tmp_path / "elsewhere")

    assert main(["capture", str(manifest), "--build", str(other)]) == 0
    assert main(["digest", str(manifest), "--check"]) == 0


def test_digest_warns_before_owning_a_folder_with_other_media(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`digest` gives the same warning as the first full capture in a foreign folder."""
    manifest = make_repo(tmp_path)
    output = tmp_path / "images"
    output.mkdir()
    (output / "logo.png").write_bytes(b"logo")

    assert main(["digest", str(manifest)]) == 0

    out = capsys.readouterr().out
    assert "Kept logo.png" in out
    assert "next full run removes them" in out
    assert (output / "logo.png").is_file()


@pytest.mark.usefixtures("no_tools")
def test_check_takes_the_browser_option(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`check --browser` looks at the same browser as `capture --browser`."""
    monkeypatch.setattr(
        shashin.cli,
        "find_browser",
        lambda explicit: Path(explicit) if explicit else None,
    )
    git(tmp_path, "init", "-q")
    manifest = write_manifest(tmp_path, "  - {name: a, source: a.html, kind: html}\n")

    assert main(["check", str(manifest)]) == 1
    assert main(["check", str(manifest), "--browser", "/opt/browser"]) == 0


@pytest.mark.usefixtures("no_tools")
def test_capture_stops_before_any_capture_when_a_tool_is_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Each missing tool gets its own prefixed line, and nothing is captured."""
    shots = (
        "  - {name: a, source: a.html, kind: html}\n"
        "  - {name: d, source: a.docx, kind: docx}\n"
    )
    manifest = write_manifest(tmp_path, shots)
    build = tmp_path / "_site"
    build.mkdir()
    (build / "a.html").write_text("<p>a</p>", encoding="utf-8")
    (build / "a.docx").write_bytes(b"docx")

    assert main(["capture", str(manifest), "--only", "a", "d"]) == 1

    lines = capsys.readouterr().err.splitlines()
    assert len(lines) == 2
    assert all(line.startswith("shashin: ") for line in lines)
    assert "playwright install chromium" in lines[0]
    assert "Docker" in lines[1]
    assert not (tmp_path / "images").exists()


@pytest.mark.usefixtures("no_tools")
def test_check_lists_a_bad_browser_path_with_the_rest(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A browser path that is not a file does not hide the other missing tools."""

    def bad_path(_explicit: str | None) -> None:
        raise SystemExit("the browser option points to /bad, which is not a file.")

    monkeypatch.setattr(shashin.cli, "find_browser", bad_path)
    shots = (
        "  - {name: a, source: a.html, kind: html}\n"
        "  - {name: d, source: a.docx, kind: docx}\n"
    )
    manifest = write_manifest(tmp_path, shots)

    assert main(["check", str(manifest), "--browser", "/bad"]) == 1

    out = capsys.readouterr().out
    assert "/bad" in out
    assert "Docker" in out


def test_compare_exit_code_one_on_failure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`compare` exits 0 for matching folders and 1 with a message per failing file."""
    baseline, candidate = tmp_path / "baseline", tmp_path / "candidate"
    for folder in (baseline, candidate):
        folder.mkdir()
        Image.new("RGB", (10, 10), "white").save(folder / "a.png")

    assert main(["compare", str(baseline), str(candidate)]) == 0

    Image.new("RGB", (10, 10), "black").save(candidate / "a.png")
    assert main(["compare", str(baseline), str(candidate)]) == 1
    assert "a.png" in capsys.readouterr().err


def test_unknown_command_exits_two() -> None:
    """An unknown command is a usage error."""
    with pytest.raises(SystemExit) as error:
        main(["nope"])
    assert error.value.code == 2
