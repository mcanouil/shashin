"""Move captured files into the output folder."""

import shutil
from collections.abc import Sequence
from pathlib import Path

from shashin.digest import DIGEST_FILE
from shashin.manifest import Manifest, Shot

MEDIA_SUFFIXES = (".png", ".mp4")


def expected_file(shot: Shot) -> str:
    """Return the file name of a shot: `<name>.png`, or `<name>.mp4` for a video."""
    return f"{shot.name}.{'mp4' if shot.kind == 'video' else 'png'}"


def publish(
    staging: Path,
    manifest: Manifest,
    shots: Sequence[Shot],
    digest: str | None,
) -> None:
    """Move the staged files of the selected shots into the output folder.

    Args:
        staging: Folder with one file for each shot.
        manifest: The manifest, whose `output` receives the files.
        shots: The shots of the run.
        digest: The input digest of a full run, or `None` for a partial run.
            A digest is written to `inputs.sha256`. Images and videos that no
            shot names are deleted only when the output folder already held
            `inputs.sha256`, which marks a folder that shashin owns.

    Raises:
        SystemExit: A shot has no file in staging. Nothing is moved then.
    """
    missing = [s.name for s in shots if not (staging / expected_file(s)).is_file()]
    if missing:
        raise SystemExit(
            f"No file was captured for {', '.join(missing)}, so nothing was "
            f"replaced. Look in {staging} and capture the shot again."
        )
    output = manifest.output
    owned = (output / DIGEST_FILE).is_file()
    output.mkdir(parents=True, exist_ok=True)
    for shot in shots:
        shutil.move(staging / expected_file(shot), output / expected_file(shot))
    if digest is not None:
        known = {expected_file(shot) for shot in manifest.shots}
        unlisted = sorted(
            file.name
            for file in output.iterdir()
            if file.suffix in MEDIA_SUFFIXES and file.name not in known
        )
        if owned:
            for name in unlisted:
                (output / name).unlink()
                print(f"[shashin] Removed {name}, which no shot names.")
        elif unlisted:
            print(
                f"[shashin] Kept {', '.join(unlisted)}: {output} has no "
                f"{DIGEST_FILE}, so shashin does not own it."
            )
        (output / DIGEST_FILE).write_text(f"{digest}\n", encoding="utf-8")
    else:
        selected = {expected_file(shot) for shot in shots}
        others = sorted(
            file.name
            for file in output.iterdir()
            if file.suffix in MEDIA_SUFFIXES and file.name not in selected
        )
        if others:
            print(
                f"[shashin] Partial run: kept {', '.join(others)} "
                f"and the digest in {output}."
            )
    print(f"[shashin] {len(shots)} files in {output}")
