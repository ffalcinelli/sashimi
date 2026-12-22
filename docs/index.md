![](images/logo.svg){ width="128" height="128" align="right" }

# sashimi

**Interactive 3D model previews for GNOME Files.** Select an STL, STEP or 3MF
file, press <kbd>Space</kbd>, and drag to turn the model around. It's drawn in
your GNOME accent color, with its dimensions and metadata on top.

![sashimi previewing an STL file in GNOME Files, with the details card open](images/preview-stl.png)

Out of the box, pressing <kbd>Space</kbd> on a 3D file in GNOME Files only
shows a generic icon. sashimi is a plugin for **sushi**, the GNOME Files
previewer (the window that opens when you press <kbd>Space</kbd>), that
renders the model with [f3d](https://f3d.app), a fast and minimalist 3D
viewer.

## What you get

![Rotating a STEP bracket in the preview](images/rotate.gif){ width="480" }

- **An interactive view.** Drag to rotate, scroll or pinch to zoom,
  <kbd>Shift</kbd>+drag to pan, double-click to reset. See [Usage](usage.md).
- **Your accent color.** The model is drawn in the color you picked in
  *Settings → Appearance*, on a transparent background that suits both light
  and dark style.
- **Details.** Dimensions in the toolbar, and a card with model statistics,
  file information, 3MF slicer settings and STEP header data.
- **Formats:** STL, STEP/STP and 3MF, plus IGES, OBJ, glTF/GLB, PLY, OFF, BREP,
  XBF, FreeCAD, 3DS, FBX, COLLADA, Draco, VRML and USD.
- **Accent-colored thumbnails** in the file grid (optional).

| Dark style, 3MF with slicer settings | Light style, STEP with CAD header |
| --- | --- |
| ![3MF preview in dark style](images/preview-3mf.png) | ![STEP preview in light style](images/preview-step-light.png) |

![The same model in four GNOME accent colors](images/accents.png)

## Get started

With sushi 51+ and f3d 4 installed (`sudo pacman -S sushi f3d` on Arch
Linux), run:

```sh
curl -fsSL https://raw.githubusercontent.com/ffalcinelli/sashimi/main/install.sh | bash
```

Then select a 3D model in Files and press <kbd>Space</kbd>. The
[Installation](installation.md) page lists the requirements, options, sample
models and other ways to install.

## Why sashimi?

GNOME Files previews files with **sushi**, so a plugin for it had to be on
the same menu. Sashimi is thin slices of raw fish, and 3D printing is all
about slices too: before printing, a *slicer* such as PrusaSlicer, Bambu
Studio or OrcaSlicer cuts every model into thin layers. sashimi shows you the
model before it gets sliced, and for 3MF projects, the slicer settings it
will be sliced with. 🍣

## License

sashimi is free software, released under the
[GNU General Public License, version 3 or later](https://github.com/ffalcinelli/sashimi/blob/main/LICENSE),
like most GNOME applications. The sample models are dedicated to the public
domain (CC0 1.0). This project follows the
[GNOME Code of Conduct](https://conduct.gnome.org/).
