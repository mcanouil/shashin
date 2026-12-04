"""The `shashin` command line."""

import argparse
import sys
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path
from typing import get_args

from shashin.browser import find_browser, require_chromium
from shashin.compare import compare_folders
from shashin.digest import (
    DIGEST_FILE,
    committed_digest_is_current,
    input_digest,
    require_checkout,
    write_digest,
)
from shashin.manifest import (
    WEB_KINDS,
    Kind,
    Manifest,
    Shot,
    check_sources,
    read_manifest,
)
from shashin.office import OFFICE_KINDS, capture_office, require_docker_daemon
from shashin.pdf import capture_pdf
from shashin.publish import publish, unlisted_media, warn_before_owning
from shashin.typst import capture_typst, require_quarto
from shashin.video import capture_video, find_ffmpeg
from shashin.web import PAGE_KINDS, capture_web


def _failure(check: Callable[[], object]) -> str | None:
    """Run a check, and return its message when it stops."""
    try:
        check()
    except SystemExit as error:
        return str(error.code)
    return None


def prerequisites(
    kinds: set[Kind], explicit: str | None
) -> tuple[Path | None, list[str]]:
    """Find the browser, and list the missing tools that the kinds need.

    Args:
        kinds: The kinds of the shots to capture.
        explicit: The `--browser` path, or `None`.

    Returns:
        The browser path, or `None` for the Playwright download or when no kind
        needs a browser, and one message for each missing tool, with the
        command to run. The list is empty when every tool is there.
    """
    browser = None
    messages = []
    if kinds & set(WEB_KINDS):
        try:
            browser = find_browser(explicit)
        except SystemExit as error:
            messages.append(str(error.code))
        else:
            messages.append(_failure(lambda: require_chromium(browser)))
    if "video" in kinds:
        messages.append(_failure(find_ffmpeg))
    if kinds & set(OFFICE_KINDS):
        messages.append(_failure(require_docker_daemon))
    if "typst" in kinds:
        messages.append(_failure(require_quarto))
    return browser, [message for message in messages if message is not None]


def _select(manifest: Manifest, only: Sequence[str] | None) -> tuple[Shot, ...]:
    """Return the shots of the run, in manifest order."""
    if not only:
        return manifest.shots
    known = {shot.name for shot in manifest.shots}
    unknown = [name for name in only if name not in known]
    if unknown:
        raise SystemExit(
            f"{manifest.path}: no shot is named {', '.join(unknown)}. "
            "Use the `name` of a shot of the manifest."
        )
    return tuple(shot for shot in manifest.shots if shot.name in only)


def _capture(args: argparse.Namespace) -> int:
    read = read_manifest(Path(args.manifest))
    manifest = read
    if args.build is not None:
        manifest = replace(read, build=Path(args.build).resolve())
    shots = _select(manifest, args.only)
    check_sources(manifest, shots, *get_args(Kind))
    kinds = {shot.kind for shot in shots}
    browser, missing = prerequisites(kinds, args.browser)
    for message in missing:
        print(f"shashin: {message}", file=sys.stderr)
    if missing:
        return 1
    digest = None if args.only else input_digest(read)

    def of_kind(*wanted: Kind) -> list[Shot]:
        return [shot for shot in shots if shot.kind in wanted]

    with tempfile.TemporaryDirectory(prefix="shashin-") as folder:
        staging = Path(folder)
        if web := of_kind(*PAGE_KINDS):
            capture_web(manifest, web, browser, staging)
        if typst := of_kind("typst"):
            capture_typst(manifest, typst, staging)
        if pdf := of_kind("pdf"):
            capture_pdf(manifest, pdf, staging)
        if office := of_kind(*OFFICE_KINDS):
            capture_office(manifest, office, staging)
        if video := of_kind("video"):
            capture_video(manifest, video, browser, staging)
        publish(staging, manifest, shots, digest)
    return 0


