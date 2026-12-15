# SPDX-License-Identifier: Apache-2.0
"""Synthetic scenery and optional local PC route checks."""
import os
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
import unittest

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import city


def stream(slot=0, last=3, count=6):
    """One two-triangle sign rotated 90 degrees and scaled to half its width."""
    raw = bytearray(8)

    def chunk(tag, data, alignment=1):
        pad = bytes(-(len(raw) + 8) % alignment)
        raw.extend(struct.pack("<II", tag, len(data) + len(pad)) + pad + data)

    chunk(0x134011, struct.pack("<16xI5xB122x", 10, 1) + b"TEST\0", 16)
    chunk(0x134012, struct.pack("<II", 40, 0))
    chunk(0x134900, struct.pack("<52xI8x", 4), 16)
    chunk(0x134b01, b"".join(struct.pack("<fffIff", x, 0, z, 0xffffffff, x / 8, 1 - z / 6)
                           for x, z in ((0, 0), (8, 0), (0, 6), (8, 6))), 128)
    chunk(0x134b02, struct.pack("<12xI44x", count), 16)
    chunk(0x134b03, struct.pack("<6H", 0, 1, 2, 2, 1, last), 16)
    struct.pack_into("<II", raw, 0, 0x80134010, len(raw) - 8)
    section = len(raw)
    raw.extend(bytes(8))
    chunk(0x34102, struct.pack("<I68x", 10))
    chunk(0x34103, struct.pack("<6hH2x3f9h2x", 12, 20, 0, 12, 24, 6, slot, 12, 20, 0,
                              0, 4096, 0, -8192, 0, 0, 0, 0, 8192), 16)
    struct.pack_into("<II", raw, section, 0x80034100, len(raw) - section - 8)
    return bytes(raw)


class CityTests(unittest.TestCase):
    def setUp(self):
        self.route = np.array([22j, 30j, 38j])
        self.textures = {40: SimpleNamespace(name="SGN_TEST")}

    def test_transformed_sign_maps_to_one_quad(self):
        faces, keys, building = city._world(stream(), self.route, self.textures)
        np.testing.assert_equal(faces[:, :, 0], 12)
        np.testing.assert_equal(faces[0, :, 1], [20, 24, 20])
        np.testing.assert_equal(keys, [40, 40])
        panels = city._panels(faces, keys, building)
        candidates = city._route_cards(self.route, [1j] * 3, [0] * 3, [650] * 3, panels, self.textures)
        sectors = city._select(candidates)
        self.assertEqual([len(s) for s in sectors], [1, 0, 0])
        blob = city._pack(sectors, {40: (2, 64, 128, 31)})
        self.assertEqual(len(blob), 3 * 580)
        self.assertEqual(struct.unpack_from("<II", blob), (1, 2))
        vertices = [struct.unpack_from("<hhhBB", blob, 8 + 8 * i) for i in range(4)]
        self.assertEqual(set(vertices), {(1200, h, z, u, v)
                         for h, v in ((0, 159), (600, 128))
                         for z, u in ((-200, 64), (200, 95))})
        self.assertEqual(blob[40:], bytes(len(blob) - 40))

    def test_reject_invalid_mesh_and_slot(self):
        for bad in (stream(slot=1), stream(last=4), stream(count=9), stream()[:-1]):
            with self.assertRaises(ValueError):
                city._world(bad, self.route, self.textures)
        with self.assertRaises(ValueError):
            city.bake(None, 9999)

    def test_wrap_and_mirror(self):
        self.assertEqual(list(city._spans(1, -1, 1)), [(0, .5, 1, 0), (.5, 1, 1, 0)])
        self.assertEqual(list(city._spans(-.75, -.25, 1)), [(0, 1, .25, .75)])

    def test_priority_keeps_both_sides(self):
        candidates = [(50 - i, False, i, [(-10, 0, i * 3, 0, 0)] * 4, "detail")
                      for i in range(30)]
        candidates.append((.01, True, 40, [(10, 0, 0, 0, 0)] * 4, "sign"))
        sector = city._select([candidates])[0]
        self.assertEqual(len(sector), 16)
        self.assertEqual([k for _, _, k, _ in sector[:2]], [0, 40])

    def test_palette_and_cutout(self):
        image = Image.new("RGBA", (64, 64), (255, 0, 0, 255))
        image.paste((0, 0, 0, 255), (0, 0, 16, 64))
        image.paste((0, 0, 0, 0), (48, 0, 64, 64))
        self.textures[40].image = lambda: image
        pages, cluts, locations = city._atlas([[(1, -1, 40, [])]], self.textures)
        self.assertEqual(locations[40], (0, 0, 0, 63))
        self.assertEqual([len(p) for p in pages], [65536] * 3)
        self.assertEqual([len(c) for c in cluts], [512] * 3)
        lut = struct.unpack("<256H", cluts[0])
        self.assertEqual([lut[pages[0][i]] for i in (5, 32, 55)], [0x8000, 31, 0])


@unittest.skipUnless(os.getenv("NSFU_TEST_DATA"), "private media is optional")
class PrivateCityTests(unittest.TestCase):
    def test_route_1001(self):
        pages, cluts, blob = city.bake(Path(os.environ["NSFU_TEST_DATA"]), 1001)
        self.assertEqual(len(blob), 551 * 580)
        self.assertEqual([len(p) for p in pages], [65536] * 3)
        self.assertEqual([len(c) for c in cluts], [512] * 3)
        used = set()
        empty = 0
        for offset in range(0, len(blob), 580):
            n, = struct.unpack_from("<I", blob, offset)
            self.assertLessEqual(n, 16)
            empty += n == 0
            for i in range(n):
                page, = struct.unpack_from("<I", blob, offset + 4 + 36 * i)
                used.add(page)
        self.assertLess(empty, 20)
        self.assertEqual(used, {0, 1, 2})


if __name__ == "__main__":
    unittest.main()
