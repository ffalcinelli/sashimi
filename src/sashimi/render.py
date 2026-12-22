#!/usr/bin/python3 -I
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Fabio Falcinelli
"""sashimi render helper: keeps one 3D model loaded in f3d and streams frames.

Spawned by the sashimi sushi plugin, one process per previewed file.

Protocol: one JSON object per line on stdin. Every reply on stdout is one
JSON line, optionally followed by raw bytes (frames). The process exits on
stdin EOF.

  {"cmd": "open", "path": P, "color": "#rrggbb", "width": W, "height": H}
      -> {"type": "info", "dimensions": [x, y, z] | null, "colors": bool,
          "sections": [...]}   (colors: whether the "original" mode is of use)
  {"cmd": "orbit", "azimuth": deg, "elevation": deg}
  {"cmd": "pan", "fx": fraction_of_width, "fy": fraction_of_height}
  {"cmd": "zoom", "factor": f}           (> 1 moves away)
  {"cmd": "reset"}
  {"cmd": "color", "color": "#rrggbb"}
  {"cmd": "coloring", "mode": "accent" | "original"}
      the color above, or the colors stored in the file
  {"cmd": "resize", "width": W, "height": H}
  {"cmd": "render", "seq": n, "quality": "fast" | "full", "scale": s}
      scale (0 to 1, default 1) shrinks this frame only
      -> {"type": "frame", "seq": n, "width": W, "height": H, "stride": S}
         followed by H*S bytes of RGBA, bottom row first
  any failure -> {"type": "error", "message": M}

Run as `render.py --info PATH` to print only the file metadata (no f3d),
or `render.py --check` to test that the f3d bindings load.
"""

import html
import json
import locale
import math
import os
import re
import struct
import sys
import time
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import NamedTuple

# Dates follow the user's locale. Numbers too, but LC_NUMERIC must stay "C"
# for f3d/VTK (a decimal comma makes them round their log output).
locale.setlocale(locale.LC_TIME, "")
try:
    locale.setlocale(locale.LC_NUMERIC, "")
    _conv = locale.localeconv()
finally:
    locale.setlocale(locale.LC_NUMERIC, "C")
DECIMAL = _conv.get("decimal_point") or "."
THOUSANDS = _conv.get("thousands_sep") or ""

# --------------------------------------------------------------------------
# Metadata (standard library only)
# --------------------------------------------------------------------------


class Format(NamedTuple):
    name: str
    z_up: bool  # as in f3d's thumbnail config; otherwise Y is up
    unit: str   # "" when the format doesn't say and there is no convention
    # How f3d shows the colors stored in the file: "direct" coloring, or
    # "reload" the scene without our color. "" if the format has none.
    colors: str = ""


ASSUMED_MM = "mm (assumed)"

FORMATS = {
    ".stl": Format("STL", True, ASSUMED_MM),
    ".3mf": Format("3MF", True, "mm", "reload"),
    ".off": Format("OFF", True, ASSUMED_MM),
    ".obj": Format("Wavefront OBJ", False, ASSUMED_MM, "reload"),
    ".ply": Format("PLY", False, ASSUMED_MM, "direct"),
    # f3d converts STEP and IGES to mm; the others are in mm by definition
    ".step": Format("STEP", True, "mm", "direct"),
    ".stp": Format("STEP", True, "mm", "direct"),
    ".iges": Format("IGES", True, "mm", "direct"),
    ".igs": Format("IGES", True, "mm", "direct"),
    ".fcstd": Format("FreeCAD", True, "mm", "direct"),
    ".xbf": Format("Open CASCADE XBF", True, "mm", "direct"),
    ".brep": Format("Open CASCADE BREP", True, ASSUMED_MM),
    ".gltf": Format("glTF", False, "m", "reload"),
    ".glb": Format("glTF binary (GLB)", False, "m", "reload"),
    ".drc": Format("Draco", False, ""),
    ".3ds": Format("3D Studio", True, "", "reload"),
    ".fbx": Format("FBX", False, "", "reload"),
    ".dae": Format("COLLADA", False, "", "reload"),
    ".wrl": Format("VRML", False, "", "reload"),
    ".vrml": Format("VRML", False, "", "reload"),
    ".usd": Format("USD", False, "", "reload"),
    ".usda": Format("USD (text)", False, "", "reload"),
    ".usdc": Format("USD (binary)", False, "", "reload"),
    ".usdz": Format("USD (zipped)", False, "", "reload"),
}


