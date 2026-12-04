"""Move captured files into the output folder."""

import shutil
from collections.abc import Sequence
from pathlib import Path

from shashin.digest import DIGEST_FILE, write_digest
from shashin.manifest import Manifest, Shot

MEDIA_SUFFIXES = (".png", ".mp4")


def expected_file(shot: Shot) -> str:
    """Return the file name of a shot: `<name>.png`, or `<name>.mp4` for a video."""
    return f"{shot.name}.{'mp4' if shot.kind == 'video' else 'png'}"


def unlisted_media(manifest: Manifest) -> list[str]:
    """Return the sorted names of the images and videos in the output folder that no shot names."""
    output = manifest.output
    if not output.is_dir():
        return []
    named = {expected_file(s) for s in manifest.shots}
    return sorted(
        file.name
        for file in output.iterdir()
        if file.is_file() and file.suffix in MEDIA_SUFFIXES and file.name not in named
    )


def warn_before_owning(manifest: Manifest, unlisted: Sequence[str]) -> None:
    """Tell the author that the next full run removes media that no shot names.

    Args:
        manifest: The manifest, whose output folder is about to get `inputs.sha256`.
        unlisted: The result of `unlisted_media`.
    """
    if unlisted:
        print(
            f"[shashin] Kept {', '.join(unlisted)} this time. "
            f"{manifest.output} now holds {DIGEST_FILE}, so shashin owns it "
            "and the next full run removes them. Move them elsewhere first."
        )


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
    unlisted = unlisted_media(manifest)
    if digest is None:
        if unlisted:
            print(f"[shashin] Partial run: left {', '.join(unlisted)} alone.")
    else:
        if owned:
            for name in unlisted:
                (output / name).unlink()
                print(f"[shashin] Removed {name}, which no shot names.")
        else:
            warn_before_owning(manifest, unlisted)
        write_digest(output, digest)
    count = len(shots)
    print(f"[shashin] {count} file{'' if count == 1 else 's'} in {output}")
