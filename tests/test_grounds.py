# SPDX-License-Identifier: Apache-2.0
"""Look at the ground beside a made-up street."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest import mock

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"scripts"), str(ROOT/"tests")]
import city
import grounds
from test_city import stream

ROAD, LAWN, PAVING, ROOF = 1, 2, 3, 9
COLOURS = {ROAD: ("RDP_ROAD_T", (60, 60, 70)), LAWN: ("LAWN", (40, 90, 30)), PAVING: ("PAVING", (120, 120, 120)), ROOF: ("ROOF", (9, 9, 9))}


def piece(x0, x1, y0, y1, z, key, light=1.):
    """A level rectangle with its picture, as two triangles that turn opposite ways."""
    a, b, c, d = ([x, y, z, x/8, y/8, light, light, light] for y in (y0, y1) for x in (x0, x1))
    return [((a, b, c), key), ((b, c, d), key)]


def street(*pieces):
    """A street of 800 m to the east, 20 m wide, with what lies there."""
    triangles = [one for part in pieces for one in part]
    points = [complex(8*i) for i in range(100)]
    textures = {key: SimpleNamespace(name=name, width=64, height=64, sizes=(1,), image=lambda mip, colour=colour: Image.new("RGBA", (64, 64), colour))
                for key, (name, colour) in COLOURS.items()}
    return points, np.array([corners for corners, _ in triangles], float), np.array([key for _, key in triangles], np.uint32), textures


class Grounds(unittest.TestCase):
    def setUp(self):
        # Lawn on the left. On the right 15 m of pavement, a side street at 304 m, and nothing behind that.
        self.points, self.tris, self.keys, self.textures = street(
            piece(-50, 900, -10, 10, 0, ROAD), piece(-50, 900, 10, 60, -.1, LAWN, .5), piece(-50, 304, -25, -10, .15, PAVING),
            piece(304, 320, -60, -10, 0, ROAD), piece(0, 900, -60, 60, 7, ROOF), piece(0, 900, -60, 60, -9, ROOF))
        self.seen = grounds.look_down(self.points, [0.]*100, *grounds.floor(self.tris, self.keys), self.textures)

    def test_what_lies_there(self):
        what, colour, high = self.seen
        metre = lambda side: int(side+grounds.REACH)
        for sector, side, key, height in ((5, -30, LAWN, -.1), (5, 0, ROAD, 0), (5, 12, PAVING, .15), (5, 30, 0, None), (38, 12, ROAD, 0),
                                          (39, 30, ROAD, 0), (41, 12, 0, None)):
            self.assertTrue((what[sector, :, metre(side)] == key).all(), (sector, side))
            if key:
                self.assertTrue(np.allclose(high[sector, :, metre(side)], height, atol=1e-4))
                wanted = np.array(COLOURS[key][1])*(.5 if key == LAWN else 1)
                self.assertTrue(np.allclose(colour[sector, :, metre(side)], wanted, atol=1))

    def test_walls_end_it(self):
        start, end = np.array([100+12j, 200-15j, 300+9j, 400-30j]), np.array([130+12j, 240-25j, 290+20j, 400-10j])
        # The last of these is a kerb.
        found = grounds.walls(self.points, [0.]*100, [start, end, np.zeros(4), np.array([10., 10, 10, 1])])
        self.assertEqual({i: [round(float(x), 1) for x in row] for i, row in enumerate(found) if np.isfinite(row).any()},
                         {**{i: [12, np.inf] for i in range(12, 17)}, **{i: [np.inf, 15+2*(i-25)] for i in range(25, 30)},
                          36: [13.4, np.inf], 37: [9, np.inf]})

    def test_facts(self):
        wall = np.full((100, 2), [np.inf, 25.])
        ground = {(x, y): [(grounds.SURFACES.index(name) << 8, [-64-64j, 999-64j, 999+64j, -64+64j], [height]*4)
                           for name, height in (("grass", -8), ("road", .1))] for x in range(30) for y in (-1, 0)}
        scene = self.points, [0.]*100, np.full(100, 10.), wall, self.seen, self.textures, ground
        with mock.patch.object(grounds, "read", return_value=scene):
            found, tally = grounds.facts("", 1001)
        self.assertEqual(found["sectors"], 100)
        self.assertEqual(found["road"], {"RDP_ROAD_T": 100.})
        self.assertEqual(list(found["beside"]), ["LAWN", "PAVING", "RDP_ROAD_T"])
        self.assertEqual(found["beside"]["LAWN"][1:], [20, 45, 15, -.1])
        self.assertEqual(found["open_sides"], {"over 1 m": 100., "over 3 m": 100., "over 6 m": 100., "over 12 m": 100., "over 24 m": 50.})
        self.assertEqual(found["surfaces"], {"road": 100.})
        self.assertGreater(found["without_floor"], 10)
        self.assertEqual(found["half_widths"], [10.]*3)
        rows = grounds.across(tally)
        self.assertEqual((list(rows), rows["8 m"]), ([f"{at} m" for at in range(0, 24, 2)], {"RDP_ROAD_T": 100.}))
        # The pavement reaches 304 of 800 m, and the side street is 16 m wide.
        self.assertEqual(rows["12 m"], {"LAWN": 50., "no floor": 30., "PAVING": 19., "RDP_ROAD_T": 1.})

    def test_picture(self):
        what, colour, _ = self.seen
        page = np.asarray(grounds.picture(what, colour, np.full(100, 10.), np.full((100, 2), [np.inf, 25.]), rows=200))
        self.assertEqual(page.shape, (400, 2*190, 3))
        # The start is at the lower left, and what is on the right of the street is on the right.
        self.assertEqual(page[399, 30+2*10].tolist(), [40, 90, 30])
        self.assertEqual(page[399, 30+2*40].tolist(), [120, 120, 140])
        self.assertEqual(page[399, 30+2*55].tolist(), [240, 240, 240])
        self.assertEqual(page[399, 30+2*70].tolist(), [60, 0, 60])

    def test_light_of_the_corners(self):
        raw = stream()
        textures = {40: None}
        plain, lit = (city._mesh(raw, 8, len(raw), textures, lights) for lights in (False, True))
        self.assertEqual((plain[0].shape, lit[0].shape), ((4, 5), (4, 8)))
        self.assertTrue((lit[0][:, :5] == plain[0]).all())
        self.assertTrue(np.allclose(lit[0][:, 5:], 255/128))


if __name__ == "__main__":
    unittest.main()
