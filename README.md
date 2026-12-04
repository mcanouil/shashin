# shashin

shashin captures rendered documents and pages as images, and interactions as short screencasts, from one YAML manifest.
It handles HTML pages, Reveal.js slides, Typst pages, PDF pages, Word and PowerPoint documents, and MP4 screencasts of a page.

shashin captures output that already exists.
It never renders a site, so render it first, then capture.

## Installation

shashin runs with [`uv`](https://docs.astral.sh/uv/), with no install step:

```bash
uvx --from git+https://github.com/mcanouil/shashin@<tag> shashin --help
```

Replace `<tag>` with a release tag or a commit.
Pin it in your capture script, so that every run uses the same version.

## Usage

```bash
shashin check shashin.yml
shashin capture shashin.yml
shashin capture shashin.yml --only docs-navbar-light
shashin capture shashin.yml --build /tmp/site
shashin digest shashin.yml --check
shashin compare images-before images-after
```

- `check` lists the tools that the shots of the manifest need and that are missing, with the command to install each one.
  It takes `--browser` too, so that it looks at the same browser as `capture`.
- `capture` checks that every rendered file exists, captures the shots, and moves the files into the output folder.
  A full run also writes `inputs.sha256`, which marks the output folder as owned by shashin.
  In a folder that already held `inputs.sha256`, a full run removes the images and videos that no shot names.
  The first full run in another folder keeps them and prints a warning, and so does `digest`.
  `--only` captures the named shots and leaves everything else alone.
  `--build` reads the rendered files from another folder.
  `--browser` sets the browser to use.
- `digest` writes `inputs.sha256`, a digest of the git-tracked inputs of the manifest.
  With `--check`, it exits with code 1 when the committed digest is stale, so CI can tell when the images need a new capture.
- `compare` compares the PNG images of two folders.
  It fails when two images differ in size, or when more than 0.5% of the pixels differ by more than 16 out of 255 in a channel.

## Manifest

Each shot makes one file, `<name>.png`, or `<name>.mp4` for a video.
Paths are relative to the manifest folder, and each `source` is relative to `build`.

```yaml
version: 1
root: ..
build: _site
output: images
base-path: /my-site
fonts:
  - ../_extensions/my-format/fonts
inputs:
  - ../_extensions
  - samples
shots:
  - name: navbar-light
    source: get-started.html
    kind: html
  - name: exercise-dark
    source: samples/blocks.html
    kind: html
    target: .exercise
    scheme: dark
    viewport:
      width: 1200
      height: 800
  - name: slide-section
    source: samples/slides.html
    kind: revealjs
    target: "#/1"
  - name: report-cover
    source: samples/report.typ
    kind: typst
    trim: true
  - name: report-page
    source: samples/report.pdf
    kind: pdf
    target: 2
  - name: slides-pptx
    source: samples/slides.pptx
    kind: pptx
    target: 3
  - name: navbar-menu
    source: get-started.html
    kind: video
    steps:
      - wait: 500
      - click: "#navbar-toggle"
      - press: Escape
```

The kinds are `html`, `revealjs`, `typst`, `pdf`, `docx`, `pptx` and `video`.
`target` is `page` or a CSS selector for `html`, a slide hash for `revealjs`, and a page number for the paged kinds.
`trim` crops a page to its content, and takes `true` or `{margin, header, footer}` in pixels.
A `video` lists its `steps`: `click`, `press`, `scroll` or `wait`.
It stays under 15 seconds and 2 MB.

## Prerequisites

shashin never installs a tool.
`shashin check` tells you which ones a manifest needs.

| Kinds | Tool | Install |
| --- | --- | --- |
| All | git, and a checkout of the repository, for the digest. | <https://git-scm.com/downloads>. |
| `html`, `revealjs`, `video` | A Chromium-based browser. | Set `CHROME_PATH`, or run `uvx --from git+https://github.com/mcanouil/shashin@<tag> playwright install chromium`. |
| `typst` | Quarto 1.12.1 or newer. | <https://quarto.org/docs/get-started/>. |
| `docx`, `pptx` | Docker, running. | <https://docs.docker.com/get-started/get-docker/>. |
| `video` | `ffmpeg` with the H.264 encoder `libx264`. | `brew install ffmpeg`, or the package of your system. |

shashin looks for a browser in this order: `--browser`, `CHROME_PATH`, `QUARTO_CHROMIUM`, `google-chrome` and `chromium` on `PATH`, the macOS applications Google Chrome, Chromium, Brave Browser and Microsoft Edge, then the Playwright download.
Two runs that you compare should use the same browser, so set `CHROME_PATH` in your capture script.

Word and PowerPoint documents are converted to PDF by LibreOffice inside a Docker container with no network.
shashin builds the image the first time it needs it.

## Licence

MIT.
Please report bugs and ask questions on the [issue tracker](https://github.com/mcanouil/shashin/issues).
