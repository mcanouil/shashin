"""Record screencasts of pages as MP4 files.

Playwright records WebM only, because its own ffmpeg build has no H.264
encoder.
The system `ffmpeg` converts each recording to MP4.
"""

import re
import shutil
import subprocess
import tempfile
from collections.abc import Sequence
from pathlib import Path

from PIL import Image
from playwright.sync_api import Browser, Page, sync_playwright
from playwright.sync_api import Error as PlaywrightError

from shashin.manifest import Manifest, Shot, Step, check_sources
from shashin.publish import expected_file
from shashin.server import serve
from shashin.web import load_page

MAX_SECONDS = 15
MAX_BYTES = 2_000_000
STEP_TIMEOUT_MS = 30_000
MARKER_SETTLE_MS = 300
LEAD_MS = 100
TRAIL_MS = 300
PROBE_FPS = 25
MARKER_SCRIPT = """() => {
  const marker = document.createElement("div");
  marker.id = "shashin-marker";
  marker.style.cssText =
    "position:fixed;inset:0;z-index:2147483647;background:#ff00ff";
  document.body.appendChild(marker);
  return new Promise(resolve =>
    requestAnimationFrame(() => requestAnimationFrame(resolve)));
}"""
UNMARKER_SCRIPT = 'document.getElementById("shashin-marker")?.remove()'
DURATION = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")


def find_ffmpeg() -> Path:
    """Return the system `ffmpeg`, which must list the H.264 encoder `libx264`.

    Raises:
        SystemExit: `ffmpeg` is not on `PATH`, or it has no H.264 encoder.
    """
    found = shutil.which("ffmpeg")
    if found is None:
        raise SystemExit(
            "No ffmpeg found. Screencasts need the system ffmpeg, because the "
            "ffmpeg of Playwright writes WebM only. "
            "Install it with: brew install ffmpeg (or the package of your system)."
        )
    encoders = subprocess.run(
        [found, "-hide_banner", "-encoders"],
        capture_output=True,
        text=True,
        check=False,
    ).stdout
    if "libx264" not in encoders:
        raise SystemExit(
            f"The ffmpeg at {found} has no H.264 encoder (libx264). "
            "Install a full build with: brew install ffmpeg (or the package of "
            "your system)."
        )
    return Path(found)


def parse_duration(banner: str) -> float:
    """Return the duration in seconds from the `Duration:` line of `ffmpeg -i`.

    Raises:
        SystemExit: The text has no `Duration:` line.
    """
    match = DURATION.search(banner)
    if match is None:
        raise SystemExit(
            "ffmpeg printed no Duration line for the recording. "
            "Check that the file is a valid video."
        )
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def duration(mp4: Path, ffmpeg: Path) -> float:
    """Return the length of a video in seconds.

    Playwright ships no `ffprobe`, so this reads the banner of `ffmpeg -i`.
    """
    banner = subprocess.run(
        [str(ffmpeg), "-hide_banner", "-i", str(mp4)],
        capture_output=True,
        text=True,
        check=False,
    ).stderr
    return parse_duration(banner)


def check_limits(mp4: Path, shot: Shot, ffmpeg: Path) -> None:
    """Stop when a video is over 2 MB or over 15 seconds.

    Raises:
        SystemExit: A limit is passed. The message names the shot and the value.
    """
    size = mp4.stat().st_size
    if size > MAX_BYTES:
        raise SystemExit(
            f"Shot {shot.name}: the video is {size / 1_000_000:.1f} MB, over the "
            f"{MAX_BYTES // 1_000_000} MB limit. Use fewer steps or a smaller viewport."
        )
    length = duration(mp4, ffmpeg)
    if length > MAX_SECONDS:
        raise SystemExit(
            f"Shot {shot.name}: the video is {length:.1f} seconds, over the "
            f"{MAX_SECONDS} seconds limit. Use fewer or shorter steps."
        )


def run_steps(
    page: Page, steps: Sequence[Step], timeout_ms: int = STEP_TIMEOUT_MS
) -> None:
    """Do the steps of a screencast in order.

    Args:
        page: A loaded page.
        steps: `click` takes a CSS selector, `press` a key name, `scroll` a
            distance in pixels, and `wait` a time in milliseconds.
        timeout_ms: How long a click waits for its element.

    Raises:
        SystemExit: A step fails, for example a click selector that matches
            no element, or a key name that Playwright does not know.
    """
    for step in steps:
        try:
            if step.action == "click":
                page.locator(str(step.value)).click(timeout=timeout_ms)
            elif step.action == "press":
                page.keyboard.press(str(step.value))
            elif step.action == "scroll":
                page.evaluate("distance => window.scrollBy(0, distance)", step.value)
            else:
                page.wait_for_timeout(int(step.value))
        except PlaywrightError as error:
            hint = (
                " Check that the selector matches exactly one element."
                if step.action == "click"
                else " Check the key name, for example Enter, not enter."
                if step.action == "press"
                else ""
            )
            raise SystemExit(
                f"The {step.action} step {step.value!r} failed: "
                f"{str(error).splitlines()[0]}.{hint}"
            ) from error


