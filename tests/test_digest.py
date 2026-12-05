"""Tests of the input digest."""

import os
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from shashin.digest import committed_digest_is_current, input_digest
from shashin.manifest import Manifest, read_manifest

MANIFEST = (
    "version: 1\nbuild: _site\noutput: images\ninputs: [docs]\n"
    "shots:\n  - {name: a, source: a.html, kind: html}\n"
)


def git(root: Path, *args: str) -> None:
    """Run a git command in `root`."""
    subprocess.run(
        ["git", "-C", str(root), *args],
        check=True,
        capture_output=True,
        env={
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.com",
            "PATH": os.environ["PATH"],
            "HOME": str(root),
        },
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A git checkout with a tracked input folder and a manifest."""
    git(tmp_path, "init", "-q")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "index.qmd").write_text("# Home\n", encoding="utf-8")
    (tmp_path / "docs" / "b.qmd").write_text("b\n", encoding="utf-8")
    (tmp_path / ".gitignore").write_text("_site/\n", encoding="utf-8")
    (tmp_path / "shashin.yml").write_text(MANIFEST, encoding="utf-8")
    git(tmp_path, "add", ".")
    return tmp_path


def load(root: Path) -> Manifest:
    """Read the manifest of the checkout."""
    return read_manifest(root / "shashin.yml")


def test_digest_ignores_untracked_and_ignored_files(repo: Path) -> None:
    """Caches, rendered output and new files never count."""
    before = input_digest(load(repo))
    (repo / "_site").mkdir()
    (repo / "_site" / "a.html").write_text("x", encoding="utf-8")
    (repo / "docs" / "scratch.txt").write_text("x", encoding="utf-8")
    assert input_digest(load(repo)) == before


def test_digest_needs_a_git_checkout(tmp_path: Path) -> None:
    """A folder outside git stops with a message."""
    (tmp_path / "shashin.yml").write_text(MANIFEST, encoding="utf-8")
    (tmp_path / "docs").mkdir()
    with pytest.raises(SystemExit, match="git"):
        input_digest(load(tmp_path))


def test_digest_is_the_same_before_and_after_rendering(repo: Path) -> None:
    """A clean clone and a rendered tree give one digest."""
    before = input_digest(load(repo))
    (repo / "docs" / ".quarto").mkdir()
    (repo / "docs" / ".quarto" / "cache").write_text("x", encoding="utf-8")
    (repo / "_site").mkdir()
    (repo / "_site" / "index.html").write_text("x", encoding="utf-8")
    assert input_digest(load(repo)) == before


def test_digest_ignores_walk_order(repo: Path) -> None:
    """The same files in another creation order give the same digest."""
    other = repo.parent / (repo.name + "-other")
    other.mkdir()
    git(other, "init", "-q")
    (other / "docs").mkdir()
    for name in ("b.qmd", "index.qmd"):
        source = repo / "docs" / name
        (other / "docs" / name).write_text(
            source.read_text(encoding="utf-8"), encoding="utf-8"
        )
    (other / ".gitignore").write_text("_site/\n", encoding="utf-8")
    (other / "shashin.yml").write_text(MANIFEST, encoding="utf-8")
    git(other, "add", ".")
    assert input_digest(load(other)) == input_digest(load(repo))


def test_digest_changes_with_one_byte(repo: Path) -> None:
    """One changed byte in a tracked input changes the digest."""
    before = input_digest(load(repo))
    (repo / "docs" / "b.qmd").write_text("c\n", encoding="utf-8")
    assert input_digest(load(repo)) != before


def test_digest_changes_with_the_manifest(repo: Path) -> None:
    """The manifest file is an input."""
    before = input_digest(load(repo))
    (repo / "shashin.yml").write_text(MANIFEST + "\n", encoding="utf-8")
    assert input_digest(load(repo)) != before


def test_digest_rejects_manifest_outside_root(repo: Path) -> None:
    """A manifest outside the root stops with its path."""
    manifest = replace(load(repo), root=repo / "docs", inputs=())
    with pytest.raises(SystemExit, match="outside"):
        input_digest(manifest)


def test_digest_rejects_input_that_git_does_not_track(repo: Path) -> None:
    """An input that matches no tracked file stops with a message."""
    (repo / "shashin.yml").write_text(
        MANIFEST.replace("[docs]", "[content]"), encoding="utf-8"
    )
    (repo / "content").mkdir()
    (repo / "content" / "a.qmd").write_text("a", encoding="utf-8")
    with pytest.raises(SystemExit, match="content"):
        input_digest(load(repo))


def test_committed_digest_is_current_detects_change(repo: Path) -> None:
    """The committed digest matches until an input changes."""
    manifest = load(repo)
    assert not committed_digest_is_current(manifest)
    manifest.output.mkdir()
    (manifest.output / "inputs.sha256").write_text(
        input_digest(manifest) + "\n", encoding="utf-8"
    )
    assert committed_digest_is_current(manifest)
    (repo / "docs" / "b.qmd").write_text("c\n", encoding="utf-8")
    assert not committed_digest_is_current(manifest)


def test_digest_ignores_the_output_folder(repo: Path) -> None:
    """Captures and the digest file inside an input do not change the digest."""
    (repo / "shashin.yml").write_text(
        MANIFEST.replace("[docs]", "[.]").replace(
            "output: images", "output: docs/images"
        ),
        encoding="utf-8",
    )
    manifest = load(repo)
    manifest.output.mkdir()
    (manifest.output / "a.png").write_bytes(b"png")
    (manifest.output / "inputs.sha256").write_text(
        input_digest(manifest) + "\n", encoding="utf-8"
    )
    git(repo, "add", ".")
    assert committed_digest_is_current(manifest)


def test_digest_frames_each_file(repo: Path) -> None:
    """A NUL byte in a file cannot imitate the start of the next record."""
    (repo / "docs" / "a").write_bytes(b"X\0b\0")
    git(repo, "add", ".")
    joined = input_digest(load(repo))
    (repo / "docs" / "a").write_bytes(b"X")
    (repo / "docs" / "b").write_bytes(b"")
    git(repo, "add", ".")
    assert input_digest(load(repo)) != joined


def test_digest_ignores_a_tracked_build_folder(repo: Path) -> None:
    """A rendered folder that git tracks does not change the digest."""
    (repo / "shashin.yml").write_text(
        MANIFEST.replace("[docs]", "[.]").replace("_site", "docs/site"),
        encoding="utf-8",
    )
    (repo / "docs" / "site").mkdir()
    page = repo / "docs" / "site" / "index.html"
    page.write_text("one", encoding="utf-8")
    git(repo, "add", ".")
    before = input_digest(load(repo))
    page.write_text("two", encoding="utf-8")
    assert input_digest(load(repo)) == before


def test_unreadable_committed_digest_is_not_current(repo: Path) -> None:
    """A corrupted digest file counts as out of date."""
    manifest = load(repo)
    manifest.output.mkdir()
    (manifest.output / "inputs.sha256").write_bytes(b"\xff\xfe")
    assert not committed_digest_is_current(manifest)


def test_digest_counts_inputs_inside_the_build_folder(repo: Path) -> None:
    """A site that builds in its source folder still digests its sources."""
    (repo / "shashin.yml").write_text(
        MANIFEST.replace("build: _site", "build: docs").replace(
            "output: images", "output: docs/images"
        ),
        encoding="utf-8",
    )
    before = input_digest(load(repo))
    (repo / "docs" / "b.qmd").write_text("c\n", encoding="utf-8")
    assert input_digest(load(repo)) != before


def test_digest_ignores_the_output_folder_inside_an_input(repo: Path) -> None:
    """The images that a capture writes never change the digest that records them."""
    (repo / "shashin.yml").write_text(
        MANIFEST.replace("output: images", "output: docs/images"), encoding="utf-8"
    )
    (repo / "docs" / "images").mkdir()
    (repo / "docs" / "images" / "a.png").write_text("x", encoding="utf-8")
    git(repo, "add", ".")
    before = input_digest(load(repo))
    (repo / "docs" / "images" / "a.png").write_text("y", encoding="utf-8")
    assert input_digest(load(repo)) == before