def format_of(path):
    ext = Path(path).suffix.lower()
    return FORMATS.get(ext) or Format(ext.lstrip(".").upper(), False, "")


def fmt_int(n):
    return f"{int(n):,}".replace(",", THOUSANDS)


def fmt_num(x, digits=1):
    """Fixed decimals, trailing zeros dropped, locale separators."""
    s = f"{x:,.{digits}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s.replace(",", "\0").replace(".", DECIMAL).replace("\0", THOUSANDS)


def fmt_dimensions(dims, unit):
    digits = 1 if max(dims) >= 10 else 3  # small models, or large units
    return f"{' × '.join(fmt_num(d, digits) for d in dims)} {unit.partition(' ')[0]}".rstrip()


def fmt_size(n):
    for unit in ("B", "kB", "MB", "GB"):
        if n < 1000 or unit == "GB":
            return f"{fmt_num(n, 1)} {unit}" if unit != "B" else f"{n} B"
        n /= 1000


def fmt_duration(seconds):
    m = round(seconds / 60)
    return f"{m // 60} h {m % 60:02d} min" if m >= 60 else f"{m} min"


def clean_text(s, limit=240):
    # Slicer descriptions are often HTML, sometimes escaped twice.
    s = html.unescape(html.unescape(s or ""))
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= limit else s[:limit - 1].rstrip() + "…"


def printable(b):
    s = b.decode("latin-1").replace("\0", " ")
    s = "".join(c for c in s if c.isprintable())
    return re.sub(r"\s+", " ", s).strip()


class Meta:
    def __init__(self, fmt=Format("", False, "mm")):  # noqa: B008 (immutable)
        self.format = fmt.name
        self.unit = fmt.unit
        self.colors = fmt.colors
        self.file = []      # rows: [label, value]
        self.print = []
        self.cad = []

    def add(self, rows, label, value):
        if value not in (None, "", [], ()):
            rows.append([label, str(value)])


def meta_stl(path, m):
    size = path.stat().st_size
    with path.open("rb") as f:
        head = f.read(84)
    if len(head) == 84 and 84 + 50 * struct.unpack("<I", head[80:84])[0] == size:
        m.format = "STL (binary)"
        # Materialise-style headers carry binary colour data after COLOR=/MATERIAL=
        text = re.split(rb"COLOR=|MATERIAL=", head[:80])[0]
        m.add(m.file, "Header", printable(text))
    else:
        m.format = "STL (ASCII)"
        first = head.split(b"\n", 1)[0]
        m.add(m.file, "Solid", printable(first[5:]) if first.startswith(b"solid") else "")


def tag_3mf(name):
    return name.rpartition("}")[2]


def model_3mf(data):
    """(unit, metadata, build item count) of a 3MF model part.

    The mesh in <resources> can be hundreds of MB of XML, so parse only what
    comes before it, and count the items in the <build> that follows it.
    """
    try:
        mt = re.search(rb"<([\w.-]+:)?resources[\s/>]", data)
        prefix = mt.group(1) or b""
        build = data.rindex(b"<" + prefix + b"build", mt.end())
        root = ET.fromstring(data[:mt.start()] + b"</" + prefix + b"model>")
        tail = re.sub(rb"<!--.*?-->", b"", data[build:], flags=re.S)
        items = len(re.findall(rb"<" + re.escape(prefix) + rb"item[\s/>]", tail))
    except (AttributeError, ValueError, ET.ParseError):  # unusual layout: read it all
        root = ET.fromstring(data)
        items = sum(1 for el in root.iter() if tag_3mf(el.tag) == "item")
    md = {el.get("name"): (el.text or "").strip() for el in root
          if tag_3mf(el.tag) == "metadata" and el.get("name")}
    return root.get("unit", "millimeter"), md, items


