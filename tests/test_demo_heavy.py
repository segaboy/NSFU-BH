# SPDX-License-Identifier: Apache-2.0
"""The made-up garage that is as heavy as a real one."""
from collections import Counter
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import car_art as art
import demo
import demo_car
import demo_heavy
import looks
import shapes


def area(surface, keep=slice(None)):
    a, b, c = np.moveaxis(surface.xyz[surface.faces[keep]], 1, 0)
    return np.linalg.norm(np.cross(b-a, c-a), axis=1).sum()/2


def borders(surface):
    """The length of all edges that belong to one face only. A crack would make it longer."""
    count = Counter(tuple(sorted(side)) for a, b, c in surface.faces.tolist() for side in ((a, b), (b, c), (c, a)))
    return sum(np.linalg.norm(surface.xyz[a]-surface.xyz[b]) for (a, b), faces in count.items() if faces == 1)


class Heavy(unittest.TestCase):
    def test_a_finer_surface_is_the_same_one(self):
        body = demo_car.Car("COUPE").body()
        fine, of = demo_heavy.finer(body, len(body.xyz)+300)
        self.assertEqual(len(fine.xyz), len(body.xyz)+300)
        self.assertGreater(len(fine.faces), len(body.faces)+450)
        self.assertEqual((len(of), len(fine.uv), len(fine.normals)), (len(fine.faces),)*3)
        self.assertAlmostEqual(area(fine), area(body), 6)
        self.assertAlmostEqual(borders(fine), borders(body), 6)
        self.assertTrue((fine.mat == body.mat[of]).all())
        for face in range(0, len(body.faces), 37):  # Each part of a face looks the way that the face did.
            self.assertAlmostEqual(area(fine, of == face), area(body, [face]), 9)
        np.testing.assert_allclose(np.linalg.norm(fine.normals, axis=2), 1, atol=1e-6)
        # Stickers lie on the panes, so these keep their corners.
        glass = body.mat == art.GLASS
        self.assertTrue(glass.any())
        self.assertEqual(fine.xyz[fine.faces[fine.mat == art.GLASS]].tolist(), body.xyz[body.faces[glass]].tolist())

    def test_the_parts_of_a_car(self):
        """They still fit their places, and have as many points as the converter allows. Its budget is about 1,400 for a car in the showroom."""
        points = {}
        for kind, raws in demo_car.blocks("HATCH", demo_heavy.large).items():
            facts = [shapes.about(raw) for raw in raws if raw]
            self.assertLessEqual(max(map(len, filter(None, raws))), shapes.ROOM[kind], kind)
            points[kind] = max(row["points"]*row["copies"] for row in facts[:1 if kind == "body" else None])
            self.assertGreaterEqual(points[kind], .8*demo_heavy.POINTS[kind], kind)
        self.assertGreater(sum(points.values()), 1400)

    def test_full_tables(self):
        plain, table = demo.looks(), demo_heavy.full(demo.looks())
        self.assertEqual({kind: len(table[kind+"s"]) for kind in looks.MOST}, looks.MOST)
        self.assertEqual(len(looks.pack(table)), looks.BYTES)
        for kind, rows in plain.items():
            self.assertTrue(all(row in rows for row in table[kind]), kind)
        self.assertEqual([row["finish"] for row in table["paints"]], sorted(row["finish"] for row in table["paints"]))


if __name__ == "__main__":
    unittest.main()
