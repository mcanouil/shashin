"""Tests of the manifest reader."""

from pathlib import Path

import pytest

from shashin.manifest import (
    FIELDS,
    Manifest,
    Shot,
    Step,
    Trim,
    Viewport,
    read_manifest,
)

FIXTURES = Path(__file__).parent / "fixtures"

HEADER = "version: 1\nbuild: _site\noutput: images\nshots:\n"
VALID_SHOT = "  - {name: a, source: a.html, kind: html}\n"


def write(tmp_path: Path, shots: str, header: str = HEADER) -> Path:
    """Write a manifest with the given shots block and return its path."""
    path = tmp_path / "shashin.yml"
    path.write_text(header + shots, encoding="utf-8")
    return path


def fails(path: Path) -> str:
    """Read a manifest that must fail and return the error message."""
    with pytest.raises(SystemExit) as error:
        read_manifest(path)
    return str(error.value)


def test_reads_valid_manifest() -> None:
    path = FIXTURES / "manifest-valid.yml"
    manifest = read_manifest(path)
    folder = FIXTURES.resolve()
    assert isinstance(manifest, Manifest)
    assert manifest.path == path.resolve()
    assert manifest.root == folder.parent
    assert manifest.build == folder / "_site"
    assert manifest.output == folder / "images"
    assert manifest.base_path == "/quarto-atelier"
    assert manifest.fonts == (str(folder.parent / "_extensions/atelier/fonts"),)
    assert manifest.inputs == (folder.parent / "_extensions", folder / "_samples")
    assert manifest.shots == (
        Shot(
            name="docs-navbar-light",
            source="demos/docs-navbar/get-started.html",
            kind="html",
            target="page",
            scheme="light",
            viewport=Viewport(1440, 900),
            trim=None,
            steps=(),
        ),
        Shot(
            name="workshop-exercise-html",
            source="samples/blocks.html",
            kind="html",
            target=".atelier-exercise",
            scheme="dark",
            viewport=Viewport(1200, 800),
            trim=None,
            steps=(),
        ),
        Shot(
            name="formats-slide-section",
            source="samples/slides.html",
            kind="revealjs",
            target="#/1",
            scheme="light",
            viewport=Viewport(1280, 720),
            trim=None,
            steps=(),
        ),
        Shot(
            name="formats-typst-cover",
            source="samples/report-full.typ",
            kind="typst",
            target="1",
            scheme=None,
            viewport=None,
            trim=Trim(margin=24, header=0, footer=0),
            steps=(),
        ),
        Shot(
            name="formats-pdf-page",
            source="samples/report.pdf",
            kind="pdf",
            target="2",
            scheme=None,
            viewport=None,
            trim=Trim(margin=10, header=87, footer=87),
            steps=(),
        ),
        Shot(
            name="formats-docx-page",
            source="samples/report.docx",
            kind="docx",
            target="1",
            scheme=None,
            viewport=None,
            trim=None,
            steps=(),
        ),
        Shot(
            name="formats-pptx-slide",
            source="samples/slides.pptx",
            kind="pptx",
            target="3",
            scheme=None,
            viewport=None,
            trim=None,
            steps=(),
        ),
        Shot(
            name="docs-navbar-menu",
            source="demos/docs-navbar/get-started.html",
            kind="video",
            target="page",
            scheme="light",
            viewport=Viewport(1440, 900),
            trim=None,
            steps=(
                Step("wait", 500),
                Step("click", "#navbar-toggle"),
                Step("press", "Escape"),
                Step("scroll", 400),
            ),
        ),
    )


def test_defaults_of_optional_top_keys(tmp_path: Path) -> None:
    manifest = read_manifest(write(tmp_path, VALID_SHOT))
    assert manifest.base_path == ""
    assert manifest.fonts == ()
    assert manifest.inputs == ()


@pytest.mark.parametrize("name", ["page.png", "report-v1.2", "docs/page", "docs\\page"])
def test_names_have_no_extension_or_slash(tmp_path: Path, name: str) -> None:
    message = fails(
        write(tmp_path, f"  - {{name: '{name}', source: a.html, kind: html}}\n")
    )
    assert name in message
    assert "`name`" in message
    assert "no dot and no slash" in message