def meta_3mf(path, m):
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        model_name = next((n for n in ("3D/3dmodel.model", "3D/3DModel.model")
                           if n in names), None)
        if model_name:
            unit, md, items = model_3mf(z.read(model_name))
            m.unit = {"micron": "µm", "millimeter": "mm", "centimeter": "cm",
                      "inch": "in", "foot": "ft", "meter": "m"}.get(unit, unit)
            m.add(m.file, "Title", md.get("Title"))
            m.add(m.file, "Designer", md.get("Designer"))
            m.add(m.file, "License", md.get("License"))
            m.add(m.file, "Application", md.get("Application"))
            m.add(m.file, "Created", md.get("CreationDate"))
            m.add(m.file, "Objects", fmt_int(items) if items else "")
            m.add(m.file, "Description", clean_text(md.get("Description")))

        if "Metadata/project_settings.config" in names:  # Bambu Studio / Orca
            cfg = json.loads(z.read("Metadata/project_settings.config"))
            slicer_print_settings(m, cfg)
        elif "Metadata/Slic3r_PE.config" in names:  # PrusaSlicer
            cfg = {}
            for line in z.read("Metadata/Slic3r_PE.config").decode("utf-8", "replace").splitlines():
                mt = re.match(r";\s*([\w-]+)\s*=\s*(.*)", line)
                if mt:
                    val = mt.group(2).strip()
                    cfg[mt.group(1)] = val.split(";") if ";" in val else val
            slicer_print_settings(m, cfg)

        if "Metadata/slice_info.config" in names:
            info = ET.fromstring(z.read("Metadata/slice_info.config"))
            seconds = grams = 0.0
            for el in info.iter("metadata"):
                if el.get("key") == "prediction":
                    seconds += float(el.get("value") or 0)
                elif el.get("key") == "weight":
                    grams += float(el.get("value") or 0)
            if seconds:
                m.add(m.print, "Print time", fmt_duration(seconds))
            if grams:
                m.add(m.print, "Filament used", f"{fmt_num(grams)} g")


def first(v):
    return v[0] if isinstance(v, list) and v else v


def unique(v):
    items = v if isinstance(v, list) else [v] if v else []
    return ", ".join(dict.fromkeys(i for i in items if i))


def slicer_print_settings(m, cfg):
    m.add(m.print, "Printer", cfg.get("printer_model") or first(cfg.get("printer_settings_id")))
    nozzle = first(cfg.get("nozzle_diameter"))
    m.add(m.print, "Nozzle", f"{fmt_num(float(nozzle), 2)} mm" if nozzle else "")
    layer = first(cfg.get("layer_height"))
    m.add(m.print, "Layer height", f"{fmt_num(float(layer), 2)} mm" if layer else "")
    m.add(m.print, "Filaments", unique(cfg.get("filament_type")))
    m.add(m.print, "Process", first(cfg.get("print_settings_id")))


STEP_SCHEMAS = [("10303 442", "AP242"), ("AP242", "AP242"),
                ("AUTOMOTIVE_DESIGN", "AP214"), ("10303 214", "AP214"),
                ("CONFIG_CONTROL_DESIGN", "AP203"), ("10303 203", "AP203")]


def step_decode(s):
    s = s.replace("''", "'")
    s = re.sub(r"\\X2\\((?:[0-9A-F]{4})+)\\X0\\",
               lambda mt: bytes.fromhex(mt.group(1)).decode("utf-16-be"), s)
    s = re.sub(r"\\X\\([0-9A-F]{2})", lambda mt: chr(int(mt.group(1), 16)), s)
    return s


def step_args(text, keyword):
    """Parse KEYWORD( ... ); from a STEP header into nested lists of strings."""
    mt = re.search(keyword + r"\s*\(", text)
    if not mt:
        return []
    tokens = re.finditer(r"'((?:[^']|'')*)'|(\()|(\))|(\$)", text[mt.end():])
    stack = [[]]
    for tok in tokens:
        if tok.group(1) is not None:
            stack[-1].append(step_decode(tok.group(1)))
        elif tok.group(2):
            stack.append([])
        elif tok.group(3):
            if len(stack) == 1:
                break
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append("")
    return stack[0]


def meta_step(path, m):
    with path.open("rb") as f:
        text = f.read(65536).decode("latin-1")
    header = text.split("ENDSEC", 1)[0]
    schema = " ".join(str(x) for x in step_args(header, "FILE_SCHEMA"))
    ap = next((name for key, name in STEP_SCHEMAS if key in schema), "")
    m.format = f"STEP {ap}".strip()
    fn = step_args(header, "FILE_NAME")

    def at(i):
        v = fn[i] if len(fn) > i else ""
        v = unique([x for x in v if x and x != "Author"]) if isinstance(v, list) else v
        return v

    m.add(m.cad, "Name", at(0))
    m.add(m.cad, "Created", at(1).replace("T", " ") if at(1) else "")
    m.add(m.cad, "Author", at(2))
    m.add(m.cad, "Organization", at(3))
    m.add(m.cad, "Exporter", at(4))
    m.add(m.cad, "CAD system", at(5))
    desc = step_args(header, "FILE_DESCRIPTION")
    if desc and isinstance(desc[0], list):
        m.add(m.cad, "Description", clean_text(unique(desc[0])))


