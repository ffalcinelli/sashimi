# nautilus-3d-preview

Quick-look previews of 3D models in GNOME Files (Nautilus): select an
**STL, STEP or 3MF** file, press <kbd>Space</kbd>, and see the model rendered
in your **GNOME accent color**.

![The same model rendered in four GNOME accent colors](docs/accents.png)

Stock GNOME can't preview 3D files: <kbd>Space</kbd> only shows a generic
icon. This project adds a renderer plugin for **sushi**, the GNOME Files
previewer, using [f3d](https://f3d.app) to draw the model.

## Features

- **Supported formats:** STL, STEP/STP, 3MF, plus IGES, OBJ, glTF/GLB and PLY.
- **Accent-colored model:** the model is drawn in the GNOME accent color.
  An open preview re-renders when you change the accent.
- **Light and dark mode:** the background is transparent, so the preview
  matches either style.
- **Cached renders:** each render is saved in `~/.cache/sushi-f3d/`, so
  previewing the same file again is instant. Renders unused for 30 days are
  deleted automatically.
- **Open in f3d:** a button opens the file in the f3d viewer, where you can
  rotate and zoom.
- **Optional thumbnail sync:** the `f3d-accent-sync` user service keeps the
  grid thumbnails in the accent color too.

## Requirements

- GNOME Files with **sushi ≥ 51**, the first release with a plugin API
  (`~/.local/share/sushi/plugins-1/`).
- **f3d** (tested with 4.0). Your distribution's package installs both the
  viewer and its thumbnailers.
- **Python 3** and `gsettings`, for the thumbnail sync only.

On Arch Linux: `pacman -S sushi f3d`.

## Install

```sh
git clone https://github.com/ffalcinelli/nautilus-3d-preview.git
cd nautilus-3d-preview
./install.sh                  # plugin + thumbnail accent sync
./install.sh --no-thumbnails  # plugin only
```

The installer symlinks files from the checkout, so keep the clone where it
is. To update, run `git pull`; you don't need to reinstall.

To try it, open `docs/sample-vase.stl` in Files and press <kbd>Space</kbd>.

## Uninstall

```sh
./uninstall.sh
```

## How it works

### Preview plugin

`src/f3d-preview.js` is a sushi plugin. At startup, sushi imports every
module in `~/.local/share/sushi/plugins-1/`. A module that exports
`contentTypes` and a `Klass` implementing sushi's `Renderer` interface
becomes the previewer for those MIME types.

To preview a file, the plugin runs f3d without a window:

```
f3d --config=thumbnail --no-background --color=<accent> --resolution=1600,1200 --output=<cache.png> <file>
```

It then shows the PNG, scaled to fit. f3d's `thumbnail` config chooses the
right import plugin for each format and the right up-axis for 3MF.

### Thumbnail sync

`src/f3d-accent-sync.py` runs as the `f3d-accent-sync.service` user unit.
Thumbnailers have a fixed command line, so they can't read the accent
themselves. Instead, the service watches the accent setting and rewrites
`--color=` in `~/.local/share/thumbnailers/f3d-plugin-*.thumbnailer`. It then
deletes the cached thumbnails of 3D models, so Files redraws them.

- **Thumbnailers you don't have:** if a thumbnailer exists only in
  `/usr/share/thumbnailers`, the service creates a user copy and marks it as
  managed. `uninstall.sh` removes it again.
- **Thumbnailers you wrote yourself:** the service changes only their color.

## Troubleshooting

- **Plugin errors:** run `sushi "$PWD/model.stl"` in a terminal (sushi
  needs an absolute path), or check
  `journalctl --user -f` while you press <kbd>Space</kbd>.
- **Changes to the plugin don't show up:** sushi stays running after the
  first preview. Run `pkill -f org.gnome.NautilusPreviewer` to restart it.
- **Large or complex models:** STEP files are tessellated by OpenCascade, so
  big assemblies can take a few seconds. Files over 500 MiB are not rendered.

## License

GPL-2.0-or-later, the same as sushi, whose plugin API this project uses.