def test_rejects_unknown_kind(tmp_path: Path) -> None:
    path = write(tmp_path, "  - {name: odd-shot, source: a.html, kind: gif}\n")
    message = fails(path)
    assert str(path) in message
    assert "odd-shot" in message
    assert "`kind`" in message


def test_rejects_duplicate_name(tmp_path: Path) -> None:
    message = fails(
        write(
            tmp_path,
            "  - {name: twice, source: a.html, kind: html}\n"
            "  - {name: twice, source: b.html, kind: html}\n",
        )
    )
    assert "twice" in message
    assert "already" in message


def test_rejects_scheme_on_typst(tmp_path: Path) -> None:
    message = fails(
        write(tmp_path, "  - {name: cover, source: a.typ, kind: typst, scheme: dark}\n")
    )
    assert "cover" in message
    assert "`scheme`" in message


def test_rejects_steps_on_a_paged_shot(tmp_path: Path) -> None:
    message = fails(
        write(
            tmp_path,
            "  - {name: cover, source: a.typ, kind: typst, steps: [{wait: 10}]}\n",
        )
    )
    assert "cover" in message
    assert "`steps`" in message


@pytest.mark.parametrize(
    ("kind", "source"), [("html", "a.html"), ("revealjs", "a.html")]
)
def test_reads_steps_on_html_and_revealjs(
    tmp_path: Path, kind: str, source: str
) -> None:
    manifest = read_manifest(
        write(
            tmp_path,
            f"  - {{name: page, source: {source}, kind: {kind}, "
            "steps: [{click: '#go'}, {press: Enter}]}\n",
        )
    )

    assert manifest.shots[0].steps == (Step("click", "#go"), Step("press", "Enter"))


def test_reads_the_text_alternative_of_a_video(tmp_path: Path) -> None:
    manifest = read_manifest(
        write(
            tmp_path,
            "  - name: clip\n"
            "    source: a.html\n"
            "    kind: video\n"
            "    aria-label: ' The menu opens. '\n"
            "    description: The menu slides in from the left.\n"
            "    transcript: No speech.\n",
        )
    )

    shot = manifest.shots[0]
    assert shot.aria_label == "The menu opens."
    assert shot.description == "The menu slides in from the left."
    assert shot.transcript == "No speech."


def test_text_alternative_is_optional(tmp_path: Path) -> None:
    manifest = read_manifest(
        write(tmp_path, "  - {name: clip, source: a.html, kind: video}\n")
    )

    shot = manifest.shots[0]
    assert (shot.aria_label, shot.description, shot.transcript) == (None, None, None)


@pytest.mark.parametrize("key", ["aria-label", "description", "transcript"])
def test_rejects_text_alternative_on_a_still(tmp_path: Path, key: str) -> None:
    message = fails(
        write(tmp_path, f"  - {{name: page, source: a.html, kind: html, {key}: Hi}}\n")
    )
    assert "page" in message
    assert f"`{key}`" in message


def test_rejects_trim_on_html(tmp_path: Path) -> None:
    message = fails(
        write(tmp_path, "  - {name: page, source: a.html, kind: html, trim: true}\n")
    )
    assert "`trim`" in message


@pytest.mark.parametrize(
    ("shot", "field"),
    [
        ("{name: '', source: a.html, kind: html}", "name"),
        ("{name: page, source: '', kind: html}", "source"),
        ("{name: page, source: a.html, kind: html, target: ''}", "target"),
        ("{name: page, source: a.html}", "kind"),
        ("{name: page, source: a.html, kind: video, aria-label: ' '}", "aria-label"),
        ("{name: page, source: a.html, kind: video, transcript: 3}", "transcript"),
    ],
)
def test_rejects_empty_field(tmp_path: Path, shot: str, field: str) -> None:
    message = fails(write(tmp_path, f"  - {shot}\n"))
    assert f"`{field}`" in message


def test_rejects_empty_top_field(tmp_path: Path) -> None:
    header = HEADER.replace("build: _site", "build: ''")
    message = fails(write(tmp_path, VALID_SHOT, header))
    assert "`build`" in message