def meta_gltf(path, m):
    with path.open("rb") as f:
        if path.suffix.lower() == ".glb":
            f.read(12)
            length, _type = struct.unpack("<II", f.read(8))
            doc = json.loads(f.read(length))
        else:
            doc = json.load(f)
    asset = doc.get("asset", {})
    m.add(m.file, "Generator", asset.get("generator"))
    m.add(m.file, "Copyright", asset.get("copyright"))


def meta_obj(path, m):
    with path.open("rb") as f:
        for line in f.read(4096).splitlines():
            if line.startswith(b"#") and line[1:].strip():
                m.add(m.file, "Comment", printable(line[1:]))
                break


def meta_ply(path, m):
    with path.open("rb") as f:
        header = f.read(65536).partition(b"end_header")[0]
    if not re.search(rb"^property\s+\w+\s+(diffuse_)?red\s*$", header, re.M):
        m.colors = ""  # f3d would paint the normals instead


PARSERS = {".stl": meta_stl, ".ply": meta_ply, ".3mf": meta_3mf, ".step": meta_step,
           ".stp": meta_step, ".gltf": meta_gltf, ".glb": meta_gltf,
           ".obj": meta_obj}


def parse_metadata(path):
    path = Path(path)
    m = Meta(format_of(path))
    try:
        parser = PARSERS.get(path.suffix.lower())
        if parser:
            parser(path, m)
    except Exception as e:  # metadata is best effort
        print(f"sashimi: metadata: {e}", file=sys.stderr)
    st = path.stat()
    m.file[:0] = [["Format", m.format], ["Size", fmt_size(st.st_size)],
                  ["Modified", time.strftime("%x %X", time.localtime(st.st_mtime))]]
    return m


def info_reply(m, model_rows=(), dimensions=None):
    sections = [{"title": "Model", "rows": list(model_rows)},
                {"title": "File", "rows": m.file}]
    if m.print:
        sections.append({"title": "Print", "rows": m.print})
    if m.cad:
        sections.append({"title": "CAD", "rows": m.cad})
    return {"type": "info", "dimensions": dimensions, "unit": m.unit,
            "colors": bool(m.colors), "sections": [s for s in sections if s["rows"]]}


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------

def import_f3d():
    try:
        import f3d
        return f3d
    except ImportError as e:
        # Some f3d builds link jemalloc, which can't be dlopen()ed late.
        if "TLS" in str(e) and not os.environ.get("SASHIMI_REEXEC"):
            import ctypes.util
            lib = ctypes.util.find_library("jemalloc")
            if lib:
                env = dict(os.environ, SASHIMI_REEXEC="1",
                           LD_PRELOAD=f"{os.environ.get('LD_PRELOAD', '')} {lib}".strip())
                os.execve(sys.executable, [sys.executable, "-I", *sys.argv], env)
        raise


def hex_rgb(h):
    h = h.lstrip("#")
    return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]


def v_add(a, b): return [a[i] + b[i] for i in range(3)]
def v_sub(a, b): return [a[i] - b[i] for i in range(3)]
def v_mul(a, k): return [x * k for x in a]
def v_dot(a, b): return sum(a[i] * b[i] for i in range(3))
def v_len(a): return math.sqrt(v_dot(a, a))
def v_norm(a): return v_mul(a, 1 / (v_len(a) or 1))
def v_cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def rotate(v, axis, deg):
    """Rodrigues rotation of v around unit axis."""
    t = math.radians(deg)
    c, s = math.cos(t), math.sin(t)
    return v_add(v_add(v_mul(v, c), v_mul(v_cross(axis, v), s)),
                 v_mul(axis, v_dot(axis, v) * (1 - c)))


