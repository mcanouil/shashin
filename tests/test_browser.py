"""Tests for the browser lookup."""

from pathlib import Path

import pytest

from shashin import browser


@pytest.fixture
def clean_lookup(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """Remove every place where a browser could be found."""
    for name in browser.BROWSER_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(browser.shutil, "which", lambda command: None)
    monkeypatch.setattr(browser, "BROWSER_APPLICATIONS", ())
    return monkeypatch


def make_executable(path: Path) -> Path:
    """Create an empty file that stands for a browser."""
    path.write_text("")
    return path


def test_find_browser_prefers_chrome_path(
    clean_lookup: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    chrome = make_executable(tmp_path / "chrome")
    quarto = make_executable(tmp_path / "quarto-chromium")
    clean_lookup.setenv("CHROME_PATH", str(chrome))
    clean_lookup.setenv("QUARTO_CHROMIUM", str(quarto))
    clean_lookup.setattr(browser.shutil, "which", lambda command: "/usr/bin/chromium")

    assert browser.find_browser(None) == chrome


def test_find_browser_uses_quarto_chromium_then_path(
    clean_lookup: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    quarto = make_executable(tmp_path / "quarto-chromium")
    on_path = make_executable(tmp_path / "chromium")
    clean_lookup.setattr(browser.shutil, "which", lambda command: str(on_path))
    clean_lookup.setenv("QUARTO_CHROMIUM", str(quarto))
    assert browser.find_browser(None) == quarto

    clean_lookup.delenv("QUARTO_CHROMIUM")
    assert browser.find_browser(None) == on_path


def test_find_browser_uses_an_application_last(
    clean_lookup: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    application = make_executable(tmp_path / "Brave Browser")
    clean_lookup.setattr(browser, "BROWSER_APPLICATIONS", (str(application),))

    assert browser.find_browser(None) == application


def test_find_browser_explicit_path_wins(
    clean_lookup: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    explicit = make_executable(tmp_path / "explicit")
    clean_lookup.setenv("CHROME_PATH", str(make_executable(tmp_path / "chrome")))

    assert browser.find_browser(str(explicit)) == explicit


def test_find_browser_none_without_candidates(
    clean_lookup: pytest.MonkeyPatch,
) -> None:
    assert browser.find_browser(None) is None


def test_find_browser_rejects_a_path_that_is_not_a_file(
    clean_lookup: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    clean_lookup.setenv("CHROME_PATH", str(tmp_path / "missing"))

    with pytest.raises(SystemExit, match="CHROME_PATH"):
        browser.find_browser(None)


def test_no_browser_anywhere_names_the_fix(
    clean_lookup: pytest.MonkeyPatch,
) -> None:
    clean_lookup.setattr(browser, "playwright_chromium_installed", lambda: False)

    with pytest.raises(SystemExit) as error:
        browser.require_chromium(None)

    message = str(error.value)
    assert "CHROME_PATH" in message
    assert "playwright install chromium" in message
    assert "uvx --from git+https://github.com/mcanouil/shashin@" in message


def test_a_known_browser_needs_no_download(tmp_path: Path) -> None:
    browser.require_chromium(make_executable(tmp_path / "chrome"))
