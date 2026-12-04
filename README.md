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

## Documentation

The documentation site at <https://m.canouil.dev/shashin/> has the guides and the reference:

- [Install](https://m.canouil.dev/shashin/install.html) and [prerequisites](https://m.canouil.dev/shashin/prerequisites.html).
- [The manifest](https://m.canouil.dev/shashin/manifest.html) and [examples](https://m.canouil.dev/shashin/examples.html) of each kind of shot.
- The [commands](https://m.canouil.dev/shashin/reference/commands.html) and the [manifest keys](https://m.canouil.dev/shashin/reference/manifest.html).

Run `shashin --help` for the commands, and `shashin check shashin.yml` to see which tools a manifest needs.

## Licence

MIT.
Please report bugs and ask questions on the [issue tracker](https://github.com/mcanouil/shashin/issues).
