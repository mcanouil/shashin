"""Move captured files into the output folder."""

import shutil
from collections.abc import Sequence
from pathlib import Path

from shashin.digest import DIGEST_FILE, write_digest
from shashin.manifest import Manifest, Shot

MEDIA_SUFFIXES = (".png", ".mp4")
SIDECAR_SUFFIX = ".json"


def expected_file(shot: Shot) -> str:
    """Return the file name of a shot: `<name>.png`, or `<name>.mp4` for a video."""
    return f"{shot.name}.{'mp4' if shot.kind == 'video' else 'png'}"


def sidecar_file(shot: Shot) -> str:
    """Return the file name of the JSON sidecar of a video: `<name>.json`."""
    return f"{shot.name}{SIDECAR_SUFFIX}"


def shot_files(shot: Shot) -> tuple[str, ...]:
    """Return the file names that a shot makes: its image, or its video and sidecar."""
    if shot.kind == "video":
        return (expected_file(shot), sidecar_file(shot))
    return (expected_file(shot),)


def unlisted_media(manifest: Manifest) -> list[str]:
    """Return the sorted names of the media in the output folder that no shot names.

    The media are the images, the videos, and the sidecar of each such video.
    Another JSON file is not a sidecar, so it is never listed.
    """
    output = manifest.output
    if not output.is_dir():
        return []
    named = {name for s in manifest.shots for name in shot_files(s)}
    media = [
        file
        for file in output.iterdir()
        if file.is_file() and file.suffix in MEDIA_SUFFIXES and file.name not in named
    ]
    sidecars = [
        file.with_suffix(SIDECAR_SUFFIX)
        for file in media
        if file.suffix == ".mp4" and file.with_suffix(SIDECAR_SUFFIX).is_file()
    ]
    return sorted(file.name for file in media + sidecars)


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
        staging: Folder with the files of each shot, as `shot_files` names them.
        manifest: The manifest, whose `output` receives the files.
        shots: The shots of the run.
        digest: The input digest of a full run, or `None` for a partial run.
            A digest is written to `inputs.sha256`. Images and videos that no
            shot names are deleted only when the output folder already held
            `inputs.sha256`, which marks a folder that shashin owns.

    Raises:
        SystemExit: A shot has no file in staging. Nothing is moved then.
    """
    missing = [
        s.name
        for s in shots
        if not all((staging / name).is_file() for name in shot_files(s))
    ]
    if missing:
        raise SystemExit(
            f"No file was captured for {', '.join(missing)}, so nothing was "
            f"replaced. Look in {staging} and capture the shot again."
        )
    output = manifest.output
    owned = (output / DIGEST_FILE).is_file()
    output.mkdir(parents=True, exist_ok=True)
    for shot in shots:
        for name in shot_files(shot):
            shutil.move(staging / name, output / name)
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
    count = sum(len(shot_files(shot)) for shot in shots)
    print(f"[shashin] {count} file{'' if count == 1 else 's'} in {output}")
