# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Fabio Falcinelli
"""Turntable camera math in render.py, with a fake f3d camera."""

import math
import unittest

from _util import RENDER_PY, load

render = load("render", RENDER_PY)


class FakeCamera:
    def __init__(self):
        self.focal_point = (0.0, 0.0, 0.0)
        self.position = (10.0, 0.0, 0.0)
        self.view_up = (0.0, 0.0, 1.0)
        self.view_angle = 30.0


class FakeWindow:
    width, height = 800, 600

    def __init__(self):
        self.camera = FakeCamera()


class FakeEngine:
    def __init__(self):
        self.window = FakeWindow()


def make_renderer():
    r = render.Renderer.__new__(render.Renderer)  # skip f3d setup
    r.engine = FakeEngine()
    r.up = [0.0, 0.0, 1.0]
    r.home = ((10.0, 0.0, 0.0), (0.0, 0.0, 0.0))
    return r


def polar(cam):
    """Angle between the camera offset and the up axis, in degrees."""
    off = render.v_sub(cam.position, cam.focal_point)
    return math.degrees(math.acos(off[2] / render.v_len(off)))


class Orbit(unittest.TestCase):
    def setUp(self):
        self.r = make_renderer()
        self.cam = self.r.engine.window.camera

    def test_positive_elevation_moves_camera_up(self):
        self.r.orbit(0, 30)
        self.assertAlmostEqual(polar(self.cam), 60.0, places=6)
        self.assertGreater(self.cam.position[2], 0)

    def test_elevation_is_clamped(self):
        self.r.orbit(0, 500)
        self.assertAlmostEqual(polar(self.cam), 1.0, places=6)
        self.r.orbit(0, -900)
        self.assertAlmostEqual(polar(self.cam), 179.0, places=6)

    def test_azimuth_turns_around_up_axis_and_keeps_distance(self):
        self.r.orbit(90, 0)
        x, y, z = self.cam.position
        self.assertAlmostEqual(x, 0.0, places=6)
        self.assertAlmostEqual(abs(y), 10.0, places=6)
        self.assertAlmostEqual(z, 0.0, places=6)
        self.assertEqual(list(self.cam.view_up), [0.0, 0.0, 1.0])

    def test_zoom_scales_distance(self):
        self.r.zoom(0.5)
        self.assertAlmostEqual(render.v_len(self.cam.position), 5.0)
        self.r.zoom(1000)  # clamped to 20×
        self.assertAlmostEqual(render.v_len(self.cam.position), 100.0)

    def test_pan_moves_focal_point_and_position_together(self):
        before = render.v_sub(self.cam.position, self.cam.focal_point)
        self.r.pan(0.25, 0.0)
        after = render.v_sub(self.cam.position, self.cam.focal_point)
        for a, b in zip(before, after, strict=True):
            self.assertAlmostEqual(a, b, places=9)
        self.assertNotEqual(tuple(self.cam.focal_point), (0.0, 0.0, 0.0))
        self.assertAlmostEqual(self.cam.focal_point[2], 0.0, places=9)  # horizontal pan

    def test_reset_restores_home(self):
        self.r.orbit(45, 20)
        self.r.zoom(2)
        self.r.reset()
        self.assertEqual(tuple(self.cam.position), (10.0, 0.0, 0.0))
        self.assertEqual(tuple(self.cam.focal_point), (0.0, 0.0, 0.0))


class Rotate(unittest.TestCase):
    def test_rodrigues_quarter_turn(self):
        v = render.rotate([1.0, 0.0, 0.0], [0.0, 0.0, 1.0], 90)
        self.assertAlmostEqual(v[0], 0.0)
        self.assertAlmostEqual(v[1], 1.0)

    def test_hex_rgb(self):
        self.assertEqual(render.hex_rgb("#ff0080"), [1.0, 0.0, 128 / 255])


if __name__ == "__main__":
    unittest.main()
