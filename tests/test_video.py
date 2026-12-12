"""Tests for the screencast capture."""

import json
import re
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest
from PIL import Image
from playwright.sync_api import sync_playwright

from shashin import browser, video
from shashin.manifest import Manifest, Shot, Step, Viewport
from shashin.server import serve

SITE = Path(__file__).parent / "fixtures" / "site"
VIEWPORT = Viewport(640, 360)


@pytest.fixture(scope="module")
def chromium() -> Path | None:
    """Return the browser of this machine, or skip when there is none."""
    found = browser.find_browser(None)
    if found is None and not browser.playwright_chromium_installed():
        pytest.skip("No Chromium-based browser is available.")
    return found


@pytest.fixture(scope="module")
def ffmpeg() -> Path:
    """Return a usable ffmpeg, or skip when there is none."""
    try:
        return video.find_ffmpeg()
    except SystemExit:
        pytest.skip("No ffmpeg with an H.264 encoder is available.")


def make_manifest(build: Path) -> Manifest:
    """Return a manifest whose build folder is the given folder."""
    return Manifest(
        path=build.parent / "shashin.yml",
        root=build.parent,
        build=build,
        output=build.parent / "out",
        base_path="",
        fonts=(),
        inputs=(),
        shots=(),
    )


def make_shot(steps: tuple[Step, ...], name: str = "demo") -> Shot:
    """Return a video shot of the fixture page."""
    return Shot(name, "video.html", "video", "page", "light", VIEWPORT, None, steps)


def make_described_shot(steps: tuple[Step, ...]) -> Shot:
    """Return a video shot with a text alternative."""
    return replace(
        make_shot(steps),
        aria_label="The panel opens.",
        description="A click on the button opens the panel, then the page scrolls.",
        transcript="No speech.",
    )


STEPS = (
    Step("click", "#toggle"),
    Step("wait", 300),
    Step("scroll", 200),
    Step("wait", 300),
)


@pytest.fixture(scope="module")
def recorded(
    tmp_path_factory: pytest.TempPathFactory, chromium: Path | None, ffmpeg: Path
) -> Path:
    """Record the fixture page once and return the staged MP4."""
    root = tmp_path_factory.mktemp("recorded")
    build = root / "build"
    shutil.copytree(SITE, build)
    staging = root / "staging"
    shot = make_described_shot(STEPS)
    video.capture_video(make_manifest(build), [shot], chromium, staging)
    return staging / "demo.mp4"


def fake_ffmpeg(directory: Path, encoders: str) -> Path:
    """Write a script that answers `-encoders` with the given text."""
    script = directory / "ffmpeg"
    script.write_text(f"#!/bin/sh\ncat <<'EOF'\n{encoders}\nEOF\n")
    script.chmod(0o755)
    return script


def test_check_limits_rejects_big_file(tmp_path: Path) -> None:
    mp4 = tmp_path / "big.mp4"
    mp4.write_bytes(b"0" * (video.MAX_BYTES + 1))
    with pytest.raises(SystemExit, match=r"Shot demo.*2 MB"):
        video.check_limits(mp4, make_shot(()), Path("ffmpeg"))


def test_check_limits_rejects_long_video(tmp_path: Path, ffmpeg: Path) -> None:
    mp4 = tmp_path / "long.mp4"
    subprocess.run(
        [
            str(ffmpeg),
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=64x64:d=16:r=1",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(mp4),
        ],
        check=True,
    )
    with pytest.raises(SystemExit, match=r"Shot demo.*15 seconds"):
        video.check_limits(mp4, make_shot(()), ffmpeg)


def test_duration_parses_the_ffmpeg_banner() -> None:
    banner = "  Duration: 00:01:02.50, start: 0.000000, bitrate: 120 kb/s"
    assert video.parse_duration(banner) == pytest.approx(62.5)
    with pytest.raises(SystemExit, match="Duration"):
        video.parse_duration("no duration here")


def test_missing_ffmpeg_message_names_the_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(video.shutil, "which", lambda name: None)
    with pytest.raises(SystemExit, match="brew install ffmpeg"):
        video.find_ffmpeg()


