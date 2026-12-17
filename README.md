# Shashin

Capture rendered **documents and pages** as images, and page interactions as short screencasts.

_Shashin_ (写真) is Japanese for photograph.
It turns HTML pages, Reveal.js slides, Typst pages, PDF pages, and Word and PowerPoint documents into PNG images, and a page interaction into an MP4 screencast, from one YAML manifest.

Documentation: <https://m.canouil.dev/shashin/>.

## Quick look

A manifest lists the folders and one entry for each shot:

```yaml
version: 1
build: _site
output: assets/gallery
base-path: /my-site
inputs:
  - docs
shots:
  - name: home-dark
    source: index.html
    kind: html
    scheme: dark
  - name: slides-title
    source: slides.html
    kind: revealjs
    target: "#/0"
  - name: report-cover
    source: report.typ
    kind: typst
    target: "1"
```

Run the commands with `uvx`, with no install step:

```bash
uvx --from git+https://github.com/mcanouil/shashin@0.1.0 shashin check shashin.yml
uvx --from git+https://github.com/mcanouil/shashin@0.1.0 shashin capture shashin.yml
```

`check` reads the manifest and lists the tools that its shots need.
`capture` writes one image or one video for each shot into `output`, with a `<name>.json` sidecar next to each video, and records a digest of the inputs in `inputs.sha256`, so a stale image is easy to spot.
`compare` checks two folders of images pixel by pixel, and `digest --check` tells you whether the committed digest is still current.

Shashin captures output that already exists.
It never renders a site and never installs a tool, so render first, then capture.
Pin the tag in your capture script, so that every run uses the same version.

## Claude Code plugin

The repository is also a Claude Code plugin.
It adds the `shashin` skill, which holds the rules for writing a manifest and a capture script, keeping the digest current, and attaching a screenshot to a pull request.

```bash
claude plugin marketplace add mcanouil/shashin
claude plugin install shashin@shashin
```

## Dependencies

Each kind of shot needs one tool, and `shashin check` names the ones that your manifest needs:

- `html`, `revealjs` and `video`: a Chromium-based browser, found from `CHROME_PATH` or installed with Playwright.
- `typst`: Quarto 1.12.1 or newer.
- `docx` and `pptx`: Docker, running.
- `video`: `ffmpeg` with the `libx264` encoder.
- The digest: git, and a checkout of the repository.

The [prerequisites page](https://m.canouil.dev/shashin/prerequisites.html) gives the install commands.

## Contributing

Bug reports and questions are welcome on the [issue tracker](https://github.com/mcanouil/shashin/issues).

## Citation

If you use _Shashin_ in your work, cite it.
Citation metadata is provided in [`CITATION.cff`](CITATION.cff).
GitHub renders it via the "Cite this repository" widget on the repository sidebar.

## License

This project is licensed under the MIT License.
See the [LICENSE](LICENSE) file for details.
