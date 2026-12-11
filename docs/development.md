# Development

## Layout

```
src/sashimi.js              sushi plugin entry point
src/sashimi/                plugin modules and the render helper (render.py)
src/sashimi-accent-sync.py  thumbnail color service
data/                       systemd user unit
tests/                      unit, protocol and plugin smoke tests
tools/                      test runner, sample generator, screenshot tool
docs/                       this site (MkDocs), images, sample models
```

`install.sh` links `src/` into place, so edits in the clone are live once
sushi restarts:

```sh
pkill -f 'gjs -m .*org[.]gnome[.]NautilusPreviewer'
```

## Tests

```sh
tools/run-tests.sh
```

runs, in order:

| Test | Needs | Covers |
| --- | --- | --- |
| `tests/test_metadata.py` | Python | STL, 3MF, STEP and glTF metadata parsing; locale formatting |
| `tests/test_camera.py` | Python | turntable orbit, clamping, pan, zoom, reset (fake camera) |
| `tests/test_accent_sync.py` | Python | thumbnailer rewriting, thumbnail purging, the mtime nudge |
| `tests/test_render_protocol.py` | f3d bindings, OpenGL | the helper protocol end to end, on the samples |
| `tests/plugin_smoke.js` | gjs, sushi, f3d, a display | loads the plugin through sushi's API, previews each sample, checks the fallback |

Tests whose requirements are missing are skipped. Without a display, run
`xvfb-run -a tools/run-tests.sh`.

## Linting

```sh
uvx ruff check .          # Python, configured in ruff.toml
npm ci && npx eslint .    # JavaScript, configured in eslint.config.js
shellcheck *.sh tools/*.sh
```

## Continuous integration

`.github/workflows/ci.yml` runs on every push and pull request:

- **lint:** ruff, ESLint and shellcheck;
- **unit:** the Python tests on Python 3.11 to 3.14;
- **integration:** an Arch Linux container with sushi and f3d from the
  official repositories, running `install.sh` and the whole suite under Xvfb.

`.github/workflows/docs.yml` builds this site with MkDocs and publishes it to
GitHub Pages on every push to `main` that changes the docs.

## Documentation

The site is built from `docs/` with [MkDocs](https://www.mkdocs.org/) and the
Material theme. Preview it locally:

```sh
uvx --with mkdocs-material mkdocs serve
```

Pages are plain Markdown and also read well on GitHub.

### Sample models

`tools/make-samples.py` regenerates `docs/samples/`. The STL and 3MF need
only the standard library and come out byte for byte the same. The STEP needs
[build123d](https://github.com/gumyr/build123d):

```sh
uv run -p 3.12 --with build123d tools/make-samples.py
```

### Screenshots

`tools/screenshot.js` renders the plugin in a window that mimics sushi's,
and saves it as PNG, with no screen capture needed:

```sh
gjs -m tools/screenshot.js docs/samples/sample-vase.3mf docs/images/preview-3mf.png
gjs -m tools/screenshot.js docs/samples/sample-bracket.step docs/images/preview-step-light.png --light
```

For the rotation GIF, capture frames and assemble them with ffmpeg:

```sh
gjs -m tools/screenshot.js docs/samples/sample-bracket.step /tmp/f.png \
    --no-info --frames 36 --step 10 --width 720 --height 600
ffmpeg -framerate 12 -i /tmp/f-%02d.png -vf "scale=560:-1:flags=lanczos,split[a][b];\
[a]palettegen=max_colors=128:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4" \
    -loop 0 docs/images/rotate.gif
```

The hero image, `preview-stl.png`, is a real screenshot of GNOME Files.

## Releases

1. Update `CHANGELOG.md`: move the *Unreleased* entries under the new version.
2. Commit, then tag: `git tag -s vX.Y.Z -m "sashimi X.Y.Z"`.
3. Push the tag and create a GitHub release from it, with the changelog
   entries as notes.

Versions follow [Semantic Versioning](https://semver.org/).