def test_ffmpeg_without_h264_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    script = fake_ffmpeg(tmp_path, " V....D mpeg4   MPEG-4 part 2")
    monkeypatch.setattr(video.shutil, "which", lambda name: str(script))
    with pytest.raises(SystemExit, match="libx264"):
        video.find_ffmpeg()


def test_run_steps_clicks_and_scrolls(chromium: Path | None) -> None:
    with (
        serve(SITE, "") as origin,
        sync_playwright() as pw,
    ):
        launched = pw.chromium.launch(
            executable_path=str(chromium) if chromium else None
        )
        page = launched.new_page(viewport={"width": 640, "height": 360})
        page.goto(f"{origin}/video.html")
        video.run_steps(
            page,
            (
                Step("click", "#toggle"),
                Step("press", "Shift"),
                Step("scroll", 300),
                Step("wait", 50),
            ),
        )
        assert page.evaluate("document.body.dataset.clicked") == "yes"
        assert page.evaluate("document.body.dataset.key") == "Shift"
        assert page.evaluate("window.scrollY") == 300
        launched.close()


def test_run_steps_names_a_selector_that_matches_nothing(
    chromium: Path | None,
) -> None:
    with serve(SITE, "") as origin, sync_playwright() as pw:
        launched = pw.chromium.launch(
            executable_path=str(chromium) if chromium else None
        )
        page = launched.new_page()
        page.goto(f"{origin}/video.html")
        with pytest.raises(SystemExit, match="#missing"):
            video.run_steps(page, (Step("click", "#missing"),), timeout_ms=500)
        launched.close()


def make_clip(path: Path, ffmpeg: Path, colours: tuple[str, ...]) -> None:
    """Write a clip with one second of each colour, in order."""
    command = [str(ffmpeg), "-v", "error", "-y"]
    for colour in colours:
        command += ["-f", "lavfi", "-i", f"color=c={colour}:s=64x64:d=1:r=25"]
    command += [
        "-filter_complex",
        f"concat=n={len(colours)}:v=1:a=0",
        "-pix_fmt",
        "yuv420p",
        str(path),
    ]
    subprocess.run(command, check=True)


def test_start_of_steps_finds_the_end_of_the_marker(
    tmp_path: Path, ffmpeg: Path
) -> None:
    clip = tmp_path / "clip.mp4"
    make_clip(clip, ffmpeg, ("0xff00ff", "black"))
    offset = video._start_of_steps(clip, ffmpeg, make_shot(STEPS), tmp_path)
    assert offset == pytest.approx(1.0, abs=2 / video.PROBE_FPS)


def test_start_of_steps_rejects_a_recording_without_the_marker(
    tmp_path: Path, ffmpeg: Path
) -> None:
    clip = tmp_path / "clip.mp4"
    make_clip(clip, ffmpeg, ("black",))
    with pytest.raises(SystemExit, match=r"Shot demo.*no frame"):
        video._start_of_steps(clip, ffmpeg, make_shot(STEPS), tmp_path)


def test_start_of_steps_rejects_a_recording_with_only_the_marker(
    tmp_path: Path, ffmpeg: Path
) -> None:
    clip = tmp_path / "clip.mp4"
    make_clip(clip, ffmpeg, ("0xff00ff",))
    with pytest.raises(SystemExit, match=r"Shot demo.*no frame"):
        video._start_of_steps(clip, ffmpeg, make_shot(STEPS), tmp_path)


def test_the_last_step_shows_in_the_recording(
    tmp_path: Path, chromium: Path | None, ffmpeg: Path
) -> None:
    build = tmp_path / "build"
    shutil.copytree(SITE, build)
    shot = make_shot((Step("click", "#toggle"),))
    video.capture_video(make_manifest(build), [shot], chromium, tmp_path / "s")
    frame = tmp_path / "last.png"
    subprocess.run(
        [
            str(ffmpeg),
            "-v",
            "error",
            "-sseof",
            "-0.1",
            "-i",
            str(tmp_path / "s" / "demo.mp4"),
            "-update",
            "1",
            str(frame),
        ],
        check=True,
    )
    pixel = Image.open(frame).convert("RGB").getpixel((600, 340))
    assert pixel == pytest.approx((0x65, 0x43, 0x21), abs=12)


