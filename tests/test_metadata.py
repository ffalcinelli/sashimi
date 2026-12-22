# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Fabio Falcinelli
"""Metadata parsing in render.py (standard library only, no f3d needed)."""

import json
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path

from _util import RENDER_PY, SAMPLES, SYNC_PY, load

render = load("render", RENDER_PY)


def rows(meta, attr):
    return dict(getattr(meta, attr))


class Formatting(unittest.TestCase):
    def setUp(self):
        self._saved = render.DECIMAL, render.THOUSANDS

    def tearDown(self):
        render.DECIMAL, render.THOUSANDS = self._saved

    def test_c_style(self):
        render.DECIMAL, render.THOUSANDS = ".", ","
        self.assertEqual(render.fmt_int(25330), "25,330")
        self.assertEqual(render.fmt_num(22.576), "22.6")
        self.assertEqual(render.fmt_num(110.0), "110")
        self.assertEqual(render.fmt_num(1234.5), "1,234.5")

    def test_italian_style(self):
        render.DECIMAL, render.THOUSANDS = ",", "."
        self.assertEqual(render.fmt_int(25330), "25.330")
        self.assertEqual(render.fmt_num(1234.56, 2), "1.234,56")

    def test_size_and_duration(self):
        render.DECIMAL, render.THOUSANDS = ".", ","
        self.assertEqual(render.fmt_size(512), "512 B")
        self.assertEqual(render.fmt_size(465684), "465.7 kB")
        self.assertEqual(render.fmt_duration(9420), "2 h 37 min")
        self.assertEqual(render.fmt_duration(600), "10 min")

    def test_dimensions_precision_and_unit(self):
        render.DECIMAL, render.THOUSANDS = ".", ","
        self.assertEqual(render.fmt_dimensions([89.28, 93.86, 120], "mm (assumed)"), "89.3 × 93.9 × 120 mm")
        self.assertEqual(render.fmt_dimensions([0.1092, 0.26, 0.1], "m"), "0.109 × 0.26 × 0.1 m")
        self.assertEqual(render.fmt_dimensions([1, 2, 30], ""), "1 × 2 × 30")

    def test_clean_text_strips_double_escaped_html(self):
        self.assertEqual(render.clean_text("&amp;lt;p&amp;gt;Hello&amp;lt;br&amp;gt;world&amp;lt;/p&amp;gt;"),
                         "Hello world")
        self.assertTrue(render.clean_text("x" * 500, 20).endswith("…"))


class Stl(unittest.TestCase):
    def write(self, data):
        f = tempfile.NamedTemporaryFile(suffix=".stl", delete=False)
        f.write(data)
        f.close()
        self.addCleanup(Path(f.name).unlink)
        return Path(f.name)

    def test_binary_sample(self):
        m = render.parse_metadata(SAMPLES / "sample-vase.stl")
        self.assertEqual(m.format, "STL (binary)")
        self.assertEqual(rows(m, "file")["Header"], "nautilus-3d-preview sample vase")
        self.assertEqual(m.unit, "mm (assumed)")

    def test_materialise_color_header_is_cut(self):
        header = b"STLB ATF 10.13.0.1454 COLOR=\xff\x80\x00\xff".ljust(80, b"\0")
        m = render.parse_metadata(self.write(header + struct.pack("<I", 0)))
        self.assertEqual(rows(m, "file")["Header"], "STLB ATF 10.13.0.1454")

    def test_ascii(self):
        m = render.parse_metadata(self.write(b"solid gear_v2\nfacet normal 0 0 1\nendsolid\n"))
        self.assertEqual(m.format, "STL (ASCII)")
        self.assertEqual(rows(m, "file")["Solid"], "gear_v2")


