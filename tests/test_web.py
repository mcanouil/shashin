"""Tests for the HTML and Reveal.js capture."""

import shutil
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest
from PIL import Image

from shashin import browser, web
from shashin.manifest import (
    DECK_VIEWPORT,
    PAGE_VIEWPORT,
    Manifest,
    Scheme,
    Shot,
    Step,
    Viewport,
)
from shashin.server import serve

SITE = Path(__file__).parent / "fixtures" / "site"


@pytest.fixture(scope="module")
def chromium() -> Path | None:
    """Return the browser of this machine, or skip when there is none."""
    found = browser.find_browser(None)
    if found is None and not browser.playwright_chromium_installed():
        pytest.skip("No Chromium-based browser is available.")
    return found


@pytest.fixture
def build(tmp_path: Path) -> Path:
    """Copy the fixture site into a build folder."""
    target = tmp_path / "build"
    shutil.copytree(SITE, target)
    return target


def manifest_for(build: Path, base_path: str = "") -> Manifest:
    """Return a manifest whose build folder is the given folder."""
    return Manifest(
        path=build.parent / "shashin.yml",
        root=build.parent,
        build=build,
        output=build.parent / "out",
        base_path=base_path,
        fonts=(),
        inputs=(),
        shots=(),
    )


def make_shot(
    name: str = "shot",
    source: str = "index.html",
    kind: str = "html",
    target: str = "page",
    scheme: Scheme = "light",
    viewport: Viewport | None = None,
    steps: tuple[Step, ...] = (),
) -> Shot:
    """Return a web shot with the defaults of the manifest reader."""
    default = DECK_VIEWPORT if kind == "revealjs" else PAGE_VIEWPORT
    return Shot(
        name=name,
        source=source,
        kind=kind,  # type: ignore[arg-type]
        target=target,
        scheme=scheme,
        viewport=viewport or default,
        trim=None,
        steps=steps,
    )


def run(build: Path, chromium: Path | None, *shots: Shot, base_path: str = "") -> Path:
    """Capture the shots and return the staging folder."""
    staging = build.parent / "staging"
    web.capture_web(manifest_for(build, base_path), shots, chromium, staging)
    return staging


def test_capture_writes_png_with_the_shot_viewport(
    build: Path, chromium: Path | None
) -> None:
    shot = make_shot(viewport=Viewport(800, 600))

    staging = run(build, chromium, shot)

    with Image.open(staging / "shot.png") as image:
        assert image.size == (800, 600)


def test_scheme_changes_the_page(build: Path, chromium: Path | None) -> None:
    light = make_shot("light", scheme="light")
    dark = make_shot("dark", scheme="dark")

    staging = run(build, chromium, light, dark)

    with (
        Image.open(staging / "light.png") as one,
        Image.open(staging / "dark.png") as two,
    ):
        assert one.convert("RGB").getpixel((700, 500)) == (255, 255, 255)
        assert two.convert("RGB").getpixel((700, 500)) == (17, 17, 17)


def test_element_capture_has_the_size_of_the_element(
    build: Path, chromium: Path | None
) -> None:
    shot = make_shot(target="#one")

    staging = run(build, chromium, shot)

    with Image.open(staging / "shot.png") as image:
        assert image.size == (200, 100)


def test_selector_matching_nothing_fails(build: Path, chromium: Path | None) -> None:
    shot = make_shot("absent", target="#missing")

    with pytest.raises(SystemExit, match=r"absent.*#missing.*0 elements"):
        run(build, chromium, shot)


def test_selector_matching_two_elements_fails(
    build: Path, chromium: Path | None
) -> None:
    shot = make_shot("twins", target=".twin")

    with pytest.raises(SystemExit, match=r"twins.*\.twin.*2 elements"):
        run(build, chromium, shot)


def test_missing_source_fails_before_any_capture(
    build: Path, chromium: Path | None
) -> None:
    good = make_shot("good")
    bad = make_shot("bad", source="nowhere.html")

    with pytest.raises(SystemExit, match=r"bad.*nowhere\.html"):
        run(build, chromium, good, bad)

    assert not (build.parent / "staging" / "good.png").exists()


