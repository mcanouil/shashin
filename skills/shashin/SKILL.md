---
name: shashin
description: >-
  Capture screenshots of rendered output (HTML pages, Reveal.js slides, Typst, PDF, Word and PowerPoint pages, video) with shashin, from a YAML manifest, and keep the committed images in step with their sources.
  Use when a documentation site needs a gallery of output images, when a shashin.yml or a capture.sh must be written, checked or fixed, when the shashin version must be bumped, or when a pull request needs a screenshot of rendered output.
  Not for screenshots of a running application or a desktop window.
license: MIT
metadata:
  author: Mickaël Canouil
  version: "1.1.0"
compatibility: >
  Requires uv (for uvx), Git, and a Chromium-based browser.
  Typst, PDF, Word and PowerPoint shots also need the tools that `shashin check` lists.
---

# Shashin

Shashin turns rendered files into PNG images or short videos, as listed in a YAML manifest.
It also writes `inputs.sha256`, a digest of the git-tracked files that made the images.
A stale digest tells you that an image no longer matches its source.

The reference is at <https://m.canouil.dev/shashin/>.
This skill holds the working rules and the one pinned version.

## The pin

The shashin version for every repository is the single line in `scripts/pin`.
The release of shashin writes it, so it always names the tag of the plugin that you have installed.
Capture scripts call shashin through `uvx --from git+https://github.com/mcanouil/shashin@<pin> shashin`.
The manifest lists `capture.sh` as an input, so a new pin changes `inputs.sha256`.

## Add a gallery to a site

For a new `docs/` site, scaffold it with the `quarto-docs` skill of the `atelier` plugin, and pass `--gallery`.
For a site that already has a `docs/`, run its scaffold script with `--gallery-only` from the root of the repository:

```bash
<atelier plugin>/skills/quarto-docs/scripts/scaffold-docs.sh --path <repository> --gallery-only --site-url <published-url>
```

Both write `docs/shashin.yml`, `docs/_scripts/capture.sh`, `docs/_scripts/render-samples.sh`, `docs/_samples/_quarto.yml` and `docs/assets/gallery/`.
`--gallery-only` keeps every file that exists and changes nothing else.

Then finish the site by hand:

1. Write the samples in `docs/_samples/`: one source for each output, with only the extension under test in `docs/_samples/_extensions/`.
   Give each format its own `output-file`.
2. Replace the starter shot of `docs/shashin.yml`, and add the extension folder to `inputs`.
   See `references/manifest.md`.
3. Show the images on the home page, as `references/showcase.md` says.
4. Run the capture loop below.

## Capture loop

1. Run `shashin check docs/shashin.yml`.
   It lists the missing tools and exits 1 when one is missing.
2. Run `docs/_scripts/capture.sh`.
   It syncs the extension, renders `docs/_samples` through `render-samples.sh`, and captures every shot of the manifest.
   Set `CHROME_PATH` when no browser is found.
3. Look at the images.
   Open a few of them, as the visual checks rule says.
4. Commit `docs/assets/gallery/` with its `inputs.sha256`.

To redo one image from an existing render, run `shashin capture docs/shashin.yml --only <name>`.
The digest stays as it is, so do a full capture before you commit.

## Is the gallery current

Run `shashin digest --check docs/shashin.yml`.
It exits 1 when `inputs.sha256` is stale or missing.
Run it before a push that touches a source of the site.
`references/digest.md` says what the digest covers.

## Bump the version

1. Update the plugin, so that `scripts/pin` holds the new tag.
2. Find the repositories that carry an older pin: `gh search code 'SHASHIN_REVISION=' --owner <owner>`.
3. In each one, change the line in `capture.sh`, run the capture loop, and commit the images with the new digest.
   Compare old and new images first with `shashin compare <old-folder> <new-folder>`.

## Pull request screenshots

A rendered document in a pull request needs a screenshot.
Write a small manifest in the scratchpad, point `build` at the render, and capture into the scratchpad.
Attach the PNG as the pull request rules say.
