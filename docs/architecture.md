# Architecture

sashimi has three parts: a **sushi plugin** in GJS, a **render helper** in
Python that drives f3d, and an optional **thumbnail service**.

```
GNOME Files ──Space──▶ sushi (gjs)
                         │ loads ~/.local/share/sushi/plugins-1/sashimi.js
                         ▼
                 SashimiRenderer ── InfoCard, Toolbar
                         │
                     ModelView ⇄ Session ══ stdin/stdout pipe ══ render.py ── f3d (EGL)
                                   JSON commands ─────────────▶
                                   ◀───────────── JSON replies + raw RGBA frames

systemd --user: sashimi-accent-sync ── watches the accent-color setting
                    └─ writes ~/.local/share/thumbnailers/f3d-plugin-*.thumbnailer
```

## The sushi plugin

sushi 51 added a plugin API. At startup, sushi imports every module in
`~/.local/share/sushi/plugins-1/` (and the system plugin directory). A module
that exports `contentTypes` and a `Klass` implementing sushi's `Renderer`
interface becomes the previewer for those MIME types.

| File | Role |
| --- | --- |
| `src/sashimi.js` | entry point: `contentTypes`, and `SashimiRenderer`, the renderer widget |
| `src/sashimi/view.js` | `ModelView`: draws frames, turns gestures into camera commands |
| `src/sashimi/session.js` | `Session`: spawns the helper, sends commands, reads replies and frames |
| `src/sashimi/info.js` | the details card and the floating toolbar |
| `src/sashimi/static.js` | fallback: a still image from the `f3d` command, cached in `~/.cache/sashimi/` |
| `src/sashimi/common.js` | shared helpers: accent color, logging, `--info` metadata, "Open in f3d" |

`SashimiRenderer` starts a session, waits for the model's info and first
frame, then marks itself ready. If the helper can't start (no f3d bindings,
no OpenGL), it falls back to the still image and reads the metadata with
`render.py --info`, which needs only the standard library.

`ModelView` keeps at most one render request in flight. Input that arrives
meanwhile is merged into the next request. Moving renders fast frames
(FXAA, no ambient occlusion); 200 ms after the last input, it asks for a full
frame (SSAA, ambient occlusion). Renders are capped at 4 megapixels.

## The render helper

`src/sashimi/render.py` runs once per preview. It keeps the model loaded in
f3d through the Python bindings and renders offscreen with EGL (falling back
to an offscreen GLX window when EGL isn't available). It owns the camera, applies the
same look as f3d's thumbnails (material, HDRI lighting, tone mapping), and
streams frames back.

Some f3d builds link jemalloc and fail with "cannot allocate memory in static
TLS block" when imported. The helper detects that and re-executes itself with
jemalloc preloaded.

### Protocol

The plugin and the helper talk over the helper's stdin and stdout. Each
command is one JSON object per line. Each reply is one JSON line, followed by
raw bytes for frames. The helper exits when its stdin closes, so it never
outlives the preview.

| Command | Reply |
| --- | --- |
| `{"cmd": "open", "path": P, "color": "#rrggbb", "width": W, "height": H}` | `{"type": "info", "dimensions": [x, y, z], "colors": bool, "sections": [...]}` |
| `{"cmd": "render", "seq": n, "quality": "fast" \| "full", "scale": s}` | `{"type": "frame", "seq": n, "width": W, "height": H, "stride": S}` + H×S bytes of RGBA, bottom row first |
| `{"cmd": "orbit", "azimuth": deg, "elevation": deg}` | none |
| `{"cmd": "pan", "fx": fraction, "fy": fraction}` | none |
| `{"cmd": "zoom", "factor": f}` (above 1 moves away) | none |
| `{"cmd": "reset"}` | none |
| `{"cmd": "color", "color": "#rrggbb"}` | none |
| `{"cmd": "coloring", "mode": "accent" \| "original"}` | none |
| `{"cmd": "resize", "width": W, "height": H}` | none |

`scale` (0 to 1, default 1) shrinks that frame only. While you drag, the view
lowers it until frames come quickly enough, and raises it again when there is
room. Full-quality frames are always full size.

Any failure replies `{"type": "error", "message": M, "cmd": C}`. A failure to
`open` ends the session; others are logged and the session continues. If the
helper itself dies during a preview, the plugin starts a new one, once. If
that one dies too, the still image takes over.

`sections` is a list of `{"title": T, "rows": [[label, value], ...]}`, ready
to display. Numbers and dates are formatted in the user's locale.

Two more modes help outside a preview:

- `render.py --info PATH` prints the metadata as JSON, without f3d.
- `render.py --check` exits successfully if the f3d bindings load.

### Original colors

How f3d shows the colors stored in a file depends on the format, so the format
table in `render.py` says which way to use. For CAD formats and PLY, *direct*
coloring switches at once. For formats with materials, setting a color
overwrites them, and only loading the file again without one brings them back;
the helper keeps the camera in place while it does. `colors` in the `info`
reply is false for formats without colors, and for PLY files whose header
lists none.

### Camera

The camera is a turntable: azimuth turns around the model's up axis,
elevation tilts toward it and is clamped between 1° and 179° from the up axis,
so the view never flips. Pan moves the camera and its focal point together,
in screen space. Zoom moves the camera along its view direction, between
0.05× and 20× the initial distance.

### Metadata and dimensions

Metadata comes from the file itself, with the standard library only: 3MF is a
zip of XML and slicer configs (JSON for Bambu Studio and OrcaSlicer, INI-like
for PrusaSlicer), STEP has a plain-text header, and STL has its 80-byte header.

f3d's Python API doesn't expose the bounding box, so the helper captures it
from f3d's scene-info log. That log is only precise at debug verbosity and
with `LC_NUMERIC=C`, which the helper keeps while formatting numbers for the
user's locale itself.

## The thumbnail service

`src/sashimi-accent-sync.py` runs as the `sashimi-accent-sync.service` user
unit. It watches `org.gnome.desktop.interface accent-color` with
`gsettings monitor`, and on each change:

1. **Rewrites the thumbnailers.** For each system
   `f3d-plugin-*.thumbnailer`, it writes a copy to
   `~/.local/share/thumbnailers/` with `--color` set to the accent and
   `--coloring-mode=material` (so STEP files don't use their own colors). The
   copies start with a marker comment. Files without the marker belong to the
   user: the service changes only their color options.
2. **Purges thumbnails.** It deletes cached thumbnails in
   `~/.cache/thumbnails/` whose `Thumb::URI` points to a 3D model.
3. **Nudges GNOME Files.** Files keeps thumbnails in memory and draws a new
   one only when a file's modification time changes. The service moves each
   affected model's mtime one second forward, then restores the exact
   original three seconds later, unless the file was modified in between.

## Tests

See [Development](development.md#tests).