def _check_shots(manifest: Manifest, shots: Sequence[Shot]) -> None:
    """Stop before any recording when a shot is not a video or cannot play."""
    check_sources(manifest, shots, "video")
    for shot in shots:
        if shot.viewport is None:
            raise SystemExit(
                f"Shot {shot.name}: a video needs a viewport. Add a viewport to the shot."
            )
        if not shot.steps:
            raise SystemExit(
                f"Shot {shot.name}: a video needs at least one step. "
                "Add a click, press, scroll or wait step."
            )


def _convert(webm: Path, mp4: Path, offset: float, ffmpeg: Path, shot: Shot) -> None:
    """Convert a recording to MP4 without audio, and cut `offset` seconds."""
    result = subprocess.run(
        [
            str(ffmpeg),
            "-y",
            "-v",
            "error",
            "-ss",
            f"{offset:.3f}",
            "-i",
            str(webm),
            "-an",
            "-vf",
            "scale=trunc(iw/2)*2:trunc(ih/2)*2",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(mp4),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit(
            f"Shot {shot.name}: ffmpeg could not convert the recording: "
            f"{result.stderr.strip()}"
        )


def _record(chromium: Browser, origin: str, shot: Shot, folder: Path) -> Path:
    """Record one shot as WebM and return the file.

    The page loads, then a magenta marker covers it for a moment and goes
    away just before the first step, so `_start_of_steps` can find the cut.
    """
    assert shot.viewport is not None
    width, height = shot.viewport.width, shot.viewport.height
    context = chromium.new_context(
        viewport={"width": width, "height": height},
        color_scheme=shot.scheme,
        record_video_dir=str(folder),
        record_video_size={"width": width, "height": height},
    )
    try:
        page = context.new_page()
        load_page(page, origin, shot)
        try:
            page.evaluate(MARKER_SCRIPT)
            page.wait_for_timeout(MARKER_SETTLE_MS)
            page.evaluate(UNMARKER_SCRIPT)
        except PlaywrightError as error:
            raise SystemExit(
                f"Shot {shot.name}: the page changed while the recording started: "
                f"{str(error).splitlines()[0]}. Check that {shot.source} does not "
                "redirect or reload itself."
            ) from error
        page.wait_for_timeout(LEAD_MS)
        try:
            run_steps(page, shot.steps)
        except SystemExit as error:
            raise SystemExit(f"Shot {shot.name}: {error}") from error
        page.wait_for_timeout(TRAIL_MS)
    finally:
        context.close()
    return Path(page.video.path())


def _start_of_steps(webm: Path, ffmpeg: Path, shot: Shot, folder: Path) -> float:
    """Return the time in seconds of the first frame after the marker.

    Playwright starts its clock at its first frame, so the wall clock cannot
    tell where the load ends.

    Raises:
        SystemExit: The recording has no marker frame, or only marker frames.
    """
    frames = folder / "probe"
    shutil.rmtree(frames, ignore_errors=True)
    frames.mkdir()
    result = subprocess.run(
        [
            str(ffmpeg),
            "-v",
            "error",
            "-i",
            str(webm),
            "-vf",
            f"fps={PROBE_FPS},scale=16:16",
            str(frames / "%05d.png"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit(
            f"Shot {shot.name}: ffmpeg could not read the recording: "
            f"{result.stderr.strip()}"
        )
    seen = False
    for number, frame in enumerate(sorted(frames.glob("*.png"))):
        with Image.open(frame) as image:
            red, green, blue = image.convert("RGB").getpixel((8, 8))
        if red > 200 and green < 60 and blue > 200:
            seen = True
        elif seen:
            return number / PROBE_FPS
    raise SystemExit(
        f"Shot {shot.name}: the recording has no frame where the page load ends. "
        "Try again, or check that the page paints in the browser."
    )


def capture_video(
    manifest: Manifest,
    shots: Sequence[Shot],
    browser: Path | None,
    staging: Path,
) -> None:
    """Write one MP4 for each `video` shot into the staging folder.

    The recording starts at the first step: the page load is cut from the
    start.

    Args:
        manifest: The manifest, whose build folder holds the rendered files.
        shots: The shots to record.
        browser: The browser path, or `None` for the Playwright download.
        staging: The folder that receives `<name>.mp4` for each shot.

    Raises:
        SystemExit: `ffmpeg` is missing, a source is missing, a step fails, or
            a video is over 15 seconds or 2 MB.
    """
    _check_shots(manifest, shots)
    ffmpeg = find_ffmpeg()
    staging.mkdir(parents=True, exist_ok=True)
    with (
        serve(manifest.build, manifest.base_path) as origin,
        sync_playwright() as pw,
        tempfile.TemporaryDirectory() as scratch,
    ):
        chromium = pw.chromium.launch(executable_path=str(browser) if browser else None)
        try:
            for shot in shots:
                webm = _record(chromium, origin, shot, Path(scratch))
                offset = _start_of_steps(webm, ffmpeg, shot, Path(scratch))
                mp4 = staging / expected_file(shot)
                _convert(webm, mp4, offset, ffmpeg, shot)
                check_limits(mp4, shot, ffmpeg)
                print(f"[shashin] {expected_file(shot)}")
        finally:
            chromium.close()
