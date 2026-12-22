<p align="center">
  <img src="docs/images/logo.svg" width="128" height="128" alt="">
</p>

<h1 align="center">sashimi</h1>

<p align="center">
  <a href="https://github.com/ffalcinelli/sashimi/actions/workflows/ci.yml"><img src="https://github.com/ffalcinelli/sashimi/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://ffalcinelli.github.io/sashimi/"><img src="https://github.com/ffalcinelli/sashimi/actions/workflows/docs.yml/badge.svg" alt="Docs"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0--or--later-blue" alt="License: GPL-3.0-or-later"></a>
  <a href="https://gitlab.gnome.org/GNOME/sushi"><img src="https://img.shields.io/badge/GNOME%20Files-sushi%2051%2B-4a86cf?logo=gnome&amp;logoColor=white" alt="sushi 51+"></a>
</p>

**Interactive 3D model previews for GNOME Files.** Select an STL, STEP or 3MF
file, press <kbd>Space</kbd>, and drag to turn the model around. It's drawn in
your GNOME accent color, with its dimensions and metadata on top.

![sashimi previewing an STL file in GNOME Files, with the details card open](docs/images/preview-stl.png)

Out of the box, pressing <kbd>Space</kbd> on a 3D file in GNOME Files only
shows a generic icon. sashimi is a plugin for **sushi**, the GNOME Files
previewer, that renders the model with [f3d](https://f3d.app) instead.

📖 **Documentation: <https://ffalcinelli.github.io/sashimi/>**

## Features

<img src="docs/images/rotate.gif" alt="Rotating a STEP bracket in the preview" width="420" align="right">

- **Interactive view.** Drag to rotate (turntable style, so the model never
  flips over), scroll or pinch to zoom, <kbd>Shift</kbd>+drag to pan,
  double-click to reset. Frames come quickly while you move and switch to full
  quality (SSAA, ambient occlusion) as soon as you stop.
- **Your accent color.** The model follows the GNOME accent color, and an
  open preview updates when you change it in Settings. One click shows the
  file's original colors instead.
- **Details at a glance.** Dimensions in the toolbar. A card with triangles,
  vertices, parts, units, file information, slicer settings for 3MF projects
  (printer, nozzle, layer height, filaments, print time) and CAD header data
  for STEP files.
- **Formats:** STL, STEP/STP and 3MF, plus IGES, OBJ, glTF/GLB, PLY, OFF, BREP,
  XBF, FreeCAD, 3DS, FBX, COLLADA, Draco, VRML and USD.
- **Accent-colored thumbnails** (optional): the file grid's f3d thumbnails
  follow the accent too.
- **Light and dark style**, and a still-image fallback when the f3d Python
  bindings are missing.

<br clear="right">

| Dark style, 3MF with slicer settings | Light style, STEP with CAD header |
| --- | --- |
| ![3MF preview in dark style](docs/images/preview-3mf.png) | ![STEP preview in light style](docs/images/preview-step-light.png) |

## Install

You need GNOME Files with **sushi 51 or newer** and **f3d 4** with its Python
bindings. On Arch Linux, that's:

```sh
sudo pacman -S sushi f3d
```

Then install sashimi in your home directory, with no root access needed:

```sh
curl -fsSL https://raw.githubusercontent.com/ffalcinelli/sashimi/main/install.sh | bash
```

This downloads the latest release, checks its checksum and copies it into
`~/.local`. Run the same command again to update. To remove everything:

```sh
curl -fsSL https://raw.githubusercontent.com/ffalcinelli/sashimi/main/install.sh | bash -s -- --uninstall
```

Add `bash -s -- --no-thumbnails` to install only the previewer, without the
accent-colored thumbnails.

**From a clone:** `git clone https://github.com/ffalcinelli/sashimi.git`,
then `./install.sh` in it (`./install.sh --link` to work on the code).

Try it on the [sample models](docs/samples/): download one, select it in
Files and press <kbd>Space</kbd>. See [Installation](docs/installation.md)
for other distributions, packaging and details.

## Controls

| Action | Mouse or touchpad | Keyboard |
| --- | --- | --- |
| Rotate | Drag | <kbd>Shift</kbd>+arrows |
| Pan | <kbd>Shift</kbd>+drag, or middle/right drag | |
| Zoom | Scroll, or pinch | <kbd>+</kbd> <kbd>-</kbd> |
| Reset view | Double-click, or the reset button in the toolbar | <kbd>0</kbd> |
| Accent or original colors | Color button in the toolbar | |
| Show or hide details | ⓘ button in the toolbar | <kbd>I</kbd> |
| Open in the full f3d viewer | Last button in the toolbar | |

## Learn more

- [Usage](docs/usage.md): controls, metadata fields per format, thumbnails
- [Architecture](docs/architecture.md): how the plugin, the render helper
  and the thumbnail service fit together, and the helper's pipe protocol
- [Troubleshooting](docs/troubleshooting.md)
- [Development](docs/development.md): tests, screenshots, CI, releases

## Contributing

Bug reports, ideas and pull requests are welcome. Please read
[CONTRIBUTING.md](CONTRIBUTING.md). This project follows the
[GNOME Code of Conduct](https://conduct.gnome.org/).

## Why sashimi?

GNOME Files previews files with **sushi**, so a plugin for it had to be on
the same menu. Sashimi is thin slices of raw fish, and 3D printing is all
about slices too: before printing, a *slicer* such as PrusaSlicer, Bambu
Studio or OrcaSlicer cuts every model into thin layers. sashimi shows you the
model before it gets sliced, and for 3MF projects, the slicer settings it
will be sliced with. 🍣

## License

sashimi is free software: you can redistribute it and/or modify it under the
terms of the GNU General Public License as published by the Free Software
Foundation, either version 3 of the License, or (at your option) any later
version. See [LICENSE](LICENSE).

The sample models in [`docs/samples/`](docs/samples/) were made for this
project and are dedicated to the public domain
([CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)).
