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
        # The far edge is to the left on the screen, where its letters begin.
        self.assertEqual(set(vertices), {(1200, h, z, u, v)
                         for h, v in ((0, 159), (600, 128))
                         for z, u in ((-200, 95), (200, 64))})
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

    def test_ta_culling_and_draw_order(self):
        def card(x, top, key, kind="detail", base=0):
            coords = [(x, h, z, 0, 0) for h in (top, base) for z in (-4, 4)]
            return (10 - key, x > 0, key, coords, kind)

        items = [card(-30, 15, 1, "facade", -1), card(-40, 10, 2),
                 card(-39, 23, 3, "sign", 19), card(10, 2, 4),
                 card(30, .9, 5), card(15, 5, 6, "detail", 4)]
        kept = city._layered([items])[0]
        # An opaque building hides the short wall but leaves a sign above
        # the roof visible. The guest traverses this list in reverse.
        self.assertEqual([k for _, _, k, _ in kept], [4, 1, 3])
        dense = [card(5 + i, 4, i) for i in range(36)]
        self.assertEqual(len(city._layered([dense])[0]), 10)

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

    def test_billboard_rows_keep_their_source_mapping(self):
        def section(start, end):
            points = [(10 + 6 * u, 16 - 12 * v, 0, u, v)
                      for v in (start, end) for u in (0, 1)]
            return (end - start, True, 40, points, "sign")
        merged = city._merge_billboards([section(.5, 1), section(0, .5)])
        self.assertEqual(merged, [section(0, 1)])
        self.assertEqual(len(city._merge_billboards([section(0, .4), section(.5, 1)])), 2)

    def test_ta_extra_billboard_row_has_no_atlas_overlap(self):
        image = Image.new("RGBA", (8, 8), (40, 130, 160, 255))
        tex = {k: SimpleNamespace(name="TEST", image=lambda: image) for k in range(312)}
        tex[311].name = "SGN_ADV_EXAMPLE"
        _, _, loc = city._atlas([[(1, -1, k, []) for k in tex]], tex, ta=True)
        self.assertEqual(len(loc), len(tex))
        self.assertEqual(loc[311][-1], 63)
        occupancy = np.zeros((3, 256, 256), dtype="u1")
        for page, x, y, edge in loc.values():
            occupancy[page, y:y + edge + 1, x:x + edge + 1] += 1
        self.assertTrue(np.all(occupancy == 1))


