"""Tests of the generated reference pages of the documentation site."""

import importlib.util
from pathlib import Path
from types import ModuleType

from shashin.manifest import FIELDS

DOCS = Path(__file__).parent.parent / "docs"


def load_script() -> ModuleType:
    """Import `docs/_scripts/generate-reference.py`, whose name has a hyphen."""
    path = DOCS / "_scripts" / "generate-reference.py"
    spec = importlib.util.spec_from_file_location("generate_reference", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_reference_lists_every_command_and_field() -> None:
    script = load_script()
    commands = script.commands_page()
    manifest = script.manifest_page()
    for name in script.command_parsers():
        assert f"shashin {name}" in commands
    for name, description in FIELDS:
        assert f"`{name}`" in manifest
        assert description in manifest.replace("\\|", "|")


def test_committed_reference_pages_are_current() -> None:
    script = load_script()
    assert (DOCS / "reference" / "commands.qmd").read_text() == script.commands_page()
    assert (DOCS / "reference" / "manifest.qmd").read_text() == script.manifest_page()
