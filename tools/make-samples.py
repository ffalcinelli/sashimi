#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Fabio Falcinelli
"""Regenerate the sample models in docs/samples/.

All samples are original and dedicated to the public domain (CC0 1.0). The
STL and 3MF need only the standard library; the STEP
needs build123d (``pip install build123d``) and is skipped without it.

Usage: tools/make-samples.py [OUTDIR]
"""

import json
import math
import struct
import sys
import zipfile
from pathlib import Path

LAYERS, SEG, HEIGHT = 48, 96, 120.0
# Kept as is so the file matches the README screenshot.
STL_HEADER = b"nautilus-3d-preview sample vase"


def vase_mesh():
    """A twisted, six-lobed vase: (vertices, triangles), outward winding."""
    def radius(t, z):
        base = 32 + 10 * math.sin(math.pi * z / HEIGHT * 1.3)
        return base * (1 + 0.12 * math.cos(6 * t))

    verts = []
    for i in range(LAYERS + 1):
        z = HEIGHT * i / LAYERS
        twist = math.radians(90) * z / HEIGHT
        for k in range(SEG):
            t = 2 * math.pi * k / SEG
            r = radius(t, z)
            verts.append((r * math.cos(t + twist), r * math.sin(t + twist), z))
    center = len(verts)
    verts.append((0.0, 0.0, 0.0))

    tris = []
    for i in range(LAYERS):
        a, b = i * SEG, (i + 1) * SEG
        for k in range(SEG):
            k2 = (k + 1) % SEG
            tris += [(a + k, a + k2, b + k2), (a + k, b + k2, b + k)]
    for k in range(SEG):
        tris.append((center, (k + 1) % SEG, k))
    return verts, tris


def normal(p, q, r):
    u = [q[i] - p[i] for i in range(3)]
    v = [r[i] - p[i] for i in range(3)]
    n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    length = math.sqrt(sum(x * x for x in n)) or 1
    return tuple(x / length for x in n)


def write_stl(path, verts, tris):
    with open(path, "wb") as f:
        f.write(STL_HEADER.ljust(80, b" "))
        f.write(struct.pack("<I", len(tris)))
        for tri in tris:
            p, q, r = (verts[i] for i in tri)
            f.write(struct.pack("<12fH", *normal(p, q, r), *p, *q, *r, 0))


# Slicers store HTML descriptions, often escaped twice; mimic that.
DESCRIPTION = ("&amp;lt;p&amp;gt;A six-lobed vase with a quarter turn of twist, "
               "generated for the sashimi documentation.&amp;lt;/p&amp;gt;")


def write_3mf(path, verts, tris):
    vertices = "\n".join(f'     <vertex x="{x:.4f}" y="{y:.4f}" z="{z:.4f}"/>' for x, y, z in verts)
    triangles = "\n".join(f'     <triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in tris)
    model = f"""<?xml version="1.0" encoding="UTF-8"?>
<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">
 <metadata name="Title">Twisted vase</metadata>
 <metadata name="Designer">sashimi</metadata>
 <metadata name="License">CC0-1.0</metadata>
 <metadata name="Application">sashimi make-samples</metadata>
 <metadata name="CreationDate">2026-12-11</metadata>
 <metadata name="Description">{DESCRIPTION}</metadata>
 <resources>
  <object id="1" type="model">
   <mesh>
    <vertices>
{vertices}
    </vertices>
    <triangles>
{triangles}
    </triangles>
   </mesh>
  </object>
 </resources>
 <build>
  <item objectid="1"/>
 </build>
</model>
"""
    content_types = """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
 <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
 <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>
 <Default Extension="config" ContentType="text/plain"/>
</Types>
"""
    rels = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
 <Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>
</Relationships>
"""
    # Same keys Bambu Studio / OrcaSlicer write; values are illustrative.
    project = {
        "printer_model": "Example Printer 220",
        "printer_settings_id": "Example Printer 220 0.4 nozzle",
        "nozzle_diameter": ["0.4"],
        "layer_height": "0.2",
        "filament_type": ["PLA", "PETG"],
        "filament_settings_id": ["Generic PLA", "Generic PETG"],
        "print_settings_id": "0.20mm Standard",
    }
    slice_info = """<?xml version="1.0" encoding="UTF-8"?>
<config>
  <plate>
    <metadata key="index" value="1"/>
    <metadata key="prediction" value="9420"/>
    <metadata key="weight" value="41.7"/>
  </plate>
</config>
"""
    entries = {
        "[Content_Types].xml": content_types,
        "_rels/.rels": rels,
        "3D/3dmodel.model": model,
        "Metadata/project_settings.config": json.dumps(project, indent=4),
        "Metadata/slice_info.config": slice_info,
    }
    with zipfile.ZipFile(path, "w") as z:
        for name, data in entries.items():
            # fixed timestamps keep the file byte-for-byte reproducible
            info = zipfile.ZipInfo(name, date_time=(2026, 12, 11, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)


def write_step(path):
    """An L-shaped mounting bracket with a rib, holes and rounded corners."""
    try:
        from build123d import (
            Align,
            Axis,
            Box,
            BuildPart,
            BuildSketch,
            Cylinder,
            Location,
            Locations,
            Mode,
            Plane,
            Polygon,
            export_step,
            extrude,
            fillet,
        )
    except ImportError:
        print("build123d not available: skipping the STEP sample", file=sys.stderr)
        return False

    bottom = (Align.CENTER, Align.CENTER, Align.MIN)
    with BuildPart() as bracket:
        Box(60, 40, 5, align=bottom)                       # base plate
        with Locations((0, 17.5, 0)):
            Box(60, 5, 45, align=bottom)                   # upright
        with BuildSketch(Plane.YZ):                        # triangular gusset
            Polygon((15, 5), (15, 28), (-5, 5), align=None)
        extrude(amount=3, both=True)
        fillet(bracket.edges().filter_by(Axis.Z).group_by(Axis.Y)[0], radius=6)
        with Locations((-20, -8, 0), (20, -8, 0)):
            Cylinder(3.2, 5, align=bottom, mode=Mode.SUBTRACT)
        with Locations(Location((-18, 17.5, 32), (90, 0, 0)),
                       Location((18, 17.5, 32), (90, 0, 0))):
            Cylinder(3.2, 5, mode=Mode.SUBTRACT)
    export_step(bracket.part, str(path))
    return True


def write_colors_step(path):
    """A two-part knob: an orange cap on a gray base, colors stored in the file."""
    try:
        from build123d import Align, Color, Compound, Cylinder, Pos, export_step, fillet
    except ImportError:
        return False

    bottom = (Align.CENTER, Align.CENTER, Align.MIN)
    base = Cylinder(20, 8, align=bottom)
    base.label, base.color = "base", Color(0.35, 0.37, 0.4)
    cap = Cylinder(14, 18, align=bottom)
    cap = Pos(0, 0, 8) * fillet(cap.edges().group_by()[-1], radius=4)
    cap.label, cap.color = "cap", Color(1.0, 0.35, 0.0)
    export_step(Compound(label="knob", children=[base, cap]), str(path))
    return True


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "docs" / "samples"
    out.mkdir(parents=True, exist_ok=True)
    verts, tris = vase_mesh()
    write_stl(out / "sample-vase.stl", verts, tris)
    write_3mf(out / "sample-vase.3mf", verts, tris)
    write_step(out / "sample-bracket.step")
    write_colors_step(out / "sample-knob.step")
    print(f"samples written to {out}")


if __name__ == "__main__":
    main()
