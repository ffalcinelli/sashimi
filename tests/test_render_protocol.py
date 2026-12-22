# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Fabio Falcinelli
"""End-to-end test of the render.py pipe protocol. Needs the f3d bindings
and an OpenGL context (EGL, or GLX under Xvfb); skipped otherwise."""

import json
import subprocess
import sys
import unittest

from _util import RENDER_PY, SAMPLES, f3d_available

HAVE_F3D = f3d_available()


@unittest.skipUnless(HAVE_F3D, "f3d Python bindings not available")
class Protocol(unittest.TestCase):
    def setUp(self):
        self.proc = subprocess.Popen([sys.executable, "-I", str(RENDER_PY)],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL)
        self.addCleanup(self._close)

    def _close(self):
        if self.proc.poll() is None:
            self.proc.stdin.close()
            try:
                self.proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc.stdout.close()

    def send(self, **cmd):
        self.proc.stdin.write(json.dumps(cmd).encode() + b"\n")
        self.proc.stdin.flush()

    def reply(self):
        line = self.proc.stdout.readline()
        self.assertTrue(line, "helper closed its stdout")
        msg = json.loads(line)
        if msg.get("type") == "frame":
            msg["data"] = self.proc.stdout.read(msg["height"] * msg["stride"])
        return msg

    def open(self, name, w=320, h=240, color="#3584e4"):
        self.send(cmd="open", path=str(SAMPLES / name), color=color, width=w, height=h)
        info = self.reply()
        self.assertEqual(info.get("type"), "info", info)
        return info

    def frame(self, quality="fast", **extra):
        self.send(cmd="render", quality=quality, **extra)
        f = self.reply()
        self.assertEqual(f.get("type"), "frame", f)
        return f

    @staticmethod
    def mean_rgb(f):
        d = f["data"]
        px = [(d[i], d[i + 1], d[i + 2]) for i in range(0, len(d), 4 * 5) if d[i + 3] > 200]
        assert px, "frame is fully transparent"
        return [sum(p[k] for p in px) / len(px) for k in range(3)]

    def test_stl_info_and_frames(self):
        info = self.open("sample-vase.stl")
        dims = info["dimensions"]
        self.assertAlmostEqual(dims[0], 89.3, delta=0.2)
        self.assertAlmostEqual(dims[1], 93.9, delta=0.2)
        self.assertAlmostEqual(dims[2], 120.0, delta=0.1)
        model = dict(info["sections"][0]["rows"])
        self.assertEqual(model["Units"], "mm (assumed)")

        for quality in ("fast", "full"):
            f = self.frame(quality)
            self.assertEqual((f["width"], f["height"]), (320, 240))
            self.assertEqual(len(f["data"]), 320 * 240 * 4)
            r, g, b = self.mean_rgb(f)
            self.assertGreater(b, r)  # blue accent

    def test_color_resize_and_camera_commands(self):
        self.open("sample-vase.3mf")
        self.send(cmd="color", color="#e62d42")
        r, g, b = self.mean_rgb(self.frame())
        self.assertGreater(r, b)  # now red
        self.send(cmd="resize", width=200, height=100)
        self.send(cmd="orbit", azimuth=30, elevation=10)
        self.send(cmd="pan", fx=0.1, fy=0)
        self.send(cmd="zoom", factor=0.8)
        self.send(cmd="reset")
        f = self.frame("full")
        self.assertEqual((f["width"], f["height"]), (200, 100))

    def test_scale_applies_to_one_frame(self):
        self.open("sample-vase.stl")
        f = self.frame(scale=0.5)
        self.assertEqual((f["width"], f["height"]), (160, 120))
        self.mean_rgb(f)
        f = self.frame("full")
        self.assertEqual((f["width"], f["height"]), (320, 240))

    def test_step_sample(self):
        info = self.open("sample-bracket.step")
        self.assertEqual([s["title"] for s in info["sections"]], ["Model", "File", "CAD"])
        dims = info["dimensions"]
        self.assertAlmostEqual(dims[0], 60.0, delta=0.5)
        self.assertAlmostEqual(dims[2], 45.0, delta=0.5)
        self.mean_rgb(self.frame())

    def test_errors_and_eof(self):
        self.send(cmd="bogus")
        err = self.reply()
        self.assertEqual(err["type"], "error")
        self.assertEqual(err["cmd"], "bogus")
        self.proc.stdin.close()
        self.assertEqual(self.proc.wait(timeout=20), 0)


if __name__ == "__main__":
    unittest.main()
