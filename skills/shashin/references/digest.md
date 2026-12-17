# Digest

The digest is one SHA-256 value in `<output>/inputs.sha256`.
`shashin capture` writes it after the images.
`shashin digest` writes it without a capture.
`shashin digest --check` writes nothing and exits 1 when the file is stale or missing.

## What the digest covers

- The git-tracked files under each path of `inputs`.
- The manifest file.

## What the digest skips

- Files that git does not track, such as `_site/`, `.quarto/` and caches.
  A fresh clone gives the same digest as a working tree with a render.
- The `output` folder, so the images do not change their own digest.
- The `build` folder, unless an input is equal to or inside it.

## Read a failed check

`shashin digest --check` exits 1 for one of three reasons:

1. A tracked source changed. Run the capture loop and commit the images.
2. An input is new or removed. The list in the manifest changed, so run the capture loop.
3. The pin changed in `capture.sh`, which is an input. Run the capture loop, or compare the images first with `shashin compare`.

An edit that is not committed or staged is not tracked yet.
Stage new files with `git add` before you run the check.