def test_run_steps_names_an_unknown_key(chromium: Path | None) -> None:
    with serve(SITE, "") as origin, sync_playwright() as pw:
        launched = pw.chromium.launch(
            executable_path=str(chromium) if chromium else None
        )
        page = launched.new_page()
        page.goto(f"{origin}/video.html")
        with pytest.raises(SystemExit, match=r"press step 'enter'.*Enter"):
            video.run_steps(page, (Step("press", "enter"),))
        launched.close()


def test_recording_starts_at_the_first_step(recorded: Path, ffmpeg: Path) -> None:
    frame = recorded.parent / "first.png"
    subprocess.run(
        [str(ffmpeg), "-v", "error", "-i", str(recorded), "-frames:v", "1", str(frame)],
        check=True,
    )
    red, green, blue = Image.open(frame).convert("RGB").getpixel((600, 340))
    assert (red, green, blue) == pytest.approx((0x12, 0x34, 0x56), abs=12)


def test_convert_cuts_the_start(tmp_path: Path, ffmpeg: Path) -> None:
    source = tmp_path / "source.mp4"
    subprocess.run(
        [
            str(ffmpeg),
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=64x64:d=6:r=10",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(source),
        ],
        check=True,
    )
    whole, cut = tmp_path / "whole.mp4", tmp_path / "cut.mp4"
    shot = make_shot(STEPS)
    video._convert(source, whole, 0, ffmpeg, shot)
    video._convert(source, cut, 2, ffmpeg, shot)
    difference = video.duration(whole, ffmpeg) - video.duration(cut, ffmpeg)
    assert difference == pytest.approx(2, abs=0.3)


def test_video_size_matches_the_viewport(recorded: Path, ffmpeg: Path) -> None:
    banner = subprocess.run(
        [str(ffmpeg), "-hide_banner", "-i", str(recorded)],
        capture_output=True,
        text=True,
        check=False,
    ).stderr
    assert re.search(r"Video: h264.*\b640x360\b", banner)
    assert "Audio:" not in banner


def test_capture_video_writes_a_video_within_the_limits(
    recorded: Path, ffmpeg: Path
) -> None:
    assert recorded.is_file()
    video.check_limits(recorded, make_shot(()), ffmpeg)
    assert 0.5 < video.duration(recorded, ffmpeg) < 5


def test_capture_video_needs_a_step(tmp_path: Path, ffmpeg: Path) -> None:
    build = tmp_path / "build"
    shutil.copytree(SITE, build)
    with pytest.raises(SystemExit, match=r"Shot demo.*step"):
        video.capture_video(make_manifest(build), [make_shot(())], None, tmp_path / "s")


def test_capture_video_checks_the_source_first(tmp_path: Path, ffmpeg: Path) -> None:
    build = tmp_path / "build"
    build.mkdir()
    with pytest.raises(SystemExit, match=r"Shot demo.*video.html"):
        video.capture_video(
            make_manifest(build), [make_shot(STEPS)], None, tmp_path / "s"
        )


def test_sidecar_holds_the_text_alternative_and_the_duration(tmp_path: Path) -> None:
    video.write_sidecar(tmp_path / "demo.json", make_described_shot(STEPS), 3.456)

    assert json.loads((tmp_path / "demo.json").read_text(encoding="utf-8")) == {
        "aria-label": "The panel opens.",
        "description": "A click on the button opens the panel, then the page scrolls.",
        "transcript": "No speech.",
        "duration": 3.46,
    }


def test_sidecar_without_text_holds_only_the_duration(tmp_path: Path) -> None:
    video.write_sidecar(tmp_path / "demo.json", make_shot(STEPS), 2.0)

    assert json.loads((tmp_path / "demo.json").read_text(encoding="utf-8")) == {
        "duration": 2.0
    }


def test_capture_video_writes_the_sidecar_next_to_the_video(
    recorded: Path, ffmpeg: Path
) -> None:
    sidecar = json.loads(recorded.with_suffix(".json").read_text(encoding="utf-8"))

    assert sidecar["aria-label"] == "The panel opens."
    assert sidecar["transcript"] == "No speech."
    assert sidecar["duration"] == pytest.approx(
        video.duration(recorded, ffmpeg), abs=0.01
    )