class Renderer:
    def __init__(self, f3d):
        self.f3d = f3d
        f3d.Log.set_verbose_level(f3d.Log.VerboseLevel.QUIET)
        f3d.Engine.autoload_plugins()
        try:
            self.engine = f3d.Engine.create_egl()
        except Exception:
            self.engine = f3d.Engine.create(True)
        self.opts = self.engine.options
        self.opts.update({
            "model.material.roughness": 0.35,
            "model.material.metallic": 0.15,
            "render.light.intensity": 1.3,
            "render.hdri.ambient": True,
            "render.effect.tone_mapping": True,
            "ui.axis": False,
            "render.grid.enable": False,
        })
        self.up = [0, 0, 1]
        self.home = None
        self.path = None
        self.color = None       # the accent color
        self.colors = ""        # Format.colors of the open file
        self.original = False   # showing the file's own colors

    def open(self, path, color, width, height):
        m = parse_metadata(path)
        z_up = format_of(path).z_up
        self.up = [0.0, 0.0, 1.0] if z_up else [0.0, 1.0, 0.0]
        direction = [-1.0, 1.0, -0.5] if z_up else [-1.0, -0.5, -1.0]
        self.opts["scene.up_direction"] = "+Z" if z_up else "+Y"
        self.path, self.colors, self.original = path, m.colors, False
        self.opts["model.coloring"] = "material"
        self.set_color(color)
        self.resize(width, height)
        self.engine.scene.clear()
        self.engine.scene.add(path)

        cam = self.engine.window.camera
        fp = list(cam.focal_point)
        cam.position = v_sub(fp, v_norm(direction))
        cam.view_up = self.up
        cam.reset_to_bounds()
        self.home = (list(cam.position), list(cam.focal_point))

        info = self.engine.scene.get_scene_info()
        dims = self.bounds_size()
        rows = []
        if dims:
            rows.append(["Dimensions", fmt_dimensions(dims, m.unit)])
        rows.append(["Triangles", fmt_int(info.number_of_cells)])
        rows.append(["Vertices", fmt_int(info.number_of_points)])
        parts = [n.label for n in self.walk(self.engine.scene.get_scene_hierarchy())
                 if not n.has_children and n.label and n.label != "<object>"]
        if len(parts) > 1:
            rows.append(["Parts", fmt_int(len(parts))])
        if parts:
            rows.append(["Part names" if len(parts) > 1 else "Part",
                         clean_text(", ".join(parts), 160)])
        if m.unit:
            rows.append(["Units", m.unit])
        return info_reply(m, rows, dims)

    def walk(self, nodes):
        for n in nodes:
            yield n
            yield from self.walk(getattr(n, "children", []) or [])

    def bounds_size(self):
        """f3d doesn't expose bounds; read them from print_scene_info's log."""
        f3d = self.f3d
        lines = []
        f3d.Log.forward(lambda _level, msg: lines.append(msg))
        f3d.Log.set_verbose_level(f3d.Log.VerboseLevel.DEBUG)  # INFO rounds
        try:
            self.engine.interactor.trigger_command("print_scene_info")
        except Exception:
            return None
        finally:
            f3d.Log.set_verbose_level(f3d.Log.VerboseLevel.QUIET)
            f3d.Log.forward(None)
        num = r"(-?[\d.]+(?:e[-+]?\d+)?)"
        mt = re.search(rf"{num} ≤ x ≤ {num}, {num} ≤ y ≤ {num}, {num} ≤ z ≤ {num}",
                       "\n".join(lines))
        if not mt:
            return None
        v = [float(x) for x in mt.groups()]
        dims = [v[1] - v[0], v[3] - v[2], v[5] - v[4]]
        return dims if min(dims) >= 0 else None  # VTK's empty bounds are inverted

    def set_color(self, color):
        self.color = color
        if not self.original:
            self.opts["model.color.rgb"] = hex_rgb(color)

    def set_coloring(self, mode):
        original = mode == "original" and self.colors != ""
        if original == self.original:
            return
        self.original = original
        if self.colors == "direct":
            self.opts["model.coloring"] = "direct" if original else "material"
        elif original:
            # f3d overwrites the materials when a color is set, and restores
            # them only by loading the file again.
            self.opts.remove_value("model.color.rgb")
            self.reload()
        self.set_color(self.color)

    def reload(self):
        cam = self.engine.window.camera
        view = *(list(v) for v in (cam.position, cam.focal_point, cam.view_up)), cam.view_angle
        self.engine.scene.clear()
        self.engine.scene.add(self.path)
        cam.position, cam.focal_point, cam.view_up, cam.view_angle = view

    def resize(self, width, height):
        self.size = (max(16, int(width)), max(16, int(height)))
        self.engine.window.size = self.size

    # turntable camera: view-up stays on the scene up axis
    def orbit(self, azimuth, elevation):
        cam = self.engine.window.camera
        fp, pos = list(cam.focal_point), list(cam.position)
        offset = v_sub(pos, fp)
        offset = rotate(offset, self.up, azimuth)
        right = v_norm(v_cross(v_mul(offset, -1), self.up))
        angle = math.degrees(math.acos(max(-1, min(1, v_dot(v_norm(offset), self.up)))))
        # angle from up axis: keep between 1° and 179°
        new_angle = max(1.0, min(179.0, angle - elevation))
        offset = rotate(offset, right, new_angle - angle)
        cam.position = v_add(fp, offset)
        cam.view_up = self.up

    def pan(self, fx, fy):
        cam = self.engine.window.camera
        fp, pos = list(cam.focal_point), list(cam.position)
        view = v_sub(fp, pos)
        dist = v_len(view)
        right = v_norm(v_cross(view, self.up))
        cam_up = v_norm(v_cross(right, view))
        h = 2 * dist * math.tan(math.radians(cam.view_angle) / 2)
        w = h * self.engine.window.width / max(1, self.engine.window.height)
        move = v_add(v_mul(right, -fx * w), v_mul(cam_up, fy * h))
        cam.focal_point = v_add(fp, move)
        cam.position = v_add(pos, move)
        cam.view_up = self.up

    def zoom(self, factor):
        cam = self.engine.window.camera
        fp, pos = list(cam.focal_point), list(cam.position)
        cam.position = v_add(fp, v_mul(v_sub(pos, fp), max(0.05, min(20, factor))))

    def reset(self):
        cam = self.engine.window.camera
        cam.position, cam.focal_point = self.home
        cam.view_up = self.up

    def render(self, quality, scale=1):
        full = quality == "full"
        scale = max(0.1, min(1, scale))
        self.engine.window.size = tuple(max(16, round(n * scale)) for n in self.size)
        self.opts["render.effect.antialiasing.mode"] = "ssaa" if full else "fxaa"
        self.opts["render.effect.ambient_occlusion"] = full
        img = self.engine.window.render_to_image(True)
        return img.width, img.height, img.channel_count, img.content