@pytest.mark.parametrize(
    "shot",
    [
        "{name: page, source: a.html, kind: html, colour: red}",
        "{name: page, source: a.html, kind: html, viewport: {width: 1, height: 1, depth: 1}}",
        "{name: page, source: a.typ, kind: typst, trim: {margin: 1, left: 2}}",
        "{name: page, source: a.html, kind: video, steps: [{hover: a}]}",
    ],
)
def test_rejects_unknown_key(tmp_path: Path, shot: str) -> None:
    message = fails(write(tmp_path, f"  - {shot}\n"))
    assert "page" in message
    assert "unknown" in message


def test_rejects_unknown_top_key(tmp_path: Path) -> None:
    header = HEADER.replace("shots:", "browser: chrome\nshots:")
    message = fails(write(tmp_path, VALID_SHOT, header))
    assert "browser" in message


@pytest.mark.parametrize("version", ["2", "'1'", "true"])
def test_rejects_wrong_version(tmp_path: Path, version: str) -> None:
    header = HEADER.replace("version: 1", f"version: {version}")
    message = fails(write(tmp_path, VALID_SHOT, header))
    assert "`version`" in message


@pytest.mark.parametrize(
    ("shot", "field"),
    [
        ("{name: deck, source: a.html, kind: revealjs, target: '1'}", "target"),
        ("{name: deck, source: a.typ, kind: typst, target: '0'}", "target"),
        ("{name: deck, source: a.pdf, kind: pdf, target: first}", "target"),
        ("{name: deck, source: a.html, kind: video, target: .menu}", "target"),
        (
            "{name: deck, source: a.html, kind: html, viewport: {width: 0, height: 9}}",
            "viewport",
        ),
        (
            "{name: deck, source: a.typ, kind: typst, viewport: {width: 9, height: 9}}",
            "viewport",
        ),
        ("{name: deck, source: a.typ, kind: typst, trim: {margin: -1}}", "trim"),
        ("{name: deck, source: a.html, kind: video, steps: [{wait: -5}]}", "steps"),
        (
            "{name: deck, source: a.html, kind: video, steps: [{click: a, wait: 5}]}",
            "steps",
        ),
        ("{name: deck, source: a.html, kind: html, scheme: sepia}", "scheme"),
    ],
)
def test_rejects_bad_value(tmp_path: Path, shot: str, field: str) -> None:
    message = fails(write(tmp_path, f"  - {shot}\n"))
    assert "deck" in message
    assert f"`{field}`" in message


def test_rejects_input_outside_root(tmp_path: Path) -> None:
    header = HEADER.replace("shots:", "inputs: [../elsewhere]\nshots:")
    message = fails(write(tmp_path, VALID_SHOT, header))
    assert "`inputs`" in message


def test_rejects_file_that_is_not_yaml(tmp_path: Path) -> None:
    path = tmp_path / "shashin.yml"
    path.write_text("shots: [\n", encoding="utf-8")
    assert str(path) in fails(path)


def test_rejects_missing_file(tmp_path: Path) -> None:
    path = tmp_path / "missing.yml"
    assert str(path) in fails(path)


def test_paths_resolve_against_the_manifest_folder(tmp_path: Path) -> None:
    folder = tmp_path / "docs"
    folder.mkdir()
    header = (
        "version: 1\nroot: ..\nbuild: _site\noutput: ../images\n"
        "fonts: ['fonts/*.ttf']\ninputs: [_samples, ../src]\nshots:\n"
    )
    manifest = read_manifest(write(folder, VALID_SHOT, header))
    assert manifest.root == tmp_path.resolve()
    assert manifest.build == folder.resolve() / "_site"
    assert manifest.output == tmp_path.resolve() / "images"
    assert manifest.fonts == (str(folder.resolve() / "fonts/*.ttf"),)
    assert manifest.inputs == (
        folder.resolve() / "_samples",
        tmp_path.resolve() / "src",
    )


def test_root_defaults_to_the_manifest_folder(tmp_path: Path) -> None:
    manifest = read_manifest(write(tmp_path, VALID_SHOT))
    assert manifest.root == tmp_path.resolve()


def test_reader_does_not_need_built_files(tmp_path: Path) -> None:
    manifest = read_manifest(
        write(tmp_path, "  - {name: a, source: none/a.html, kind: html}\n")
    )
    assert not (manifest.build / "none" / "a.html").exists()


