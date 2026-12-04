"""Capture Word and PowerPoint pages through LibreOffice in a Docker container.

LibreOffice never runs on the host.
The container converts the document to a PDF, and `shashin.pdf` draws the page.
"""

import os
import shutil
import subprocess
import tempfile
from collections.abc import Sequence
from importlib.resources import as_file, files
from pathlib import Path

from shashin import __version__
from shashin.manifest import Manifest, Shot, check_sources
from shashin.pdf import rasterise_pdf
from shashin.publish import expected_file
from shashin.typst import trim

OFFICE_KINDS = ("docx", "pptx")
IMAGE_NAME = "shashin-office"
CONTAINER_HOME = "/tmp"
TMPFS = f"{CONTAINER_HOME}:rw,exec,mode=1777,size=512m"


def image_tag(version: str) -> str:
    """Return the Docker image tag for a version of the tool."""
    return f"{IMAGE_NAME}:{version}"


def require_docker() -> None:
    """Make sure that the `docker` command exists.

    Raises:
        SystemExit: Docker is not installed. The message says how to fix it.
    """
    if shutil.which("docker") is None:
        raise SystemExit(
            "Word and PowerPoint capture needs Docker, and `docker` is not on PATH. "
            "Please install Docker (https://docs.docker.com/get-started/get-docker/) "
            "and start it, then run the capture again."
        )


def require_docker_daemon() -> None:
    """Make sure that the `docker` command exists and that its daemon answers.

    Raises:
        SystemExit: Docker is not installed, or `docker info` fails.
    """
    require_docker()
    if subprocess.run(["docker", "info"], capture_output=True, check=False).returncode:
        raise SystemExit(
            "Word and PowerPoint capture needs the Docker daemon, "
            "and `docker info` failed. Start Docker, then run the capture again."
        )


def ensure_image(version: str) -> None:
    """Build the image of this version from the packaged Dockerfile if it is missing.

    Args:
        version: The version of the tool, which is the image tag.

    Raises:
        SystemExit: Docker is missing or stopped, or the build fails.
    """
    require_docker_daemon()
    tag = image_tag(version)
    found = subprocess.run(
        ["docker", "image", "inspect", tag], capture_output=True, check=False
    )
    if found.returncode == 0:
        return
    print(
        f"[shashin] Building the Docker image {tag}. "
        "This takes a few minutes the first time."
    )
    with as_file(files("shashin").joinpath("docker", "Dockerfile")) as dockerfile:
        built = subprocess.run(
            [
                "docker",
                "build",
                "--tag",
                tag,
                "--file",
                str(dockerfile),
                str(dockerfile.parent),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
    if built.returncode != 0:
        raise SystemExit(
            f"Building the Docker image {tag} failed.\n{built.stderr.strip()}\n"
            "Check that Docker is running and that it can reach the network, "
            "then run the capture again."
        )


def run_command(source: Path, workdir: Path, version: str) -> list[str]:
    """Return the `docker run` command that converts one document to a PDF.

    The container has no network and reads the source folder read-only.
    It runs as the host user, so the PDF is not owned by root.
    A `tmpfs` holds the `HOME` that LibreOffice needs for its profile.
    """
    return [
        "docker",
        "run",
        "--rm",
        "--network",
        "none",
        "--user",
        f"{os.getuid()}:{os.getgid()}",
        "--tmpfs",
        TMPFS,
        "--env",
        f"HOME={CONTAINER_HOME}",
        "--volume",
        f"{source.parent.resolve()}:/input:ro",
        "--volume",
        f"{workdir.resolve()}:/output",
        image_tag(version),
        f"/input/{source.name}",
    ]


def convert_to_pdf(source: Path, workdir: Path, version: str) -> Path:
    """Convert a Word or PowerPoint file to a PDF in `workdir`.

    Args:
        source: The `.docx` or `.pptx` file.
        workdir: The folder that receives the PDF.
        version: The version of the tool, which is the image tag.

    Returns:
        The path of the PDF, named after the source.

    Raises:
        SystemExit: The conversion fails or makes no PDF.
    """
    require_docker()
    command = run_command(source, workdir, version)
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    pdf = workdir / f"{source.stem}.pdf"
    if result.returncode != 0 or not pdf.is_file():
        raise SystemExit(
            f"LibreOffice could not convert {source}.\n"
            f"{(result.stderr or result.stdout).strip()}"
        )
    return pdf


def capture_office(
    manifest: Manifest,
    shots: Sequence[Shot],
    staging: Path,
    version: str = __version__,
) -> None:
    """Draw one page of each `docx` or `pptx` shot to `<name>.png` in staging.

    A document that several shots use is converted one time.

    Args:
        manifest: The manifest, whose build folder holds the sources.
        shots: The shots to capture.
        staging: The folder that receives the images. A shot with `trim` is
            cropped in place.
        version: The version of the tool, which is the image tag.

    Raises:
        SystemExit: A shot has another kind, a source is missing, Docker is
            missing, or a conversion fails. The message names the shot or the file.
    """
    check_sources(manifest, shots, *OFFICE_KINDS)
    if not shots:
        return
    ensure_image(version)
    with tempfile.TemporaryDirectory(prefix="shashin-office-") as work:
        pdfs: dict[str, Path] = {}
        for shot in shots:
            if shot.source not in pdfs:
                workdir = Path(work) / str(len(pdfs))
                workdir.mkdir()
                pdfs[shot.source] = convert_to_pdf(
                    manifest.build / shot.source, workdir, version
                )
            out = staging / expected_file(shot)
            page = int(shot.target)
            try:
                rasterise_pdf(pdfs[shot.source], page, out)
            except SystemExit as error:
                raise SystemExit(
                    f"Shot {shot.name} ({shot.source}), page {page}: {error}"
                ) from error
            if shot.trim is not None:
                trim(out, shot.trim, page)
