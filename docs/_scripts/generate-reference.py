#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["shashin"]
#
# [tool.uv.sources]
# shashin = { path = "../.." }
# ///
"""Write the generated reference pages of the documentation site.

`reference/commands.qmd` comes from the `argparse` help of the command line.
`reference/manifest.qmd` comes from `shashin.manifest.FIELDS`.
Run the script again after a change to either, and commit the pages.
"""

import argparse
from pathlib import Path

from shashin.cli import build_parser
from shashin.manifest import FIELDS

REFERENCE = Path(__file__).parent.parent / "reference"


def _subparsers() -> argparse._SubParsersAction:
    """Return the action that holds the commands of the command line."""
    return next(
        action
        for action in build_parser()._actions
        if isinstance(action, argparse._SubParsersAction)
    )


def command_parsers() -> dict[str, argparse.ArgumentParser]:
    """Return the parser of each command, in the order of the help."""
    return dict(_subparsers().choices)


def _cell(text: str) -> str:
    """Escape a table cell."""
    return " ".join(text.split()).replace("|", "\\|")


def _usage(command: argparse.ArgumentParser) -> str:
    """Return the usage line of a command on one line."""
    usage = command.format_usage().removeprefix("usage: ")
    return " ".join(usage.split())


def commands_page() -> str:
    """Return the text of `reference/commands.qmd`."""
    lines = [
        "---",
        'title: "Commands"',
        'subtitle: "The shashin command line."',
        'description: "Every command of shashin with its usage, its arguments and its options."',
        "---",
        "",
        "This page is generated from the help of the command line by `_scripts/generate-reference.py`.",
        "The exit code is 0 when the command succeeds, 1 when it fails, and 2 for a usage error.",
        "When a manifest or a capture step stops the run, the message goes to the standard error with the prefix `shashin: `.",
        "`check` writes one `missing:` line to the standard output for each tool that it cannot find.",
        "`compare` and `digest --check` write their messages to the standard error with no prefix.",
        "",
    ]
    for name, command in command_parsers().items():
        arguments = [
            action
            for action in command._actions
            if not isinstance(action, argparse._HelpAction)
        ]
        lines += [
            f"## `shashin {name}`",
            "",
            _summary(name),
            "",
            "```{.text filename=usage}",
            _usage(command),
            "```",
            "",
            "| Argument | Description |",
            "| --- | --- |",
        ]
        for action in arguments:
            flag = ", ".join(action.option_strings) or action.dest
            if action.metavar and action.option_strings:
                flag = f"{flag} {action.metavar}"
            lines.append(f"| `{flag}` | {_cell(action.help or '')} |")
        lines += [
            "",
            f': Arguments of `shashin {name}`. {{.striped .hover tbl-colwidths="[30,70]"}}',
            "",
        ]
    return "\n".join(lines)


def _summary(name: str) -> str:
    """Return the one-line help of a command."""
    return next(
        choice.help or ""
        for choice in _subparsers()._choices_actions
        if choice.dest == name
    )


def manifest_page() -> str:
    """Return the text of `reference/manifest.qmd`."""
    lines = [
        "---",
        'title: "Manifest"',
        'subtitle: "The keys of the YAML manifest."',
        'description: "Every key of the shashin manifest and of its shots, with its meaning and its default."',
        "---",
        "",
        "This page is generated from `FIELDS` in `shashin.manifest` by `_scripts/generate-reference.py`.",
        "Every path is relative to the folder of the manifest.",
        "",
        "| Key | Description |",
        "| --- | --- |",
    ]
    for name, description in FIELDS:
        lines.append(f"| `{name}` | {_cell(description)} |")
    lines += ["", ': Manifest keys. {.striped .hover tbl-colwidths="[22,78]"}', ""]
    return "\n".join(lines)


def main() -> None:
    """Write the two pages."""
    REFERENCE.mkdir(exist_ok=True)
    (REFERENCE / "commands.qmd").write_text(commands_page())
    (REFERENCE / "manifest.qmd").write_text(manifest_page())


if __name__ == "__main__":
    main()