def test_fields_describe_every_key() -> None:
    names = [name for name, _ in FIELDS]
    assert len(names) == len(set(names))
    for key in (
        "version",
        "root",
        "build",
        "output",
        "base-path",
        "fonts",
        "inputs",
        "shots",
    ):
        assert key in names
    for key in (
        "name",
        "source",
        "kind",
        "target",
        "scheme",
        "viewport",
        "trim",
        "steps",
        "aria-label",
        "description",
        "transcript",
    ):
        assert f"shots.{key}" in names
    assert all(description.endswith(".") for _, description in FIELDS)


def test_rejects_file_that_is_not_utf8(tmp_path: Path) -> None:
    path = tmp_path / "shashin.yml"
    path.write_bytes(b"version: 1\nbuild: caf\xe9\n")
    message = fails(path)
    assert str(path) in message
    assert "UTF-8" in message


def test_rejects_base_path_without_leading_slash(tmp_path: Path) -> None:
    header = HEADER.replace("shots:", "base-path: quarto\nshots:")
    assert "`base-path`" in fails(write(tmp_path, VALID_SHOT, header))


def test_strips_trailing_slash_of_base_path(tmp_path: Path) -> None:
    header = HEADER.replace("shots:", "base-path: /x/\nshots:")
    assert read_manifest(write(tmp_path, VALID_SHOT, header)).base_path == "/x"


@pytest.mark.parametrize(
    "header", ["version: 1\nbuild: _site\noutput: images\n", HEADER]
)
def test_rejects_missing_or_empty_shots(tmp_path: Path, header: str) -> None:
    assert "`shots`" in fails(write(tmp_path, "", header))


def test_rejects_document_that_is_not_a_mapping(tmp_path: Path) -> None:
    path = write(tmp_path, "", "- version: 1\n")
    assert str(path) in fails(path)


def test_rejects_names_that_differ_only_in_case(tmp_path: Path) -> None:
    message = fails(
        write(
            tmp_path,
            "  - {name: Page, source: a.html, kind: html}\n"
            "  - {name: page, source: b.html, kind: html}\n",
        )
    )
    assert "Page" in message
    assert "page" in message


def test_null_optional_field_takes_its_default(tmp_path: Path) -> None:
    header = HEADER.replace("shots:", "root:\nshots:")
    shot = "  - {name: a, source: a.html, kind: html, target: null, scheme: null}\n"
    manifest = read_manifest(write(tmp_path, shot, header))
    assert manifest.root == tmp_path.resolve()
    assert manifest.shots[0].target == "page"
    assert manifest.shots[0].scheme == "light"


@pytest.mark.parametrize("step", ["{scroll: fast}", "{click: 5}", "{press: ''}"])
def test_rejects_bad_step_value(tmp_path: Path, step: str) -> None:
    shot = f"  - {{name: clip, source: a.html, kind: video, steps: [{step}]}}\n"
    message = fails(write(tmp_path, shot))
    assert "clip" in message
    assert "`steps`" in message


def test_trim_false_means_no_crop(tmp_path: Path) -> None:
    shot = "  - {name: cover, source: a.typ, kind: typst, trim: false}\n"
    assert read_manifest(write(tmp_path, shot)).shots[0].trim is None


@pytest.mark.parametrize(
    ("text", "key"),
    [
        ("  - name: a\n    source: a.html\n    kind: html\n    kind: pdf\n", "kind"),
        (VALID_SHOT + "shots:\n" + VALID_SHOT, "shots"),
    ],
)
def test_rejects_duplicate_key(tmp_path: Path, text: str, key: str) -> None:
    path = write(tmp_path, text)
    message = fails(path)
    assert str(path) in message
    assert key in message
    assert "more than once" in message


@pytest.mark.parametrize(
    "source", ["../secret.pdf", "/tmp/a.html", "demos/../../a.html"]
)
def test_rejects_source_outside_build(tmp_path: Path, source: str) -> None:
    message = fails(
        write(tmp_path, f"  - {{name: page, source: '{source}', kind: html}}\n")
    )
    assert "page" in message
    assert "`source`" in message