def _digest(args: argparse.Namespace) -> int:
    manifest = read_manifest(Path(args.manifest))
    file = manifest.output / DIGEST_FILE
    if args.check:
        if committed_digest_is_current(manifest):
            print(f"[shashin] {file} is up to date.")
            return 0
        print(
            f"{file} is stale or missing: the inputs changed since the last capture. "
            f"Run `shashin capture {args.manifest}` and commit the result.",
            file=sys.stderr,
        )
        return 1
    digest = input_digest(manifest)
    if not file.is_file():
        warn_before_owning(manifest, unlisted_media(manifest))
    write_digest(manifest.output, digest)
    print(f"[shashin] Wrote {file}")
    return 0


def _compare(args: argparse.Namespace) -> int:
    messages = compare_folders(Path(args.baseline), Path(args.candidate))
    for message in messages:
        print(message, file=sys.stderr)
    if messages:
        return 1
    print("[shashin] The images match.")
    return 0


def _check(args: argparse.Namespace) -> int:
    manifest = read_manifest(Path(args.manifest))
    kinds = {shot.kind for shot in manifest.shots}
    _, missing = prerequisites(kinds, args.browser)
    checkout = _failure(lambda: require_checkout(manifest.root))
    if checkout is not None:
        missing.append(checkout)
    for message in missing:
        print(f"missing: {message}")
    if missing:
        return 1
    print("[shashin] Every prerequisite of the manifest is there.")
    return 0


def _add_browser_option(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--browser",
        metavar="PATH",
        help="The Chromium-based browser to use, before CHROME_PATH and the search.",
    )


def build_parser() -> argparse.ArgumentParser:
    """Build the parser of the command line.

    Returns:
        A new top-level parser with one subparser for each command, each with
        its handler attached. The reference generator of the documentation site
        reads the commands from it.
    """
    parser = argparse.ArgumentParser(
        prog="shashin",
        description="Capture rendered documents and pages as images and screencasts.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    capture = commands.add_parser(
        "capture", help="Capture the shots of a manifest into its output folder."
    )
    capture.add_argument("manifest", help="The YAML manifest.")
    capture.add_argument(
        "--only",
        nargs="+",
        metavar="NAME",
        help="Capture these shots only. The digest and other files stay as they are.",
    )
    _add_browser_option(capture)
    capture.add_argument(
        "--build",
        metavar="DIR",
        help="The folder of the rendered files, in place of `build` of the manifest.",
    )
    capture.set_defaults(handler=_capture)

    digest = commands.add_parser(
        "digest", help=f"Write the input digest to {DIGEST_FILE}."
    )
    digest.add_argument("manifest", help="The YAML manifest.")
    digest.add_argument(
        "--check",
        action="store_true",
        help=f"Write nothing, and exit 1 when {DIGEST_FILE} is stale or missing.",
    )
    digest.set_defaults(handler=_digest)

    compare = commands.add_parser(
        "compare", help="Compare the PNG images of two folders."
    )
    compare.add_argument("baseline", help="The folder of the reference images.")
    compare.add_argument("candidate", help="The folder of the images to check.")
    compare.set_defaults(handler=_compare)

    check = commands.add_parser(
        "check", help="List the missing tools that the shots of a manifest need."
    )
    check.add_argument("manifest", help="The YAML manifest.")
    _add_browser_option(check)
    check.set_defaults(handler=_check)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line.

    Args:
        argv: The arguments after the program name, or `None` for `sys.argv`.

    Returns:
        The exit code: 0 on success, 1 on a failure, which prints its message
        to standard error.

    Raises:
        SystemExit: The arguments are wrong (code 2), or `--help` was asked
            (code 0).
    """
    args = build_parser().parse_args(argv)
    try:
        return args.handler(args)
    except SystemExit as error:
        if error.code is None or isinstance(error.code, int):
            return error.code or 0
        print(f"shashin: {error.code}", file=sys.stderr)
        return 1
