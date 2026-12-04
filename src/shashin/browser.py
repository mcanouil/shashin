"""Find a Chromium-based browser, or tell the author how to install one."""

import os
import shutil
from pathlib import Path

from playwright.sync_api import sync_playwright

from shashin import __version__

BROWSER_VARIABLES = ("CHROME_PATH", "QUARTO_CHROMIUM")
BROWSER_COMMANDS = ("google-chrome", "chromium")
BROWSER_APPLICATIONS = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
)
BROWSER_CANDIDATES = (*BROWSER_COMMANDS, *BROWSER_APPLICATIONS)
REPOSITORY = "git+https://github.com/mcanouil/shashin"


def find_browser(explicit: str | None) -> Path | None:
    """Return the path of the browser to use.

    The order is the explicit path, `CHROME_PATH`, `QUARTO_CHROMIUM`, the
    `google-chrome` and `chromium` commands on `PATH`, then the macOS
    applications Google Chrome, Chromium, Brave Browser and Microsoft Edge.

    Args:
        explicit: A path that the author passed, or `None`.

    Returns:
        The browser path, or `None` when the Playwright download is the choice.

    Raises:
        SystemExit: A path from `explicit` or from an environment variable
            is not a file.
    """
    given = [("the browser option", explicit)] + [
        (name, os.environ.get(name)) for name in BROWSER_VARIABLES
    ]
    for source, value in given:
        if not value:
            continue
        if not Path(value).is_file():
            raise SystemExit(
                f"{source} points to {value}, which is not a file. "
                "Fix the path or unset it to let shashin look elsewhere."
            )
        return Path(value)
    for command in BROWSER_COMMANDS:
        found = shutil.which(command)
        if found:
            return Path(found)
    for application in BROWSER_APPLICATIONS:
        if Path(application).is_file():
            return Path(application)
    return None


def playwright_chromium_installed() -> bool:
    """Return whether the Chromium that Playwright downloads is installed."""
    with sync_playwright() as playwright:
        return Path(playwright.chromium.executable_path).is_file()


def require_chromium(browser: Path | None) -> None:
    """Stop with the command to run when no browser is available.

    Args:
        browser: The result of `find_browser`.

    Raises:
        SystemExit: `browser` is `None` and the Playwright Chromium is missing.
    """
    if browser is not None or playwright_chromium_installed():
        return
    raise SystemExit(
        "No Chromium-based browser found. "
        "Set CHROME_PATH to the path of one, or download the one of Playwright with: "
        f"uvx --from {REPOSITORY}@v{__version__} playwright install chromium"
    )
