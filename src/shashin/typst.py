"""Capture Typst pages as PNG images, and trim page images."""

import glob
import re
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path

from PIL import Image, ImageChops

from shashin.manifest import Manifest, Shot, Trim, check_sources
from shashin.publish import expected_file

PPI = 110
FONT_WARNING = re.compile(r"unknown font family:?\s*([^\n]*)")
QUARTO_MINIMUM = (1, 12, 1)
QUARTO_INSTALL = (
    "Install Quarto 1.12.1 or newer from https://quarto.org/docs/get-started/, "
    "then run the command again."
)


def require_quarto() -> None:
    """Make sure that `quarto` is on `PATH` and is version 1.12.1 or newer.

    Raises:
        SystemExit: Quarto is missing, older, or prints no version.
    """
    found = shutil.which("quarto")
    if found is None:
        raise SystemExit(
            f"Typst pages need Quarto, and `quarto` is not on PATH. {QUARTO_INSTALL}"
        )
    printed = subprocess.run(
        [found, "--version"], capture_output=True, text=True, check=False
    ).stdout.strip()
    match = re.match(r"(\d+)\.(\d+)\.(\d+)", printed)
    if match is None:
        raise SystemExit(
            f"Typst pages need Quarto, and {found} --version printed {printed!r}. "
            f"{QUARTO_INSTALL}"
        )
    if tuple(int(part) for part in match.groups()) < QUARTO_MINIMUM:
        raise SystemExit(
            f"Typst pages need Quarto 1.12.1 or newer, and {found} is {printed}. "
            f"{QUARTO_INSTALL}"
        )


def expand_fonts(manifest: Manifest) -> list[Path]:
    """Return the font folders of the manifest, with every glob expanded.

    Args:
        manifest: The manifest, whose `fonts` hold absolute paths or globs.

    Returns:
        The folders that exist, in sorted order for each entry.

    Raises:
        SystemExit: An entry matches no folder.
    """
    folders: list[Path] = []
    for pattern in manifest.fonts:
        found = [
            Path(match)
            for match in sorted(glob.glob(pattern, recursive=True))
            if Path(match).is_dir()
        ]
        if not found:
            raise SystemExit(
                f"{manifest.path}: the `fonts` entry {pattern} matches no folder. "
                "Fix the path, or remove the entry."
            )
        folders.extend(found)
    return folders


def compile_command(
    typ: Path, page: int, out: Path, fonts: Sequence[Path]
) -> list[str]:
    """Build the `quarto typst compile` command for one page.

    The root is the folder of the source, because Typst refuses a source
    outside its root and the build folder can be anywhere.
    """
    command = [
        "quarto",
        "typst",
        "compile",
        str(typ),
        str(out),
        "--format",
        "png",
        "--pages",
        str(page),
        "--ppi",
        str(PPI),
        "--root",
        str(typ.parent),
    ]
    for folder in fonts:
        command += ["--font-path", str(folder)]
    return command


def capture_typst(manifest: Manifest, shots: Sequence[Shot], staging: Path) -> None:
    """Compile one page of each `typst` shot to `<name>.png` in staging.

    Args:
        manifest: The manifest, whose build folder holds the `.typ` sources.
        shots: The shots to capture. Every shot must have the `typst` kind.
        staging: The folder that receives the images. A shot with `trim` is
            cropped in place.

    Raises:
        SystemExit: A shot is not a Typst shot, a source is missing, the
            compile fails, or Typst does not find a font and would use a
            fallback font. The message names the shot.
    """
    check_sources(manifest, shots, "typst")
    fonts = expand_fonts(manifest)
    for shot in shots:
        source = manifest.build / shot.source
        out = staging / expected_file(shot)
        page = int(shot.target)
        try:
            result = subprocess.run(
                compile_command(source, page, out, fonts),
                capture_output=True,
                text=True,
                check=False,
            )
        except FileNotFoundError as error:
            raise SystemExit(
                f"Shot {shot.name}: `quarto` is not installed. "
                "Install Quarto 1.12.1 or newer and run the capture again."
            ) from error
        log = f"{result.stdout}{result.stderr}"
        missing = FONT_WARNING.search(log)
        if missing:
            raise SystemExit(
                f"Shot {shot.name}: Typst does not find the font "
                f"{missing.group(1).strip()!r}. Add its folder to `fonts` "
                "in the manifest."
            )
        if result.returncode != 0 or not out.is_file():
            raise SystemExit(
                f"Shot {shot.name}: quarto typst compile {source.name}, "
                f"page {page}:\n{log}"
            )
        if shot.trim is not None:
            trim(out, shot.trim, page)


def trim(path: Path, spec: Trim, page: int) -> None:
    """Crop a PNG to the rows that differ from its top-left corner.

    The crop keeps the full width, so trimmed pages of one size show their
    content at the same scale.

    Args:
        path: The PNG to crop in place.
        spec: The margin to keep above and below the content, the header
            band to leave out after page 1, and the footer band to leave out.
        page: The page number. Page 1 has no header band.

    Raises:
        SystemExit: The bands leave no body, or every pixel between them has
            the colour of the top-left corner of the body.
    """
    header = spec.header if page > 1 else 0
    footer = spec.footer
    with Image.open(path) as image:
        if header + footer >= image.height:
            raise SystemExit(
                f"{path}: a header of {header} and a footer of {footer} pixels "
                f"leave nothing of a page {image.height} pixels high."
            )
        rgb = _flatten(image)
        corner = Image.new("RGB", rgb.size, rgb.getpixel((0, header)))
        body = (0, header, rgb.width, rgb.height - footer)
        box = ImageChops.difference(rgb, corner).crop(body).getbbox()
        if box is None:
            raise SystemExit(f"{path} is blank: there is nothing to trim to.")
        _, top, _, bottom = box
        cropped = image.crop(
            (
                0,
                max(header + top - spec.margin, header),
                image.width,
                min(header + bottom + spec.margin, image.height - footer),
            )
        )
    cropped.save(path)


def _flatten(image: Image.Image) -> Image.Image:
    """Return the image as RGB, with any transparency shown on white."""
    rgba = image.convert("RGBA")
    flat = Image.new("RGBA", rgba.size, "white")
    return Image.alpha_composite(flat, rgba).convert("RGB")
