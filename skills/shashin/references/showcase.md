# Home page showcase

The showcase shows an extension's effect in each format it supports.
It sits on the home page, below the hero.
Veil is the reference site: `quarto-veil/docs/index.qmd`.

## Markup

```markdown
## Showcase

One sentence on what the sample is.
One sentence on what differs between the formats.

::: {.panel-tabset}

## HTML

::: {layout-ncol=3}

![Light scheme](assets/gallery/<name>-html-light.png){group="html" fig-alt="<what the picture shows>." width="1280" height="800" loading="lazy"}

:::

:::
```

Set `lightbox: auto` in the front matter of the page.

## Rules

- One tab for each format, and one gallery of 3 or 4 images in each tab.
  A site with one format has no tabset.
- A format gets a tab only when the extension has its own code path for it and the output looks different from plain Quarto.
  Read the extension code and the README to decide.
- Give every image of a tab the same `group`, so the lightbox steps through that tab.
  Use the format name as the group.
- Write a short caption, a `fig-alt` that describes the picture, and `width` and `height` that match the viewport or page size.
- Put a clip first in the tab of its format.
- The guide pages show a picture only where the live page cannot: another format, or an interaction.

## Text

- The text is in British English, one sentence per line, with no em or en dashes.
- The `fig-alt` says what is in the picture and what state it shows, for example "with the Draft switch off".
  It does not repeat the caption.

## Samples

- The samples are plain Quarto formats (`html`, `revealjs`, `typst`, `docx`, `pptx`, and `pdf` through LaTeX), never the Atelier formats.
- A sample HTML shot with a dark variant sets `theme: {light: cosmo, dark: darkly}` and `respect-user-color-scheme: true`.
  Typst, Word, PowerPoint and PDF get light shots only.
- Give each format its own `output-file`, so the outputs do not overwrite each other.
- Use Quarto's own Typst PDF as a `kind: pdf` shot, not a kept `.typ` file, because the shashin Typst compile lacks the Font Awesome that Quarto ships.
- Word and PowerPoint pages go through the Docker image of shashin.
- The shashin digest reads git-tracked files only (`digest.md`), so `git add` a new sample before the first capture.
- `render-samples.sh` fails when a sample HTML contains the site theme name, `atelier` by default.
  A site whose pages or samples name that word sets another value for the run: `SITE_THEME=<other> docs/_scripts/capture.sh`.
- Write the pages before the first capture: a shot that no page shows fails `render-samples.sh`.