class SignTests(unittest.TestCase):
    """A straight street along x, 16 m wide. Left is positive y."""
    ROUTE = np.arange(0, 160, 8)+0j

    def cards(self, *boards, names, backwards=False):
        """Boards are (from, to, bottom, top, key, u at from, u at to), with the letters' top at the top."""
        route = self.ROUTE[::-1] if backwards else self.ROUTE
        forward = np.full(len(route), -1+0j if backwards else 1+0j)
        columns = list(zip(*boards, strict=True))
        a, b, low, high = (np.array(column) for column in columns[:4])
        uv0 = np.array([(u, 1.) for u in columns[5]])
        uv1 = np.array([(u, 0.) for u in columns[6]])
        rows = len(boards)
        panels = [a.astype(complex), b.astype(complex), low.astype(float), high.astype(float), uv0, uv1,
                  np.zeros(rows, dtype=bool), np.array(columns[4]), np.zeros(rows, dtype=bool)]
        textures = {key: SimpleNamespace(name=name) for key, name in names.items()}
        found = city._route_cards(route, forward, [0]*len(route), [800]*len(route), panels, textures)
        return [(key, points, kind) for sector in found for _, _, key, points, kind in sector]

    @staticmethod
    def reading(cards, ahead=24):
        """The picture's left and right edges as a driver sees them that far ahead, from left to right."""
        ends = []
        for _, points, _ in cards:
            ends.append(sorted((x/(z+ahead), u) for x, _, z, u, _ in points[:2]))
        return [(round(a[1], 3), round(b[1], 3)) for a, b in sorted(ends)]

    def test_letters_read_the_same_from_behind(self):
        # Facing the traffic of the forward course: its left end is at positive y.
        board = [(80+8j, 80+0j, 6, 9, 7, 0., .5), (80+0j, 80-8j, 6, 9, 7, .5, 1.)]
        for backwards in (False, True):
            cards = self.cards(*board, names={7: "SGN_ARENA"}, backwards=backwards)
            self.assertEqual(self.reading(cards), [(0, .5), (.5, 1)], backwards)

    def test_plate_hides_the_letters_from_behind(self):
        board = [(80+8j, 80+0j, 6, 9, 7, 0., .5), (80+0j, 80-8j, 6, 9, 7, .5, 1.),
                 (80.2-8.5j, 80.2+8.5j, 5.5, 9.5, 8, 0., 1.), (40-9j, 40-15j, 2, 5, 8, 0., 1.)]
        names = {7: "SGN_ARENA", 8: "SGN_ARENA_B"}
        self.assertEqual({key for key, _, _ in self.cards(*board, names=names)}, {7})
        self.assertEqual({key for key, _, _ in self.cards(*board, names=names, backwards=True)}, {8})

    def test_arrow_goes_on_pointing_the_same_way(self):
        board = [(80+14j, 80+10j, 1, 3, 7, 0., 1.)]
        for name in ("SGN_ARROW", "SGN_CHEVRONRED", "SGN_NOLTURN"):
            self.assertEqual(self.reading(self.cards(*board, names={7: name})), [(0, 1)])
            self.assertEqual(self.reading(self.cards(*board, names={7: name}, backwards=True)), [(1, 0)])

    def test_writing_on_walls_is_turned_and_plain_walls_are_not(self):
        wall = [(80+14j, 80+10j, 0, 5, 7, 0., 1.)]
        for name, seen in (("ARC_STOREFRONT", (0, 1)), ("OBJ_BOXCAR_END", (0, 1)), ("ARC_BRICK", (1, 0))):
            self.assertEqual(self.reading(self.cards(*wall, names={7: name}, backwards=True)), [seen], name)

    def test_sign_far_from_the_street_is_judged_from_farther_away(self):
        # The driver crosses the plane of this sign 40 m before it. By then it has left the picture.
        middle, along = 80+36j, (40+36j)/abs(40+36j)
        board = [(middle-3*along, middle+3*along, 6, 9, 7, 0., 1.)]
        for u in (0., 1.):
            sign = [(*board[0][:5], u, 1-u)]
            self.assertEqual(self.reading(self.cards(*sign, names={7: "SGN_ARENA"}), 72), [(0, 1)])

    def test_shop_fronts_read_from_left_to_right(self):
        for side in (False, True):
            x = 12 if side else -12
            wall = [(x, h, z, 0, 0) for h in (9, 0) for z in (-4, 4)]
            sectors = [[(1., side, 7, wall, "building")] for _ in range(8)]
            city._frontage(sectors, [800]*8, False)
            fronts = [(key, points, kind) for cards in sectors for _, _, key, points, kind in cards if kind == "facade"]
            self.assertEqual(len(fronts), 8)
            self.assertEqual(set(self.reading(fronts)), {(0, 1)})

    def test_loose_slab_over_the_street_goes_and_a_bridge_stays(self):
        slab = (81+3j, 95+2j, 6, 8, 7, 0., 1.)
        bridge = [(120+14j, 121+5j, 6, 8, 7, 0., 1.), (121+5j, 122-4j, 6, 8, 7, 0., 1.), (122-4j, 123-13j, 6, 8, 7, 0., 1.)]
        self.assertEqual(self.cards(slab, names={7: "CONCRETE"}), [])
        cards = self.cards(slab, *bridge, names={7: "CONCRETE"})
        self.assertEqual([kind for _, _, kind in cards], ["beam"]*2+["post"]*2)
        for _, points, kind in cards[2:]:
            self.assertGreater(min(abs(x) for x, *_ in points), 8)  # Beside the street.
            self.assertLess(points[-1][1], 0)
            self.assertGreaterEqual(points[0][1], 6)
        ends = sorted(x for _, points, _ in cards[:2] for x, *_ in points[:2])
        self.assertLess(ends[0], -8)
        self.assertEqual(ends[1:3], [0, 0])
        self.assertGreater(ends[3], 8)


@unittest.skipUnless(os.getenv("NSFU_TEST_DATA"), "private media is optional")
class PrivateCityTests(unittest.TestCase):
    def test_v16_layout(self):
        pages, cluts, blob = city.bake(Path(os.environ["NSFU_TEST_DATA"]), 1001, ta=True)
        self.assertEqual(len(blob), 551 * 580)
        self.assertEqual([len(page) for page in pages], [65536] * 3)
        self.assertEqual([len(clut) for clut in cluts], [512] * 3)
        counts = [row[0] for row in struct.iter_unpack("<I576x", blob)]
        self.assertLessEqual(max(counts), 10)
        self.assertGreater(sum(bool(n) for n in counts), 530)
        for i, n in enumerate(counts):
            self.assertEqual(blob[i * 580 + 4 + n * 36:(i + 1) * 580], bytes((16 - n) * 36))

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
