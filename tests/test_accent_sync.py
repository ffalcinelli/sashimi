# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Fabio Falcinelli
"""sashimi-accent-sync: thumbnailer rewriting, thumbnail purging, mtime poke."""

import os
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from _util import SYNC_PY, load

SYSTEM_OCCT = """[Thumbnailer Entry]
Type=X-Thumbnailer
Name=f3d Thumbnailer (occt plugin)
TryExec=f3d
Exec=f3d --config=thumbnail --load-plugins=occt --verbose=quiet --output=%o --resolution=%s,%s %i
MimeType=model/step;
"""
SYSTEM_NATIVE = SYSTEM_OCCT.replace("occt", "native").replace("model/step", "model/stl")


def png_with_text(key, value, kind=b"tEXt"):
    """A minimal PNG-like blob: signature, one text chunk, IDAT, IEND."""
    def chunk(ctype, body):
        return struct.pack(">I", len(body)) + ctype + body + struct.pack(">I", zlib.crc32(ctype + body))
    if kind == b"tEXt":
        body = key + b"\0" + value
    elif kind == b"zTXt":
        body = key + b"\0\0" + zlib.compress(value)
    else:  # iTXt, uncompressed
        body = key + b"\0\0\0" + b"\0" + b"\0" + value
    return b"\x89PNG\r\n\x1a\n" + chunk(kind, body) + chunk(b"IDAT", b"") + chunk(b"IEND", b"")


class SyncTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp))
        self.sync = load("sashimi_accent_sync", SYNC_PY)
        system = self.tmp / "usr/share"
        (system / "thumbnailers").mkdir(parents=True)
        (system / "thumbnailers/f3d-plugin-occt.thumbnailer").write_text(SYSTEM_OCCT)
        (system / "thumbnailers/f3d-plugin-native.thumbnailer").write_text(SYSTEM_NATIVE)
        self.sync.DATA_DIRS = [system]
        self.sync.THUMBNAILERS = self.tmp / "home/.local/share/thumbnailers"
        self.sync.THUMB_CACHE = self.tmp / "home/.cache/thumbnails"
        self.sync.POKE_SETTLE = 0.01
        self.sync.log = lambda msg: None
        self.user = self.sync.THUMBNAILERS


class WithColor(SyncTestCase):
    def test_adds_color_and_material_coloring(self):
        out = self.sync.with_color(SYSTEM_OCCT, "#3584e4")
        self.assertIn("Exec=f3d --color=#3584e4 --coloring-mode=material --config=thumbnail", out)

    def test_replaces_color_and_keeps_existing_coloring_mode(self):
        text = SYSTEM_OCCT.replace("--verbose", "--color=#f0b44c --coloring-mode=scivis --verbose")
        out = self.sync.with_color(text, "#2190a4")
        self.assertIn("--color=#2190a4", out)
        self.assertNotIn("#f0b44c", out)
        self.assertIn("--coloring-mode=scivis", out)
        self.assertEqual(out.count("--coloring-mode"), 1)


