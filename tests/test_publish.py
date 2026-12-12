"""Tests of the publish step."""

from pathlib import Path

import pytest

from shashin.manifest import Manifest, Shot, read_manifest
from shashin.publish import expected_file, publish, shot_files

MANIFEST = (
    "version: 1\nbuild: _site\noutput: images\nshots:\n"
    "  - {name: a, source: a.html, kind: html}\n"
    "  - {name: b, source: b.html, kind: html}\n"
    "  - {name: v, source: a.html, kind: video}\n"
)


@pytest.fixture
def manifest(tmp_path: Path) -> Manifest:
    """A manifest with two images and one video."""
    (tmp_path / "shashin.yml").write_text(MANIFEST, encoding="utf-8")
    return read_manifest(tmp_path / "shashin.yml")


def stage(tmp_path: Path, shots: tuple[Shot, ...]) -> Path:
    """Make a staging folder with the files of each shot."""
    staging = tmp_path / "staging"
    staging.mkdir()
    for shot in shots:
        for name in shot_files(shot):
            (staging / name).write_bytes(b"new")
    return staging


def test_expected_file_uses_the_kind(manifest: Manifest) -> None:
    """An image is a PNG and a video is an MP4."""
    assert [expected_file(s) for s in manifest.shots] == ["a.png", "b.png", "v.mp4"]


def test_a_video_has_a_sidecar(manifest: Manifest) -> None:
    """A video shot makes an MP4 and a JSON sidecar; a still makes one PNG."""
    assert [shot_files(s) for s in manifest.shots] == [
        ("a.png",),
        ("b.png",),
        ("v.mp4", "v.json"),
    ]


def test_publish_only_run_keeps_digest_and_orphans(
    manifest: Manifest, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A partial run replaces its files and touches nothing else."""
    output = manifest.output
    output.mkdir()
    (output / "inputs.sha256").write_text("old\n", encoding="utf-8")
    (output / "orphan.png").write_bytes(b"old")
    shots = manifest.shots[:1]
    publish(stage(tmp_path, shots), manifest, shots, None)
    assert (output / "a.png").read_bytes() == b"new"
    assert (output / "inputs.sha256").read_text(encoding="utf-8") == "old\n"
    assert (output / "orphan.png").exists()
    assert "orphan.png" in capsys.readouterr().out


def test_partial_run_names_only_unlisted_files(
    manifest: Manifest, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A file that another shot names is not reported as left alone."""
    manifest.output.mkdir()
    (manifest.output / "b.png").write_bytes(b"old")
    shots = manifest.shots[:1]
    publish(stage(tmp_path, shots), manifest, shots, None)
    out = capsys.readouterr().out
    assert "left" not in out
    assert "1 file in" in out


def test_publish_full_run_removes_orphans(manifest: Manifest, tmp_path: Path) -> None:
    """A full run in a folder that shashin owns removes unlisted media."""
    output = manifest.output
    output.mkdir()
    (output / "inputs.sha256").write_text("old\n", encoding="utf-8")
    (output / "orphan.png").write_bytes(b"old")
    (output / "gone.mp4").write_bytes(b"old")
    (output / "gone.json").write_bytes(b"old")
    (output / "data.json").write_text("{}", encoding="utf-8")
    (output / "notes.txt").write_text("keep", encoding="utf-8")
    publish(stage(tmp_path, manifest.shots), manifest, manifest.shots, "abc")
    assert sorted(p.name for p in output.iterdir()) == [
        "a.png",
        "b.png",
        "data.json",
        "inputs.sha256",
        "notes.txt",
        "v.json",
        "v.mp4",
    ]
    assert (output / "inputs.sha256").read_text(encoding="utf-8") == "abc\n"


def test_publish_keeps_files_in_a_folder_shashin_does_not_own(
    manifest: Manifest, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Without an earlier digest file, no file is deleted."""
    output = manifest.output
    output.mkdir()
    (output / "logo.png").write_bytes(b"mine")
    publish(stage(tmp_path, manifest.shots), manifest, manifest.shots, "abc")
    assert (output / "logo.png").read_bytes() == b"mine"
    assert (output / "inputs.sha256").read_text(encoding="utf-8") == "abc\n"
    assert "logo.png" in capsys.readouterr().out


def test_publish_fails_on_missing_file(manifest: Manifest, tmp_path: Path) -> None:
    """A shot without a staged file stops the run and moves nothing."""
    staging = stage(tmp_path, manifest.shots[:1])
    with pytest.raises(SystemExit, match="b"):
        publish(staging, manifest, manifest.shots[:2], None)
    assert not (manifest.output / "a.png").exists()


def test_second_full_run_removes_what_the_first_one_kept(
    manifest: Manifest, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The first full run warns that the folder is adopted."""
    manifest.output.mkdir()
    (manifest.output / "logo.png").write_bytes(b"mine")
    publish(stage(tmp_path, manifest.shots), manifest, manifest.shots, "abc")
    assert "next full run removes" in capsys.readouterr().out
    (tmp_path / "staging").rmdir()
    publish(stage(tmp_path, manifest.shots), manifest, manifest.shots, "abc")
    assert not (manifest.output / "logo.png").exists()


def test_full_run_ignores_a_folder_named_like_media(
    manifest: Manifest, tmp_path: Path
) -> None:
    """A directory called `x.png` is not an orphan."""
    manifest.output.mkdir()
    (manifest.output / "inputs.sha256").write_text("old\n", encoding="utf-8")
    (manifest.output / "x.png").mkdir()
    publish(stage(tmp_path, manifest.shots), manifest, manifest.shots, "abc")
    assert (manifest.output / "x.png").is_dir()


def test_publish_fails_on_a_missing_sidecar(manifest: Manifest, tmp_path: Path) -> None:
    """A video without its sidecar in staging stops the run."""
    staging = stage(tmp_path, manifest.shots)
    (staging / "v.json").unlink()
    with pytest.raises(SystemExit, match="v"):
        publish(staging, manifest, manifest.shots, None)
    assert not (manifest.output / "v.mp4").exists()


def test_publish_counts_the_sidecar_as_a_file(
    manifest: Manifest, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The summary line counts every file that lands in the output folder."""
    publish(stage(tmp_path, manifest.shots), manifest, manifest.shots, None)
    assert "4 files in" in capsys.readouterr().out
