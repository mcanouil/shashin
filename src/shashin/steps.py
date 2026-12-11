"""Do the steps of a shot on a loaded page, and wait for the page to settle."""

from collections.abc import Sequence

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from shashin.manifest import Step

STEP_TIMEOUT_MS = 30_000
SETTLE_TIMEOUT_MS = 5_000
NO_RUNNING_ANIMATION = (
    "() => document.getAnimations().every(a => a.playState !== 'running')"
)


def run_steps(
    page: Page, steps: Sequence[Step], timeout_ms: int = STEP_TIMEOUT_MS
) -> None:
    """Do the steps of a shot in order.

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


def wait_for_settle(page: Page, timeout_ms: int = SETTLE_TIMEOUT_MS) -> None:
    """Wait until the page has no running CSS animation or transition.

    Args:
        page: A loaded page.
        timeout_ms: How long to wait.

    Raises:
        SystemExit: An animation is still running when the time passes, for
            example an animation that never ends.
    """
    try:
        page.wait_for_function(NO_RUNNING_ANIMATION, timeout=timeout_ms)
    except PlaywrightTimeoutError as error:
        raise SystemExit(
            f"The page still moves after {timeout_ms} ms. "
            "Check for an animation that never ends."
        ) from error