class ThreeMF(unittest.TestCase):
    def test_sample_with_slicer_settings(self):
        m = render.parse_metadata(SAMPLES / "sample-vase.3mf")
        f, p = rows(m, "file"), rows(m, "print")
        self.assertEqual(f["Title"], "Twisted vase")
        self.assertEqual(f["Designer"], "sashimi")
        self.assertEqual(f["Objects"], "1")
        self.assertNotIn("<p>", f["Description"])
        self.assertEqual(p["Printer"], "Example Printer 220")
        self.assertEqual(p["Filaments"], "PLA, PETG")
        self.assertIn("2 h 37 min", p["Print time"])
        self.assertEqual(m.unit, "mm")

    def test_prusaslicer_config_and_units(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "p.3mf"
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("3D/3dmodel.model",
                           '<model unit="inch" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
                           '<metadata name="Application">PrusaSlicer-2.8</metadata>'
                           "<resources/><build><item objectid='1'/><item objectid='2'/></build></model>")
                z.writestr("Metadata/Slic3r_PE.config",
                           "; printer_model = MK4\n; layer_height = 0.15\n"
                           "; nozzle_diameter = 0.6\n; filament_type = PETG;PETG;PLA\n")
            m = render.parse_metadata(path)
            self.assertEqual(m.unit, "in")
            self.assertEqual(rows(m, "file")["Objects"], "2")
            p = rows(m, "print")
            self.assertEqual(p["Printer"], "MK4")
            self.assertEqual(p["Filaments"], "PETG, PLA")


class ThreeMFModel(unittest.TestCase):
    """model_3mf() skips the mesh, but must agree with a full parse."""

    CORE = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
    MESH = "<{p}object id='1'><{p}mesh/></{p}object>"

    def model(self, prefix="", build="<{p}build><{p}item objectid='1'/><{p}item objectid='1'/></{p}build>"):
        ns = f"xmlns:{prefix[:-1]}" if prefix else "xmlns"
        return (f'<?xml version="1.0" encoding="UTF-8"?><{{p}}model unit="inch" {ns}="{self.CORE}">'
                '<{p}metadata name="Title">Vàse &amp; co</{p}metadata>'
                f"<{{p}}resources>{self.MESH}</{{p}}resources>{build}</{{p}}model>"
                ).replace("{p}", prefix).encode()

    def test_plain_and_prefixed(self):
        for prefix in ("", "m:"):
            self.assertEqual(render.model_3mf(self.model(prefix)), ("inch", {"Title": "Vàse & co"}, 2))

    def test_mesh_is_not_parsed(self):
        data = self.model().replace(b"<mesh/>", b"<mesh><oops></mesh>")
        self.assertEqual(render.model_3mf(data)[2], 2)

    def test_commented_items_are_not_counted(self):
        data = self.model().replace(b"</build>", b"<!-- <item objectid='9'/> --></build>")
        self.assertEqual(render.model_3mf(data)[2], 2)

    def test_unusual_layouts_use_the_full_parse(self):
        self.assertEqual(render.model_3mf(self.model(build="")), ("inch", {"Title": "Vàse & co"}, 0))
        comment = self.model().replace(b"<metadata", b"<!-- <resources> --><metadata", 1)
        self.assertEqual(render.model_3mf(comment), ("inch", {"Title": "Vàse & co"}, 2))
        utf16 = self.model().decode().replace("UTF-8", "UTF-16").encode("utf-16")
        self.assertEqual(render.model_3mf(utf16), ("inch", {"Title": "Vàse & co"}, 2))

    def test_broken_xml_raises(self):
        with self.assertRaises(render.ET.ParseError):
            render.model_3mf(b"<model><metadata></model>")


class Step(unittest.TestCase):
    def test_args_nesting_and_escapes(self):
        header = ("FILE_NAME('part \\X2\\00E8\\X0\\','2024-01-02T03:04:05',('Ann','Bob'),"
                  "('ACME'),'proc','CAD 1.0','');")
        args = render.step_args(header, "FILE_NAME")
        self.assertEqual(args[0], "part è")
        self.assertEqual(args[2], ["Ann", "Bob"])
        self.assertEqual(args[5], "CAD 1.0")

    def test_quote_escape(self):
        self.assertEqual(render.step_args("FILE_NAME('it''s');", "FILE_NAME"), ["it's"])

    def test_sample(self):
        m = render.parse_metadata(SAMPLES / "sample-bracket.step")
        self.assertEqual(m.format, "STEP AP214")
        cad = rows(m, "cad")
        self.assertEqual(cad["CAD system"], "build123d")
        self.assertNotIn("Author", cad)  # the placeholder 'Author' is dropped

    def test_ap242(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.step"
            path.write_text("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION((''),'2;1');\n"
                            "FILE_NAME('x','2024-12-19T20:06:24Z',(''),(''),"
                            "'ST-DEVELOPER v20','ONSHAPE','');\n"
                            "FILE_SCHEMA(('AP242_MANAGED_MODEL_BASED_3D_ENGINEERING_MIM_LF "
                            "{ 1 0 10303 442 1 1 4 }'));\n"
                            "ENDSEC;\n")
            m = render.parse_metadata(path)
            self.assertEqual(m.format, "STEP AP242")
            self.assertEqual(rows(m, "cad")["CAD system"], "ONSHAPE")


class Gltf(unittest.TestCase):
    def test_gltf_and_glb(self):
        doc = {"asset": {"version": "2.0", "generator": "Blender 4.2"}}
        with tempfile.TemporaryDirectory() as tmp:
            gltf = Path(tmp) / "a.gltf"
            gltf.write_text(json.dumps(doc))
            self.assertEqual(rows(render.parse_metadata(gltf), "file")["Generator"], "Blender 4.2")

            chunk = json.dumps(doc).encode().ljust(64, b" ")
            glb = Path(tmp) / "a.glb"
            glb.write_bytes(b"glTF" + struct.pack("<II", 2, 20 + len(chunk))
                            + struct.pack("<II", len(chunk), 0x4E4F534A) + chunk)
            m = render.parse_metadata(glb)
            self.assertEqual(m.format, "glTF binary (GLB)")
            self.assertEqual(rows(m, "file")["Generator"], "Blender 4.2")


class Formats(unittest.TestCase):
    def test_thumbnail_service_knows_the_same_formats(self):
        sync = load("sashimi_accent_sync", SYNC_PY)
        self.assertEqual(sorted(sync.MODEL_EXTS), sorted(render.FORMATS))

    def test_names_and_units(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, fmt, unit in (("a.FCStd", "FreeCAD", "mm"), ("a.usda", "USD (text)", ""),
                                    ("a.OFF", "OFF", "mm (assumed)"), ("a.weird", "WEIRD", "")):
                path = Path(tmp) / name
                path.write_text("x")
                m = render.parse_metadata(path)
                self.assertEqual((rows(m, "file")["Format"], m.unit), (fmt, unit))


class Colors(unittest.TestCase):
    def test_ply_needs_a_color_property(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.ply"
            for prop, colors in (("uchar red", True), ("uchar diffuse_red", True), ("float nx", False)):
                for eol in ("\n", "\r\n"):
                    path.write_bytes(eol.join(["ply", "format ascii 1.0", "comment red", "element vertex 0",
                                               f"property {prop}", "end_header", ""]).encode())
                    self.assertIs(render.info_reply(render.parse_metadata(path))["colors"], colors, prop)

    def test_by_format(self):
        for name, colors in (("sample-vase.stl", False), ("sample-vase.3mf", True), ("sample-bracket.step", True)):
            self.assertIs(render.info_reply(render.parse_metadata(SAMPLES / name))["colors"], colors)


class InfoReply(unittest.TestCase):
    def test_sections_skip_empty(self):
        m = render.parse_metadata(SAMPLES / "sample-vase.stl")
        reply = render.info_reply(m, [["Triangles", "1"]], [1, 2, 3])
        self.assertEqual([s["title"] for s in reply["sections"]], ["Model", "File"])
        self.assertEqual(reply["dimensions"], [1, 2, 3])

    def test_broken_file_still_has_file_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken.3mf"
            path.write_bytes(b"not a zip")
            m = render.parse_metadata(path)
            self.assertEqual(rows(m, "file")["Format"], "3MF")


if __name__ == "__main__":
    unittest.main()