class UpdateThumbnailers(SyncTestCase):
    def test_creates_managed_copies_then_is_idempotent(self):
        self.assertTrue(self.sync.update_thumbnailers("#3584e4"))
        occt = (self.user / "f3d-plugin-occt.thumbnailer").read_text()
        self.assertTrue(occt.startswith(self.sync.MARKER))
        self.assertIn("--color=#3584e4", occt)
        self.assertFalse(self.sync.update_thumbnailers("#3584e4"))
        self.assertTrue(self.sync.update_thumbnailers("#3a944a"))
        self.assertIn("#3a944a", (self.user / "f3d-plugin-occt.thumbnailer").read_text())

    def test_user_owned_file_only_gets_colors(self):
        self.user.mkdir(parents=True)
        mine = SYSTEM_NATIVE.replace("--verbose", "--background-color=#242730 --verbose")
        (self.user / "f3d-plugin-native.thumbnailer").write_text(mine)
        self.sync.update_thumbnailers("#e62d42")
        text = (self.user / "f3d-plugin-native.thumbnailer").read_text()
        self.assertFalse(text.startswith(self.sync.MARKER))
        self.assertIn("--background-color=#242730", text)
        self.assertIn("--color=#e62d42", text)

    def test_stale_managed_copy_is_removed(self):
        self.user.mkdir(parents=True)
        stale = self.user / "f3d-plugin-gone.thumbnailer"
        stale.write_text(self.sync.MARKER + "[Thumbnailer Entry]\n")
        self.sync.update_thumbnailers("#3584e4")
        self.assertFalse(stale.exists())

    def test_remove_managed_keeps_user_files(self):
        self.user.mkdir(parents=True)
        (self.user / "f3d-plugin-native.thumbnailer").write_text(SYSTEM_NATIVE)
        self.sync.update_thumbnailers("#3584e4")
        self.sync.remove_managed()
        self.assertEqual([p.name for p in self.user.iterdir()], ["f3d-plugin-native.thumbnailer"])


class Thumbnails(SyncTestCase):
    def test_thumb_uri_chunk_kinds(self):
        for kind in (b"tEXt", b"zTXt", b"iTXt"):
            png = self.tmp / f"{kind.decode()}.png"
            png.write_bytes(png_with_text(b"Thumb::URI", b"file:///a/b%20c.stl", kind))
            self.assertEqual(self.sync.thumb_uri(png), "file:///a/b%20c.stl", kind)

    def test_purge_removes_only_model_thumbnails_and_pokes_files(self):
        model = self.tmp / "models/part one.STEP"
        model.parent.mkdir()
        model.write_text("x")
        os.utime(model, ns=(1_000_000_000_123, 2_000_000_000_456))
        cache = self.sync.THUMB_CACHE / "large"
        cache.mkdir(parents=True)
        (cache / "model.png").write_bytes(png_with_text(b"Thumb::URI", model.as_uri().encode()))
        (cache / "photo.png").write_bytes(png_with_text(b"Thumb::URI", b"file:///p/photo.jpg"))

        self.assertEqual(self.sync.purge_model_thumbnails(), 1)
        self.assertEqual([p.name for p in cache.iterdir()], ["photo.png"])
        self.assertEqual(os.stat(model).st_mtime_ns, 2_000_000_000_456)  # restored exactly


class Poke(SyncTestCase):
    def test_restores_mtime(self):
        f = self.tmp / "a.stl"
        f.write_text("x")
        os.utime(f, ns=(5, 7_000_000_000))
        self.sync.poke([str(f)], settle=0)
        self.assertEqual(os.stat(f).st_mtime_ns, 7_000_000_000)

    def test_does_not_clobber_a_concurrent_edit(self):
        f = self.tmp / "b.stl"
        f.write_text("x")
        os.utime(f, ns=(5, 7_000_000_000))
        real_sleep = self.sync.time.sleep

        def edit_meanwhile(_s):
            f.write_text("edited")  # new content and a fresh mtime
        self.sync.time.sleep = edit_meanwhile
        try:
            self.sync.poke([str(f)])
        finally:
            self.sync.time.sleep = real_sleep
        self.assertNotEqual(os.stat(f).st_mtime_ns, 7_000_000_000)
        self.assertEqual(f.read_text(), "edited")

    def test_missing_files_are_ignored(self):
        self.sync.poke([str(self.tmp / "nope.stl")], settle=0)


class Accent(SyncTestCase):
    def test_unknown_or_missing_accent_falls_back_to_blue(self):
        class Done:
            stdout = ""
        real = self.sync.subprocess.run
        self.sync.subprocess.run = lambda *a, **k: Done()
        try:
            self.assertEqual(self.sync.current_accent(), "#3584e4")
        finally:
            self.sync.subprocess.run = real


if __name__ == "__main__":
    unittest.main()
