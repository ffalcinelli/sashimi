# sashimi 🍣

**Interactive 3D model previews for GNOME Files.** Select an STL, STEP or
3MF file, press <kbd>Space</kbd>, and drag to rotate the model. It's drawn
in your GNOME accent color, with its dimensions and metadata one click away.

![The same model rendered in four GNOME accent colors](docs/accents.png)

Stock GNOME can't preview 3D files: <kbd>Space</kbd> only shows a generic
icon. sashimi is a renderer plugin for **sushi**, the GNOME Files previewer.
It uses [f3d](https://f3d.app) to render the model, so it shows thin slices
of your model, served in sushi.

## Features

### Interactive 3D view

| Action | Mouse or touchpad |
| --- | --- |
| Rotate (turntable, the model never flips over) | Left drag |
| Pan | Shift + drag, or middle/right drag |
| Zoom | Scroll, or pinch |
| Reset view | Double-click, or the toolbar button |
| Full-screen viewer | **Open in f3d** button |

While you drag, frames render quickly; once you stop, a full-quality frame
with SSAA and ambient occlusion replaces them.

### Formats

STL, STEP/STP and 3MF, plus IGES, OBJ, glTF/GLB and PLY.

### Accent color

The model is drawn in the GNOME accent color on a transparent background, so
it suits light and dark style alike. An open preview re-renders when you change
the accent.

### Metadata

The toolbar shows the model's dimensions. The ⓘ button opens a card with
more details:

| | |
| --- | --- |
| **Model** | dimensions, triangles, vertices, parts, units |
| **File** | format, size, dates, title, designer, license, application, description |
| **Print** (3MF from Bambu Studio, OrcaSlicer or PrusaSlicer) | printer, nozzle, layer height, filaments, process profile, and print time and weight if the file was sliced |
| **CAD** (STEP) | schema (AP203/214/242), author, organization, exporter, CAD system |

### Accent-colored thumbnails (optional)

A small user service keeps f3d's grid thumbnails in the accent color too, and
refreshes them in an open Files window when the accent changes.

## Requirements

- GNOME Files with **sushi ≥ 51**, the first release with a plugin API.
- **f3d 4** with its **Python bindings** for the interactive view (tested
  with 4.0). Without the bindings, sashimi falls back to a still image.
- **Python 3**.

On Arch Linux: `pacman -S sushi f3d`. The f3d package includes the Python
bindings.

## Install

```sh
git clone https://github.com/ffalcinelli/sashimi.git
cd sashimi
./install.sh                  # previewer + accent-colored thumbnails
./install.sh --no-thumbnails  # previewer only
```

The installer symlinks the files from the checkout, so keep the clone where it
is. To update, run `git pull`.

To try it, open `docs/sample-vase.stl` in Files and press <kbd>Space</kbd>.

## Uninstall

```sh
./uninstall.sh
```

## How it works

```
sushi (GJS) ── sashimi.js ── ModelView ⇄ session.js ══ pipe ══ render.py (f3d, EGL)
                                         JSON commands ─▶
                                         ◀─ JSON replies + raw RGBA frames
```

- **`src/sashimi.js`** is the plugin entry point. At startup, sushi imports
  every top-level module in `~/.local/share/sushi/plugins-1/`. A module that
  exports `contentTypes` and a `Klass` implementing sushi's `Renderer`
  interface becomes the previewer for those MIME types.
- **`src/sashimi/render.py`** runs once per preview and keeps the model loaded
  in f3d through its Python bindings, rendering offscreen with EGL. It owns
  the turntable camera, applies the thumbnail look (material, HDRI lighting,
  tone mapping) and streams frames back. It also reads the metadata, using
  only the standard library: 3MF is a zip with XML and JSON configs, and
  STEP has a text header. The bounding box comes from f3d's
  `print_scene_info` output. Some f3d builds link jemalloc and fail with
  "cannot allocate memory in static TLS block" on import; when that happens,
  the helper re-executes itself with jemalloc preloaded.
- **`src/sashimi/view.js`** draws the frames and turns gestures into camera
  commands. It keeps at most one render in flight, merging the input that
  arrives in the meantime.
- **`src/sashimi/static.js`** is the fallback: it renders a single still image
  with the `f3d` CLI and caches it in `~/.cache/sashimi/`.
- **`src/sashimi-accent-sync.py`** runs as the `sashimi-accent-sync.service`
  user unit. It sets `--color` (and `--coloring-mode=material`, so STEP files
  don't use their own colors) in `~/.local/share/thumbnailers/f3d-plugin-*`
  and deletes cached thumbnails of 3D models. To make an open Files window
  redraw them, it moves each affected model's modification time forward by
  one second, then restores the exact original timestamp three seconds
  later. Files only re-thumbnails a file when its timestamp changes.
  - **Thumbnailers you don't have:** the service creates them from the
    system ones and marks them as managed.
  - **Thumbnailers you wrote yourself:** the service changes only the
    coloring options.

## Troubleshooting

- **Logs:** run `journalctl --user -f` while you press <kbd>Space</kbd>.
  Messages start with `sashimi:`.
- **Changes to the plugin don't show up:** sushi stays running after the
  first preview. Restart it with `pkill -f 'gjs -m .*org[.]gnome[.]NautilusPreviewer'`.
- **"interactive preview unavailable, showing a still image":** the f3d
  Python bindings couldn't be loaded. Check with
  `python3 -c 'import f3d'`.
- **Thumbnails still in the old color:** Files keeps thumbnails it already
  showed in memory. Restart it once with `nautilus -q`.

## License

GPL-2.0-or-later, the same as sushi, whose plugin API this project uses.