def serve():
    # Import first: it may re-exec this process (jemalloc workaround), which
    # must happen while stdout is still the protocol pipe.
    try:
        f3d = import_f3d()
        f3d_error = None
    except Exception as e:
        f3d, f3d_error = None, e

    # f3d and VTK may print to stdout: keep it for the protocol only.
    proto = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)
    sys.stdout = sys.stderr

    def send(obj, payload=None):
        proto.write(json.dumps(obj).encode() + b"\n")
        if payload is not None:
            proto.write(payload)
        proto.flush()

    try:
        if f3d_error:
            raise f3d_error
        renderer = Renderer(f3d)
    except Exception as e:
        send({"type": "error", "message": f"f3d unavailable: {e}", "fatal": True})
        return 1

    for line in sys.stdin.buffer:
        if not line.strip():
            continue
        cmd = None
        try:
            cmd = json.loads(line)
            name = cmd.get("cmd")
            if name == "open":
                send(renderer.open(cmd["path"], cmd["color"], cmd["width"], cmd["height"]))
            elif name == "render":
                w, h, ch, data = renderer.render(cmd.get("quality", "full"), cmd.get("scale", 1))
                if ch != 4:
                    raise RuntimeError(f"unexpected {ch}-channel image")
                send({"type": "frame", "seq": cmd.get("seq", 0),
                      "width": w, "height": h, "stride": w * 4}, data)
            elif name == "orbit":
                renderer.orbit(cmd.get("azimuth", 0), cmd.get("elevation", 0))
            elif name == "pan":
                renderer.pan(cmd.get("fx", 0), cmd.get("fy", 0))
            elif name == "zoom":
                renderer.zoom(cmd.get("factor", 1))
            elif name == "reset":
                renderer.reset()
            elif name == "color":
                renderer.set_color(cmd["color"])
            elif name == "coloring":
                renderer.set_coloring(cmd["mode"])
            elif name == "resize":
                renderer.resize(cmd["width"], cmd["height"])
            else:
                raise ValueError(f"unknown command {name!r}")
        except Exception as e:
            send({"type": "error", "message": str(e), "cmd": cmd.get("cmd") if isinstance(cmd, dict) else None})
    return 0


def main():
    if sys.argv[1:] == ["--check"]:
        f3d = import_f3d()
        print(f"f3d {f3d.Engine.get_lib_info().version}")
        return 0
    if len(sys.argv) == 3 and sys.argv[1] == "--info":
        print(json.dumps(info_reply(parse_metadata(sys.argv[2])), indent=2, ensure_ascii=False))
        return 0
    return serve()


if __name__ == "__main__":
    sys.exit(main())
