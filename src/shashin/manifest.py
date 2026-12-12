"""Read and check the YAML manifest of shots.

The reader checks the fields only.
It does not look for the rendered files: the `capture` command does that.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Literal, cast, get_args

import yaml

Kind = Literal["html", "revealjs", "typst", "pdf", "docx", "pptx", "video"]
Scheme = Literal["light", "dark"]
Action = Literal["click", "press", "scroll", "wait"]

VERSION = 1
WEB_KINDS: tuple[Kind, ...] = ("html", "revealjs", "video")
PAGED_KINDS: tuple[Kind, ...] = ("typst", "pdf", "docx", "pptx")
TRIM_KEYS = ("margin", "header", "footer")
VIEWPORT_KEYS = ("width", "height")
TEXT_FIELDS = {
    "aria-label": "aria_label",
    "description": "description",
    "transcript": "transcript",
}


@dataclass(frozen=True)
class Step:
    """One action of a screencast, in the order of the manifest.

    `value` is a CSS selector for `click`, a key name for `press`, a distance
    in pixels for `scroll`, and a time in milliseconds for `wait`.
    """

    action: Action
    value: str | int


@dataclass(frozen=True)
class Trim:
    """The crop of a page image, in pixels.

    `margin` is the space kept around the content.
    `header` and `footer` are the bands at the top and the bottom of the page
    that the crop leaves out.
    """

    margin: int = 24
    header: int = 0
    footer: int = 0


@dataclass(frozen=True)
class Viewport:
    """The size of the browser window, in pixels."""

    width: int
    height: int


PAGE_VIEWPORT = Viewport(1440, 900)
DECK_VIEWPORT = Viewport(1280, 720)


@dataclass(frozen=True)
class Shot:
    """One image or one screencast of the manifest.

    `source` is the path of the rendered file, relative to the build folder.
    `target` is `page` or a CSS selector for `html`, `page` or a slide hash
    for `revealjs`, a page number as text for the paged kinds, and `page` for
    `video`.
    `scheme` and `viewport` are `None` for the paged kinds.
    `aria_label`, `description` and `transcript` are the text alternative of a
    `video`, and `None` when the manifest does not give them.
    """

    name: str
    source: str
    kind: Kind
    target: str
    scheme: Scheme | None
    viewport: Viewport | None
    trim: Trim | None
    steps: tuple[Step, ...]
    aria_label: str | None = None
    description: str | None = None
    transcript: str | None = None


@dataclass(frozen=True)
class Manifest:
    """A manifest file, with every path resolved against its folder."""

    path: Path
    root: Path
    build: Path
    output: Path
    base_path: str
    fonts: tuple[str, ...]
    inputs: tuple[Path, ...]
    shots: tuple[Shot, ...]


FIELDS: tuple[tuple[str, str], ...] = (
    ("version", "The version of the manifest format. It must be 1."),
    (
        "root",
        (
            "The repository root, from which the digest names the input files. "
            "The default is the manifest folder."
        ),
    ),
    ("build", "The folder of the rendered files. It is required."),
    (
        "output",
        (
            "The folder that receives the images, the videos and their sidecars. "
            "It is required."
        ),
    ),
    (
        "base-path",
        (
            "The URL prefix under which the build folder is served, for example "
            "`/my-site`. The default is empty."
        ),
    ),
    (
        "fonts",
        (
            "The font folders or globs for Typst pages, relative to the manifest folder. "
            "The default is empty."
        ),
    ),
    (
        "inputs",
        (
            "The files and folders, relative to the manifest folder and inside `root`, "
            "whose git-tracked files make the input digest. The manifest file is always "
            "part of the digest. The default is empty."
        ),
    ),
    (
        "shots",
        (
            "The list of shots. Each shot makes one image or one video. "
            "A video also makes its sidecar `<name>.json`."
        ),
    ),
    (
        "shots.name",
        (
            "The file name of the shot, with no extension, so no dot and no slash. "
            "It is required and unique, ignoring case."
        ),
    ),
    ("shots.source", "The rendered file, relative to `build`. It is required."),
    (
        "shots.kind",
        (
            "One of `html`, `revealjs`, `typst`, `pdf`, `docx`, `pptx` or `video`. "
            "It is required."
        ),
    ),
    (
        "shots.target",
        (
            "`page` or a CSS selector for `html`, `page` or a slide hash such as "
            "`#/1/2` for `revealjs`, a page number for `typst`, `pdf`, `docx` and "
            "`pptx`, and `page` for `video`. The default is `page`, or `1` for a "
            "page number."
        ),
    ),
    (
        "shots.scheme",
        (
            "`light` or `dark`, for `html`, `revealjs` and `video` only. "
            "The default is `light`."
        ),
    ),
    (
        "shots.viewport",
        (
            "The browser window as `{width, height}` in pixels, for `html`, "
            "`revealjs` and `video` only. "
            f"The default is {PAGE_VIEWPORT.width}x{PAGE_VIEWPORT.height}, or "
            f"{DECK_VIEWPORT.width}x{DECK_VIEWPORT.height} for `revealjs`."
        ),
    ),
    (
        "shots.trim",
        (
            "`true`, or `{margin, header, footer}` in pixels, to crop the page to "
            "its content, for `typst`, `pdf`, `docx` and `pptx` only. "
            f"`true` keeps a margin of {Trim.margin} and no header or footer band. "
            "The default is no crop."
        ),
    ),
    (
        "shots.steps",
        (
            "The actions of an `html`, `revealjs` or `video` shot, in order. "
            "A still is taken after the last action, once the page stops "
            "moving. Each item has one key: "
            "`click: <selector>`, `press: <key>`, `scroll: <pixels>` or "
            "`wait: <milliseconds>`. The default is no action."
        ),
    ),
    (
        "shots.aria-label",
        (
            "The short text alternative of a `video`, for `video` only. "
            "It goes into the sidecar `<name>.json` next to the MP4. "
            "The default is none."
        ),
    ),
    (
        "shots.description",
        (
            "The long description of a `video`, for `video` only. "
            "It goes into the sidecar `<name>.json`. The default is none."
        ),
    ),
    (
        "shots.transcript",
        (
            "The transcript of a `video`, as text or as the path of a file, for "
            "`video` only. It goes into the sidecar `<name>.json` as written: "
            "shashin does not read the file, so write the path as the page that "
            "shows the video expects it. The default is none."
        ),
    ),
)
TOP_KEYS = tuple(name for name, _ in FIELDS if "." not in name)
SHOT_KEYS = tuple(
    name.removeprefix("shots.") for name, _ in FIELDS if name.startswith("shots.")
)


class _ManifestLoader(yaml.SafeLoader):
    """A safe YAML loader that rejects a repeated key and drops a key with no value."""


def _construct_mapping(
    loader: _ManifestLoader, node: yaml.MappingNode
) -> dict[Any, Any]:
    loader.flatten_mapping(node)
    mapping: dict[Any, Any] = {}
    seen: set[Any] = set()
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=True)
        if key in seen:
            raise yaml.constructor.ConstructorError(
                None,
                None,
                f"the key {key!r} appears more than once",
                key_node.start_mark,
            )
        seen.add(key)
        value = loader.construct_object(value_node, deep=True)
        if value is not None:
            mapping[key] = value
    return mapping


_ManifestLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_mapping
)


def read_manifest(path: Path) -> Manifest:
    """Read a YAML manifest and check its fields.

    Args:
        path: The manifest file.

    A key with no value counts as a missing key, so it takes its default.

    Returns:
        The manifest, with every path resolved against the manifest folder.

    Raises:
        SystemExit: The file cannot be read, is not YAML, or has a field that
            is missing, unknown or wrong. The message names the file, the
            shot and the field.
    """
    path = path.resolve()
    try:
        data = yaml.load(path.read_text(encoding="utf-8"), Loader=_ManifestLoader)
    except OSError as error:
        raise SystemExit(
            f"{path}: cannot read the manifest ({error.strerror})."
        ) from error
    except UnicodeDecodeError as error:
        raise SystemExit(f"{path}: the manifest is not UTF-8 text.") from error
    except yaml.YAMLError as error:
        raise SystemExit(f"{path}: the manifest is not valid YAML.\n{error}") from error
    if not isinstance(data, dict):
        raise SystemExit(f"{path}: the manifest must be a mapping of keys.")

    where = str(path)
    _check_keys(data, TOP_KEYS, where)
    version = data.get("version")
    if type(version) is not int or version != VERSION:
        raise SystemExit(
            f"{where}: field `version` must be {VERSION}, not {version!r}."
        )

    folder = path.parent
    root = _resolve(folder, _text(data, "root", where, default="."))
    build = _resolve(folder, _text(data, "build", where))
    output = _resolve(folder, _text(data, "output", where))
    base_path = _base_path(data, where)
    fonts = tuple(
        str(_resolve(folder, item)) for item in _text_list(data, "fonts", where)
    )
    inputs = tuple(_resolve(folder, item) for item in _text_list(data, "inputs", where))
    for item in inputs:
        if not item.is_relative_to(root):
            raise SystemExit(
                f"{where}: field `inputs` has {item}, which is not under {root}."
            )

    entries = data.get("shots")
    if not isinstance(entries, list) or not entries:
        raise SystemExit(
            f"{where}: field `shots` must be a list with at least one shot."
        )
    shots: list[Shot] = []
    names: dict[str, str] = {}
    for number, entry in enumerate(entries, start=1):
        shot = _read_shot(entry, f"{where}, shot {number}")
        key = shot.name.casefold()
        if key in names:
            raise SystemExit(
                f"{where}, shot {number} ({shot.name}): field `name`: "
                f"the name {names[key]} is already used, and file names ignore case."
            )
        names[key] = shot.name
        shots.append(shot)

    return Manifest(path, root, build, output, base_path, fonts, inputs, tuple(shots))


def _read_shot(entry: Any, where: str) -> Shot:
    if not isinstance(entry, dict):
        raise SystemExit(f"{where}: a shot must be a mapping of keys.")
    name = entry.get("name")
    if isinstance(name, str) and name.strip():
        where = f"{where} ({name})"
    _check_keys(entry, SHOT_KEYS, where)

    name = _text(entry, "name", where)
    if any(character in name for character in "./\\"):
        raise SystemExit(
            f"{where}: field `name` {name!r} must have no dot and no slash."
        )
    source = _text(entry, "source", where)
    parts = PurePosixPath(source)
    if parts.is_absolute() or ".." in parts.parts:
        raise SystemExit(
            f"{where}: field `source` {source!r} must be a path inside the build folder."
        )
    kind = _text(entry, "kind", where)
    if kind not in get_args(Kind):
        raise SystemExit(
            f"{where}: field `kind` {kind!r} must be one of {', '.join(get_args(Kind))}."
        )
    kind = cast(Kind, kind)

    for key, kinds in (
        ("scheme", WEB_KINDS),
        ("viewport", WEB_KINDS),
        ("trim", PAGED_KINDS),
        ("steps", WEB_KINDS),
        *((key, ("video",)) for key in TEXT_FIELDS),
    ):
        if key in entry and kind not in kinds:
            raise SystemExit(
                f"{where}: field `{key}` is only for {', '.join(kinds)}, not {kind}."
            )

    target = _target(entry, kind, where)
    scheme: Scheme | None = None
    viewport: Viewport | None = None
    if kind in WEB_KINDS:
        scheme_text = _text(entry, "scheme", where, default="light")
        if scheme_text not in get_args(Scheme):
            raise SystemExit(
                f"{where}: field `scheme` {scheme_text!r} must be light or dark."
            )
        scheme = cast(Scheme, scheme_text)
        viewport = _viewport(entry, kind, where)
    trim = _trim(entry, where) if kind in PAGED_KINDS else None
    steps = _steps(entry, where) if kind in WEB_KINDS else ()
    text = {
        attribute: _text(entry, key, where)
        for key, attribute in TEXT_FIELDS.items()
        if key in entry
    }
    return Shot(name, source, kind, target, scheme, viewport, trim, steps, **text)


def _target(entry: dict[str, Any], kind: Kind, where: str) -> str:
    if kind in PAGED_KINDS:
        value = entry.get("target", 1)
        if isinstance(value, str) and value.strip().isdecimal():
            value = int(value)
        return str(_number({"target": value}, "target", where, minimum=1))
    target = _text(entry, "target", where, default="page")
    if kind == "revealjs" and target != "page" and not target.startswith("#/"):
        raise SystemExit(
            f"{where}: field `target` {target!r} must be page or a slide hash such as #/1."
        )
    if kind == "video" and target != "page":
        raise SystemExit(
            f"{where}: field `target` {target!r} must be page for a video."
        )
    return target


def _viewport(entry: dict[str, Any], kind: Kind, where: str) -> Viewport:
    value = entry.get("viewport")
    if value is None:
        return DECK_VIEWPORT if kind == "revealjs" else PAGE_VIEWPORT
    if not isinstance(value, dict):
        raise SystemExit(
            f"{where}: field `viewport` must be a mapping with width and height."
        )
    _check_keys(value, VIEWPORT_KEYS, f"{where}, field `viewport`")
    width, height = (
        _number(value, key, f"{where}, field `viewport`", minimum=1)
        for key in VIEWPORT_KEYS
    )
    return Viewport(width, height)


def _trim(entry: dict[str, Any], where: str) -> Trim | None:
    value = entry.get("trim", False)
    if value is True:
        return Trim()
    if value is False:
        return None
    if not isinstance(value, dict):
        raise SystemExit(
            f"{where}: field `trim` must be true, false, or a mapping of margin, header and footer."
        )
    context = f"{where}, field `trim`"
    _check_keys(value, TRIM_KEYS, context)
    return Trim(
        margin=_number(value, "margin", context, minimum=0, default=Trim.margin),
        header=_number(value, "header", context, minimum=0, default=Trim.header),
        footer=_number(value, "footer", context, minimum=0, default=Trim.footer),
    )


def _steps(entry: dict[str, Any], where: str) -> tuple[Step, ...]:
    items = entry.get("steps", [])
    if not isinstance(items, list):
        raise SystemExit(f"{where}: field `steps` must be a list.")
    steps: list[Step] = []
    actions = get_args(Action)
    for number, item in enumerate(items, start=1):
        context = f"{where}, field `steps`, step {number}"
        if not isinstance(item, dict) or len(item) != 1:
            raise SystemExit(f"{context}: a step must have exactly one key.")
        ((action, value),) = item.items()
        if action not in actions:
            raise SystemExit(
                f"{context}: unknown action {action!r}; use one of {', '.join(actions)}."
            )
        if action in ("click", "press"):
            if not isinstance(value, str) or not value.strip():
                raise SystemExit(f"{context}: {action} needs a non-empty text value.")
            value = value.strip()
        elif action == "wait":
            value = _number(item, action, context, minimum=0)
        elif type(value) is not int:
            raise SystemExit(
                f"{context}: `scroll` must be a whole number, not {value!r}."
            )
        steps.append(Step(cast(Action, action), value))
    return tuple(steps)


def _check_keys(data: dict[str, Any], allowed: tuple[str, ...], where: str) -> None:
    unknown = [str(key) for key in data if key not in allowed]
    if unknown:
        raise SystemExit(
            f"{where}: unknown key {', '.join(unknown)}; use {', '.join(allowed)}."
        )


def _text(
    data: dict[str, Any], key: str, where: str, default: str | None = None
) -> str:
    value = data.get(key, default)
    if value is None:
        raise SystemExit(f"{where}: field `{key}` is required.")
    if not isinstance(value, str) or not value.strip():
        raise SystemExit(
            f"{where}: field `{key}` must be a non-empty text, not {value!r}."
        )
    return value.strip()


def _text_list(data: dict[str, Any], key: str, where: str) -> list[str]:
    value = data.get(key, [])
    if not isinstance(value, list) or not all(
        isinstance(item, str) and item.strip() for item in value
    ):
        raise SystemExit(f"{where}: field `{key}` must be a list of non-empty texts.")
    return [item.strip() for item in value]


def _number(
    data: dict[str, Any], key: str, where: str, minimum: int, default: int | None = None
) -> int:
    value = data.get(key, default)
    if type(value) is not int or value < minimum:
        raise SystemExit(
            f"{where}: `{key}` must be a whole number from {minimum}, not {value!r}."
        )
    return value


def _base_path(data: dict[str, Any], where: str) -> str:
    value = data.get("base-path", "")
    if not isinstance(value, str):
        raise SystemExit(f"{where}: field `base-path` must be a text, not {value!r}.")
    value = value.strip().rstrip("/")
    if value and not value.startswith("/"):
        raise SystemExit(
            f"{where}: field `base-path` {value!r} must start with a slash."
        )
    return value


def _resolve(folder: Path, value: str) -> Path:
    return (folder / value).resolve()


def check_sources(manifest: Manifest, shots: Sequence[Shot], *kinds: Kind) -> None:
    """Stop when a shot has another kind, or when its source file does not exist.

    Args:
        manifest: The manifest, whose build folder holds the sources.
        shots: The shots to check.
        kinds: The kinds that the caller captures.

    Raises:
        SystemExit: A shot has a kind that is not in `kinds`, or its source is
            missing. The message names the shot.
    """
    for shot in shots:
        if shot.kind not in kinds:
            raise SystemExit(
                f"Shot {shot.name}: kind {shot.kind} is not {' or '.join(kinds)}."
            )
        source = manifest.build / shot.source
        if not source.is_file():
            raise SystemExit(
                f"Shot {shot.name}: the render did not produce {source}. "
                "Check the `source` of the shot and render again."
            )