def test_page_without_a_quarto_scheme_class_names_the_shot(
    build: Path, chromium: Path | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(web, "READY_TIMEOUT_MS", 500)
    shot = make_shot("bare", source="no-scheme.html")

    with pytest.raises(SystemExit, match=r"bare.*quarto-light.*quarto-dark"):
        run(build, chromium, shot)


def test_base_path_prefix_serves_absolute_links(
    build: Path, chromium: Path | None
) -> None:
    shot = make_shot("absolute", source="absolute.html")

    staging = run(build, chromium, shot, base_path="/prefix")

    assert (staging / "absolute.png").is_file()


def test_absolute_link_without_the_prefix_fails(
    build: Path, chromium: Path | None
) -> None:
    shot = make_shot("absolute", source="absolute.html")

    with pytest.raises(SystemExit, match=r"absolute.*style\.css"):
        run(build, chromium, shot)


def test_deck_capture_uses_the_deck_viewport(
    build: Path, chromium: Path | None
) -> None:
    shot = make_shot("deck", source="deck.html", kind="revealjs")

    staging = run(build, chromium, shot)

    with Image.open(staging / "deck.png") as image:
        assert image.size == (1280, 720)


@pytest.mark.parametrize("target", ["#/1", "#/1/1", "#/second-down"])
def test_deck_goes_to_the_slide_of_the_hash(
    build: Path, chromium: Path | None, target: str
) -> None:
    first = make_shot("first", source="deck.html", kind="revealjs", target="page")
    other = make_shot("other", source="deck.html", kind="revealjs", target=target)

    staging = run(build, chromium, first, other)

    with (
        Image.open(staging / "first.png") as one,
        Image.open(staging / "other.png") as two,
    ):
        assert one.tobytes() != two.tobytes()


@pytest.mark.parametrize("target", ["#/9", "#/1/9", "#/no-such-slide"])
def test_hash_matching_no_slide_fails(
    build: Path, chromium: Path | None, target: str
) -> None:
    shot = make_shot("lost", source="deck.html", kind="revealjs", target=target)

    with pytest.raises(SystemExit, match=rf"lost.*{target}"):
        run(build, chromium, shot)


def test_link_outside_the_prefix_fails(build: Path, chromium: Path | None) -> None:
    shot = make_shot("off-prefix", source="off-prefix.html")

    with pytest.raises(SystemExit, match=r"off-prefix.*/style\.css"):
        run(build, chromium, shot, base_path="/prefix")


def test_dark_shot_on_a_light_only_page_names_the_light_class(
    build: Path, chromium: Path | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(web, "READY_TIMEOUT_MS", 500)
    shot = make_shot("stuck", source="absolute.html", scheme="dark")

    with pytest.raises(SystemExit, match=r"stuck.*'quarto-light'"):
        run(build, chromium, shot, base_path="/prefix")


def test_path_sharing_the_prefix_string_is_not_served(build: Path) -> None:
    with serve(build, "/prefix") as origin:
        inside = urlopen(f"{origin}/style.css")
        assert inside.status == 200
        with pytest.raises(HTTPError) as error:
            urlopen(origin.replace("/prefix", "/prefixed") + "/style.css")
        assert error.value.code == 404


def test_a_kind_that_is_not_a_web_kind_is_rejected(
    build: Path, chromium: Path | None
) -> None:
    shot = make_shot("clip", kind="video")

    with pytest.raises(SystemExit, match=r"clip.*video"):
        run(build, chromium, shot)


TOGGLE = (Step("click", "#toggle"),)


def test_still_is_taken_after_the_steps(build: Path, chromium: Path | None) -> None:
    plain = make_shot("plain", source="steps.html", target="#box")
    first = make_shot("first", source="steps.html", target="#box", steps=TOGGLE)
    second = make_shot("second", source="steps.html", target="#box", steps=TOGGLE)

    staging = run(build, chromium, plain, first, second)

    with (
        Image.open(staging / "plain.png") as before,
        Image.open(staging / "first.png") as one,
        Image.open(staging / "second.png") as two,
    ):
        assert before.convert("RGB").getpixel((50, 50)) == (255, 0, 0)
        assert one.convert("RGB").getpixel((50, 50)) == (0, 0, 255)
        assert one.tobytes() == two.tobytes()


def test_step_selector_matching_nothing_fails(
    build: Path, chromium: Path | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(web, "STEP_TIMEOUT_MS", 500)
    shot = make_shot("nothing", source="steps.html", steps=(Step("click", "#missing"),))

    with pytest.raises(SystemExit, match=r"nothing.*click step.*#missing"):
        run(build, chromium, shot)

    assert not (build.parent / "staging" / "nothing.png").exists()


def test_deck_steps_run_after_the_slide(build: Path, chromium: Path | None) -> None:
    without = make_shot("without", source="deck.html", kind="revealjs", target="#/1")
    after = make_shot(
        "after",
        source="deck.html",
        kind="revealjs",
        target="#/1",
        steps=(Step("press", "ArrowDown"),),
    )
    down = make_shot("down", source="deck.html", kind="revealjs", target="#/1/1")

    staging = run(build, chromium, without, after, down)

    with (
        Image.open(staging / "without.png") as one,
        Image.open(staging / "after.png") as two,
        Image.open(staging / "down.png") as three,
    ):
        assert one.tobytes() != two.tobytes()
        assert two.tobytes() == three.tobytes()
