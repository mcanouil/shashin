"""Compare two folders of images pixel by pixel."""

from dataclasses import dataclass
from functools import reduce
from pathlib import Path

from PIL import Image, ImageChops

CHANNEL_TOLERANCE = 16
SHARE_TOLERANCE = 0.005
SAME_BROWSER_HINT = (
    "Capture both folders with the same browser binary: "
    "set the same CHROME_PATH for both runs."
)


@dataclass(frozen=True)
class Difference:
    """The result of comparing two images.

    Attributes:
        same_size: Whether both images have the same width and height.
        differing: Share of pixels (0 to 1) that differ by more than the channel
            tolerance in at least one channel. It is 1.0 when the sizes differ.
    """

    same_size: bool
    differing: float


def compare_images(
    baseline: Path,
    candidate: Path,
    *,
    channel: int = CHANNEL_TOLERANCE,
) -> Difference:
    """Compare two images.

    Args:
        baseline: The reference image.
        candidate: The image to check.
        channel: A pixel counts as different when a channel differs by more than
            this value, out of 255.

    Returns:
        The size check and the share of differing pixels.

    Raises:
        OSError: A file cannot be read or decoded as an image. This includes
            `PIL.UnidentifiedImageError`.
    """
    with Image.open(baseline) as base, Image.open(candidate) as cand:
        if base.size != cand.size:
            return Difference(same_size=False, differing=1.0)
        delta = ImageChops.difference(base.convert("RGBA"), cand.convert("RGBA"))
        masks = [
            band.point(lambda v: 255 if v > channel else 0) for band in delta.split()
        ]
        merged = reduce(ImageChops.lighter, masks)
        count = merged.histogram()[255]
        return Difference(same_size=True, differing=count / (base.width * base.height))


def compare_folders(
    baseline: Path,
    candidate: Path,
    *,
    channel: int = CHANNEL_TOLERANCE,
    share: float = SHARE_TOLERANCE,
) -> list[str]:
    """Compare the PNG images of two folders.

    Other files, such as videos, are ignored.

    Args:
        baseline: Folder with the reference images.
        candidate: Folder with the images to check.
        channel: Channel tolerance of `compare_images`.
        share: Largest share of differing pixels (0 to 1) that still passes.

    Returns:
        One message for each file that is missing on either side, has another
        size, or has more differing pixels than the share tolerance.
        The list is empty when both folders match.

    Raises:
        SystemExit: A folder does not exist, or neither folder holds a `.png` file.
    """
    for folder in (baseline, candidate):
        if not folder.is_dir():
            raise SystemExit(f"{folder} is not a folder. Pass two existing folders.")
    names = {p.name for p in baseline.glob("*.png")} | {
        p.name for p in candidate.glob("*.png")
    }
    if not names:
        raise SystemExit(
            f"no .png file found in {baseline} or {candidate}. Run the capture first."
        )
    messages = []
    for name in sorted(names):
        base, cand = baseline / name, candidate / name
        if not base.is_file():
            messages.append(f"{name}: missing from the baseline folder {baseline}.")
        elif not cand.is_file():
            messages.append(f"{name}: missing from the candidate folder {candidate}.")
        else:
            try:
                result = compare_images(base, cand, channel=channel)
            except OSError as error:
                messages.append(
                    f"{name}: cannot read the image ({error}). Capture again."
                )
                continue
            if not result.same_size:
                messages.append(f"{name}: the image size differs. {SAME_BROWSER_HINT}")
            elif result.differing > share:
                messages.append(
                    f"{name}: {result.differing * 100:.6g}% of the pixels differ, "
                    f"more than {share * 100:.6g}%. {SAME_BROWSER_HINT}"
                )
    return messages
