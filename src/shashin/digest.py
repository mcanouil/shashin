"""Digest of the files that the captured images depend on.

The digest covers the files that git tracks, so it is the same on macOS and
Linux, and the same in a clean clone and in a tree that holds rendered output.
"""

import hashlib
import os
import subprocess
from pathlib import Path

from shashin.manifest import Manifest

DIGEST_FILE = "inputs.sha256"


def _relative(path: Path, root: Path) -> Path:
    """Return `path` relative to `root`, or stop when it lies outside."""
    try:
        return path.resolve().relative_to(root.resolve())
    except ValueError:
        raise SystemExit(
            f"{path} is outside the root {root}. "
            "Move it under the root, or change `root` in the manifest."
        ) from None


def require_checkout(root: Path) -> None:
    """Stop unless `root` is inside a git checkout.

    Raises:
        SystemExit: git is missing, or `root` is not inside a checkout.
    """
    try:
        subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--is-inside-work-tree"],
            capture_output=True,
            check=True,
        )
    except FileNotFoundError:
        raise SystemExit(
            "The input digest needs git. Install git, then run the command again."
        ) from None
    except subprocess.CalledProcessError as error:
        raise SystemExit(
            f"The input digest needs a git checkout, and {root} is not inside one "
            f"(git said: {error.stderr.decode(errors='replace').strip()}). "
            "Run the command in a clone of the repository."
        ) from None


def _tracked_files(root: Path, inputs: list[Path]) -> list[Path]:
    """List the files under `inputs` that git tracks, relative to `root`."""
    require_checkout(root)
    if not inputs:
        return []
    try:
        result = subprocess.run(
            [
                "git",
                "--literal-pathspecs",
                "-C",
                str(root),
                "ls-files",
                "-z",
                "--cached",
                "--error-unmatch",
                "--",
                *(path.as_posix() for path in inputs),
            ],
            capture_output=True,
            check=True,
        )
    except subprocess.CalledProcessError as error:
        raise SystemExit(
            "An input matches no file that git tracks "
            f"(git said: {error.stderr.decode(errors='replace').strip()}). "
            "Fix `inputs` in the manifest, or run `git add` on the files."
        ) from None
    names = os.fsdecode(result.stdout).split("\0")
    return [Path(name) for name in names if name]


def input_digest(manifest: Manifest) -> str:
    """Return the SHA-256 digest of the inputs of a manifest.

    Args:
        manifest: The manifest whose `inputs` and file are digested.

    Returns:
        The hex digest of the POSIX path, relative to `manifest.root`, and the
        bytes of each tracked file under `manifest.inputs`, plus the manifest
        file itself, sorted by path, each with its length. Files under
        `manifest.output` never count, so the captures do not change the
        digest that they record. Files under `manifest.build` never count
        either, unless `manifest.build` is an input or holds one: a site can
        build in its source folder.

    Raises:
        SystemExit: An input or the manifest is outside `manifest.root`, or
            `manifest.root` is not inside a git checkout.
    """
    root = manifest.root
    wanted = [_relative(path, root) for path in manifest.inputs]
    manifest_file = _relative(manifest.path, root)
    build = manifest.build.resolve()
    builds_in_sources = any(
        path.resolve().is_relative_to(build) for path in manifest.inputs
    )
    skipped = (manifest.output.resolve(),) + (() if builds_in_sources else (build,))
    files = {
        file
        for file in _tracked_files(root, wanted)
        if (root / file).is_file()
        and not any((root / file).resolve().is_relative_to(d) for d in skipped)
    }
    files.add(manifest_file)
    digest = hashlib.sha256()
    for file in sorted(files, key=lambda f: f.as_posix()):
        name = file.as_posix().encode("utf-8")
        content = (root / file).read_bytes()
        digest.update(len(name).to_bytes(8, "big") + name)
        digest.update(len(content).to_bytes(8, "big") + content)
    return digest.hexdigest()


def write_digest(output: Path, digest: str) -> None:
    """Write a digest to `inputs.sha256` in an output folder, which it creates.

    Args:
        output: The output folder of the manifest.
        digest: The value of `input_digest`.
    """
    output.mkdir(parents=True, exist_ok=True)
    (output / DIGEST_FILE).write_text(f"{digest}\n", encoding="utf-8")


def committed_digest_is_current(manifest: Manifest) -> bool:
    """Tell whether the committed digest matches the current inputs.

    Args:
        manifest: The manifest whose output folder holds `inputs.sha256`.

    Returns:
        `False` when the file is missing, unreadable or differs from the
        current digest.

    Raises:
        SystemExit: As `input_digest`.
    """
    file = manifest.output / DIGEST_FILE
    if not file.is_file():
        return False
    try:
        committed = file.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return False
    return committed == input_digest(manifest)
