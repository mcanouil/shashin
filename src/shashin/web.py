"""Capture HTML pages and Reveal.js slides as PNG images."""

from collections.abc import Sequence
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Page, Response, sync_playwright
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from shashin.manifest import Manifest, Shot
from shashin.publish import expected_file
from shashin.server import serve
from shashin.steps import STEP_TIMEOUT_MS, run_steps, wait_for_settle

PAGE_KINDS = ("html", "revealjs")
READY_TIMEOUT_MS = 30_000
SLIDE_TIMEOUT_MS = 1_000
DECK_READY = "() => window.Reveal !== undefined && window.Reveal.isReady()"
SCHEME_READY = "scheme => document.body.classList.contains(`quarto-${scheme}`)"
GO_TO_SLIDE = """([target, timeout]) => new Promise(resolve => {
  Reveal.on("slidetransitionend", () => resolve());
  setTimeout(resolve, timeout);
  location.hash = target;
})"""
IS_ON_SLIDE = """target => {
  const parts = target.replace(/^#\\//, "").split("/");
  if (parts.every(part => /^\\d+$/.test(part))) {
    const { h, v } = Reveal.getIndices();
    return h === Number(parts[0]) && v === Number(parts[1] ?? 0);
  }
  const slide = Reveal.getCurrentSlide();
  return slide !== null && slide.id === parts[0];
}"""


def _watch_failures(page: Page, origin: str) -> list[str]:
    """Collect the failed requests and the same-origin error responses of a page."""
    failures: list[str] = []

    def on_response(response: Response) -> None:
        if response.status >= 400 and response.url.startswith(origin):
            failures.append(f"{response.url} (HTTP {response.status})")

    page.on(
        "requestfailed",
        lambda request: failures.append(f"{request.url} ({request.failure})"),
    )
    page.on("response", on_response)
    return failures


def _check_shots(manifest: Manifest, shots: Sequence[Shot]) -> None:
    """Stop before any capture when a shot is not a page or a rendered file is missing."""
    for shot in shots:
        if shot.kind not in PAGE_KINDS or shot.viewport is None:
            raise SystemExit(
                f"Shot {shot.name}: the kind {shot.kind} is not captured as a "
                "page. Use the html or revealjs kind."
            )
        path = manifest.build / shot.source
        if not path.is_file():
            raise SystemExit(
                f"Shot {shot.name}: {path} does not exist. "
                "Render the site first, or fix the source of the shot."
            )


def load_page(page: Page, origin: str, shot: Shot) -> None:
    """Open the page of a shot and wait until it is ready.

    Raises:
        SystemExit: A request failed, or the page never became ready.
    """
    parts = urlsplit(origin)
    failures = _watch_failures(page, f"{parts.scheme}://{parts.netloc}")
    reason: str | None = None
    try:
        page.goto(f"{origin}/{shot.source}", wait_until="networkidle")
        if shot.kind == "revealjs":
            page.wait_for_function(DECK_READY, timeout=READY_TIMEOUT_MS)
        page.evaluate("document.fonts.ready")
        if shot.kind in ("html", "video"):
            try:
                page.wait_for_function(
                    SCHEME_READY, arg=shot.scheme, timeout=READY_TIMEOUT_MS
                )
            except PlaywrightTimeoutError:
                classes = page.evaluate("document.body.className")
                reason = (
                    f"the body class never became quarto-{shot.scheme} "
                    f"(the body has {classes!r}). Check that the page has "
                    "the quarto-light and quarto-dark colour schemes"
                )
    except PlaywrightTimeoutError as error:
        reason = f"the page was not ready in time ({error})"
    if failures:
        raise SystemExit(
            f"Shot {shot.name} ({shot.source}) failed to load: " + ", ".join(failures)
        )
    if reason:
        raise SystemExit(f"Shot {shot.name} ({shot.source}): {reason}.")


def _go_to_slide(page: Page, shot: Shot) -> None:
    """Move a deck to the slide of the hash, and check that it got there."""
    page.evaluate(GO_TO_SLIDE, [shot.target, SLIDE_TIMEOUT_MS])
    if not page.evaluate(IS_ON_SLIDE, shot.target):
        raise SystemExit(
            f"Shot {shot.name}: the hash {shot.target} matches no slide of "
            f"{shot.source}. Check the target of the shot."
        )


def _screenshot_element(page: Page, shot: Shot, out: Path) -> None:
    """Write a PNG of the one element that the CSS selector of the shot matches."""
    locator = page.locator(shot.target)
    count = locator.count()
    if count != 1:
        raise SystemExit(
            f"Shot {shot.name}: the selector {shot.target!r} matches {count} "
            f"elements in {shot.source}; it must match exactly one."
        )
    locator.screenshot(path=str(out))


def _do_steps(page: Page, shot: Shot) -> None:
    """Do the steps of a still, then wait for the page to stop moving."""
    try:
        run_steps(page, shot.steps, STEP_TIMEOUT_MS)
        wait_for_settle(page)
    except SystemExit as error:
        raise SystemExit(f"Shot {shot.name} ({shot.source}): {error.code}") from error


def _capture_page(page: Page, origin: str, shot: Shot, out: Path) -> None:
    load_page(page, origin, shot)
    if shot.kind == "revealjs" and shot.target != "page":
        _go_to_slide(page, shot)
    if shot.steps:
        _do_steps(page, shot)
    if shot.kind == "revealjs" or shot.target == "page":
        page.screenshot(path=str(out))
    else:
        _screenshot_element(page, shot, out)


def capture_web(
    manifest: Manifest,
    shots: Sequence[Shot],
    browser: Path | None,
    staging: Path,
) -> None:
    """Write one PNG for each `html` and `revealjs` shot into the staging folder.

    Args:
        manifest: The manifest, whose build folder holds the rendered files.
        shots: The shots to capture.
        browser: The browser path, or `None` for the Playwright download.
        staging: The folder that receives `<name>.png` for each shot.

    Raises:
        SystemExit: A rendered file is missing, a selector or a hash does not
            match, or a page fails to load.
    """
    _check_shots(manifest, shots)
    staging.mkdir(parents=True, exist_ok=True)
    with serve(manifest.build, manifest.base_path) as origin, sync_playwright() as pw:
        chromium = pw.chromium.launch(executable_path=str(browser) if browser else None)
        try:
            for shot in shots:
                context = chromium.new_context(
                    viewport={
                        "width": shot.viewport.width,
                        "height": shot.viewport.height,
                    },
                    color_scheme=shot.scheme,
                )
                try:
                    _capture_page(
                        context.new_page(), origin, shot, staging / expected_file(shot)
                    )
                finally:
                    context.close()
                print(f"[shashin] {expected_file(shot)}")
        finally:
            chromium.close()
