# Usage

Select a 3D model in GNOME Files and press <kbd>Space</kbd>. The model appears
in your accent color; drag it to look around. Press <kbd>Space</kbd> or
<kbd>Esc</kbd> again to close the preview, or use the arrow keys in Files to
move to the next file.

## Controls

| Action | Mouse or touchpad | Keyboard |
| --- | --- | --- |
| Rotate | Drag with the left button | <kbd>Shift</kbd>+arrows |
| Pan | <kbd>Shift</kbd>+drag, or drag with the middle or right button | |
| Zoom | Scroll, or pinch on a touchpad or touchscreen | <kbd>+</kbd> and <kbd>-</kbd> |
| Reset the view | Double-click, or the reset button in the toolbar | <kbd>0</kbd> |
| Switch between accent and original colors | the color button in the toolbar | |
| Show or hide the details card | the ⓘ button in the toolbar; the × on the card hides it | <kbd>I</kbd> |
| Open in the full f3d viewer | the last button in the toolbar | |

sushi's own keys work too: the arrows alone move to the next file,
<kbd>F</kbd> toggles fullscreen and <kbd>O</kbd> opens the file in its
default application.

Rotation is *turntable* style: dragging sideways spins the model around its
vertical axis, dragging up and down tilts the view, and the model never ends
up upside down. 3D printing and CAD formats and 3DS are shown with Z up, the
others with Y up, matching f3d's thumbnails; see [Formats](#formats).

While you drag, sashimi renders quick frames. When you stop, it renders one
full-quality frame, with supersampling and ambient occlusion.

The floating toolbar hides after a moment without pointer movement, like the
rest of sushi's controls; move the pointer to bring it back.

## Formats

| Kind | Formats |
| --- | --- |
| 3D printing | STL, 3MF, OFF |
| CAD | STEP/STP, IGES, BREP, XBF, FreeCAD (FCStd) |
| Meshes and scenes | OBJ, PLY, glTF/GLB, Draco, 3DS, FBX, COLLADA (DAE), VRML, USD (usd, usda, usdc, usdz) |

f3d reads the files, through its own plugins. If your distribution builds f3d
without one of them (for example USD or Open CASCADE), those formats show an
error instead of a preview; `f3d --list-readers` lists what yours can read.
f3d doesn't support text (ASCII) FBX files. AMF is left out because f3d draws
models without colors as fully transparent.

## The details card

The toolbar shows the size of the model's bounding box. The ⓘ button shows or
hides a card with more. It's open by default; the × in its corner closes it
without closing the preview. Only rows the file has are shown.

### Model (every format)

| Row | Notes |
| --- | --- |
| Dimensions | bounding box, in the file's units |
| Triangles, Vertices | as loaded by f3d |
| Parts, Part names | for files with several bodies |
| Units | from the file (3MF) or the format (glTF is in meters), or "mm (assumed)" for formats without units, such as STL and OBJ. Not shown when there is no telling, as for FBX and USD |

### File

| Format | Rows |
| --- | --- |
| all | Format, Size, Modified |
| STL | binary or ASCII; the 80-byte header (binary) or solid name (ASCII) |
| 3MF | Title, Designer, License, Application, Created, Objects, Description |
| glTF / GLB | Generator |

### Print (3MF projects)

Read from the slicer settings inside the 3MF, written by Bambu Studio,
OrcaSlicer or PrusaSlicer:

Printer, Nozzle, Layer height, Filaments, Process, and for sliced projects,
Print time and Filament used.

### CAD (STEP)

From the STEP file header: Name, Created, Author, Organization, Exporter, CAD
system, Description, and the schema in the Format row (AP203, AP214 or AP242).

## Accent color

sashimi uses the accent color you choose in *Settings → Appearance*. An open
preview re-renders as soon as you change it.

### Original colors

For formats that can store colors, the color button in the toolbar switches
between the accent color and the colors in the file, for example to tell the
parts of a STEP assembly apart. Every preview starts with the accent color. A
file that has no colors of its own turns light gray.

There is no button for STL, OFF, BREP and Draco, for PLY files without colors,
or on a still image. Textures stay visible in the accent color too, tinted
by it.

## Accent-colored thumbnails

![The same model in four GNOME accent colors](images/accents.png)

Unless you installed with `--no-thumbnails`, a small user service,
`sashimi-accent-sync`, keeps the thumbnails in the file grid in the accent
color too. It:

1. writes f3d thumbnailer files in `~/.local/share/thumbnailers/` with
   `--color` set to the accent, starting from the system ones;
2. deletes the cached thumbnails of 3D models, so they are drawn again;
3. nudges open Files windows to redraw them, without changing your files.

If you already had your own f3d thumbnailer files there, the service changes
only their color options and keeps everything else.

Check on it with:

```sh
systemctl --user status sashimi-accent-sync
journalctl --user -u sashimi-accent-sync
```
