# SPDX-License-Identifier: Apache-2.0
"""Synthetic open path, timing gate and collision table tests."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import convert
try:
    import drag_course
except ModuleNotFoundError as exc:
    if exc.name not in ("PIL", "numpy"):
        raise
    drag_course = None


def chunk(tag, data):
    return struct.pack("<II", tag, len(data)) + data


def route(*, closed=False, finish=1609, duplicate=False, reverse=False):
    def marker(name, distance):
        return struct.pack("<8xI4xff24x", convert.solid_key(name), 5., distance)
    # The marker payload starts on a 16-byte boundary. Use a northbound
    # track with a staging area and runoff to exercise the local basis.
    start = marker(b"ForwardStartLine", 0)
    gates = start + marker(b"ForwardFinishLine", finish)
    rows = chunk(0x34146, bytes(8) + gates + (start if duplicate else b""))
    desc = struct.pack("<xBhh6xf24x", closed, 0, 3, 2100.)
    places = (-100., 600., 2000.)
    nodes = b"".join(struct.pack("<ff8xf", 5., p, p+100.) for p in
                     (places[::-1] if reverse else places))
    return rows + chunk(0x80034147, chunk(0x34148, desc) + chunk(0x34149, nodes))


def wall(start, end, lateral, flags=18):
    # Coordinates in eighths of metres with the route centred at x=5.
    x = round(8*(5+lateral))
    return struct.pack("<3xBh2x12h", flags, 0, x, x, x, x,
                       start*8, end*8, end*8, start*8, 0, 0, 256, 256)


class DragCourse(unittest.TestCase):
    def test_forward_gates_exclude_staging_and_runoff(self):
        meta = {}
        points = convert.drag_centreline(route(), meta)
        self.assertEqual(len(points), 201)
        self.assertEqual(meta["source_length_m"], 1609)
        self.assertEqual(points[0], 5+0j)
        self.assertAlmostEqual(points[-1].imag, 1609*200/201)
        self.assertTrue(all(a.imag < b.imag for a,b in zip(points,points[1:])))
        with self.assertRaises(ValueError):
            convert.centreline(route(), {})

    def test_invalid_routes(self):
        for raw in [route(closed=True), route(finish=1200), route(finish=float("nan")),
                    route(duplicate=True), route(reverse=True), route()[:-1]]:
            with self.assertRaises(ValueError):
                convert.drag_centreline(raw, {})

    @unittest.skipIf(drag_course is None, "requires the art converter dependencies")
    def test_closure_order_and_direction(self):
        points = convert.drag_centreline(route(), {})
        left, right = wall(901,947,-3.5), wall(201,241,3.5)
        noise = wall(12,56,7) + wall(50,120,-3,flags=26) + wall(300,360,3,flags=16)
        raw = chunk(0x34132, left+noise+right+right)
        self.assertEqual(drag_course.closures(raw, points), [(201,241,8), (901,947,1)])
        for invalid in [left, left+wall(927,964,3.5), right+wall(701,750,3.5), noise]:
            with self.assertRaises(ValueError):
                drag_course.closures(chunk(0x34132, invalid), points)
