# Manifest

Every key of the manifest is listed at <https://m.canouil.dev/shashin/reference/manifest.html>.
This page gives one worked example and the rules that cause most mistakes.

## Example

```yaml
version: 1
root: ..
build: _samples
output: assets/gallery
base-path: /quarto-badge
inputs:
  - _samples
  - ../_extensions/badge
  - _scripts/capture.sh
  - _scripts/render-samples.sh
shots:
  - name: index-html-light
    source: _output/index.html
    kind: html
    viewport: {width: 1280, height: 800}
  - name: index-html-dark
    source: _output/index.html
    kind: html
    scheme: dark
    viewport: {width: 1280, height: 800}
  - name: talk-revealjs-3
    source: _output/talk.html
    kind: revealjs
    target: "#/1/1"
  - name: report-typst-1
    source: _output/report.pdf
    kind: pdf
    target: "1"
```

## Rules

- Every path is relative to the folder of the manifest.
- `root` is the repository root. Every input must be inside it.
- `build` is the folder of the rendered files. `source` of a shot is relative to `build`.
- `output` receives the images and `inputs.sha256`. Commit it.
- `name` has no dot and no slash, and it is unique when case is ignored.
- `target` depends on `kind`:
  - `html`: `page` or a CSS selector.
  - `revealjs`: `page` or a slide hash such as `#/1/2`.
  - `typst`, `pdf`, `docx`, `pptx`: a page number.
  - `video`: `page`.
- `scheme` and `viewport` apply to `html`, `revealjs` and `video` only.
- `aria-label`, `description` and `transcript` apply to `video` only, and each is optional.
  They are the text alternative of the clip.
  Each capture writes `<name>.json` next to `<name>.mp4`, with these keys when the shot has them and `duration` in seconds.
  Commit the sidecar with the video.
- `steps` applies to `html`, `revealjs` and `video` only.
  Each item has one key: `click: <selector>`, `press: <key>`,
  `scroll: <pixels>` or `wait: <milliseconds>`.
  A still is taken after the last step, once the page has no running animation.
  A `click` selector that matches nothing stops the run with the shot name.
- `base-path` is the URL prefix under which `build` is served. A site at the root uses `""`.
- `fonts` lists the font folders or globs that Typst pages need.

## Choose the inputs

List every file that changes what an image looks like: the pages, the configuration, the extension code and the capture script.
List folders, not single files, when a folder holds the sources.
Do not list generated files, because the digest reads git-tracked files only.

When `build` is `.`, the build folder holds the sources.
List the source folders as inputs inside `build`, because the digest skips `build` unless an input is inside it.
