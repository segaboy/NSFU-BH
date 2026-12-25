# SPDX-License-Identifier: Apache-2.0
"""Synthetic scenery and optional local PC route checks."""
import math
import os
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
import unittest

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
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


def picture(name, colour=(90, 90, 90, 255), light=False, key=0):
    return SimpleNamespace(name=name, key=key, adds_light=light, image=lambda: Image.new("RGBA", (16, 16), colour))


def noise(seed):
    """A picture that loses something at every step down in size."""
    values = np.random.default_rng(seed).integers(0, 256, (128, 128, 4), dtype=np.uint8)
    values[:, :, 3] = 255
    return Image.fromarray(values)


class WindowTests(unittest.TestCase):
    """Pictures that repeat along a wall, in the texture window of the PS1 GPU."""

    @staticmethod
    def card(across, up, start=0., x=10., key=40, height=8., base=0.):
        return 1, -1, key, [(x, h, z, u, v) for h, v in ((height, start), (base, start + up))
                            for z, u in ((-4, 0.), (4, across))]

    def test_first_word_is_the_window_command(self):
        cards = [self.card(1, 1), self.card(3, 1), self.card(1, 2.5, .25), self.card(4, 8)]
        blob = city._pack([cards], {40: (0x7e01001c, 64, 160, 63, 31)})
        found = [city.QUAD.unpack_from(blob, 4 + 36 * i) for i in range(4)]
        # Behind the ten panels that the street program draws at most, it finds where the picture is. A second time,
        # because it changes the first of these words while a picture is not in the memory.
        self.assertEqual(struct.unpack_from("<21I", blob, 4 + 360), ((*[0x7e01001c] * 4, *[0] * 6) * 2 + (0,)))
        with self.assertRaises(ValueError):
            city._pack([cards * 3], {40: (0x7e01001c, 64, 160, 63, 31)})
        once = 0xe2000000
        across, up = 24 | 8 << 10, 28 << 5 | 20 << 15
        self.assertEqual([row[0] for row in found], [once, once | across, once | up, once | across | up])
        for (_, _, _, points), (word, *corners) in zip(cards, found):
            for k, start, side, shift in ((0, 64, 64, 0), (1, 160, 32, 5)):
                mask, offset = (word >> shift & 31) * 8, (word >> 10 + shift & 31) * 8
                ends = [corners[5 * j + 3 + k] for j in range(4)]
                wanted = [point[3 + k] for point in points]
                for at in range(min(ends), max(ends) + 1):
                    texel = at & ~mask | offset & mask
                    self.assertTrue(start <= texel < start + side, (texel, start, side))
                    self.assertEqual(texel, start + at % side)
                for a, b in zip(ends, wanted):
                    self.assertLessEqual(abs((a - (0 if mask else start)) - b * side), 1)

    def test_old_boards_take_only_the_page(self):
        blob = city._pack([[self.card(1, 1)]], {40: (2, 64, 128, 31)})
        self.assertEqual(struct.unpack_from("<II", blob), (1, 2))
        self.assertEqual(blob[4 + 36:], bytes(15 * 36))

    def test_a_whole_panel_keeps_its_repetitions(self):
        self.assertEqual(list(city._spans(.25, 3.25, 2, True)), [(0, .5, .25, 1.75), (.5, 1, .75, 2.25)])
        self.assertEqual(list(city._spans(2, -1, 1, True)), [(0, 1, 3, 0)])
        # A pattern of a few centimetres becomes larger.
        for _, _, u, v in city._spans(0, 90, 2, True):
            self.assertEqual((u, v), (0, city.REPEATS))

    def test_fronts_show_their_picture_at_its_own_size(self):
        names = {1: picture("ARC_BLOCKS"), 2: picture("ARC_STORE")}

        def fronts(*runs, floor=0.):
            return city._fronts([run and (run[0], 10., (*run[1:], 0.)) for run in runs], [floor] * len(runs), names)
        # Four metres of picture on three sectors of eight.
        self.assertEqual(fronts(None, (1, 4., 5.), (1, 4., 5.), (1, 4., 5.)), [None, (0, 2, 5), (2, 4, 5), (4, 6, 5)])
        # The front begins before the start line.
        self.assertEqual(fronts((1, 4., 5.), None, None, (1, 4., 5.)), [(2, 4, 5), None, None, (0, 2, 5)])
        # The same wall all around, and one sector on its own.
        self.assertEqual(fronts(*[(1, 8., 5.)] * 4), [(i, i + 1, 5) for i in range(4)])
        self.assertEqual(fronts((1, 7., 5.), None), [(0, 1, 5), None])
        # A wide picture is cut in halves or quarters. Writing is not.
        self.assertEqual(fronts((1, 16., 5.), None), [(0, .5, 5), None])
        self.assertEqual(fronts((2, 16., 5.), None), [(0, 1, 5), None])
        # At most eight repetitions on a panel. The pattern keeps its proportions.
        (a, b, up), _ = fronts((1, .5, .5), None)
        self.assertEqual((b - a, 10 / up), (6, 8))

    def test_facades_repeat_as_in_the_source(self):
        for side in (False, True):
            x = 12 if side else -12
            wall = [(x, h, z, u, v) for h, v in ((9, 0.), (0, 3.)) for z, u in ((-4, 0.), (4, 2.))]
            sectors = [[(1., side, 7, wall, "building")] for _ in range(8)]
            city._frontage(sectors, [800] * 8, False, {7: picture("ARC_BRICK")})
            fronts = [points for cards in sectors for _, _, _, points, kind in cards if kind == "facade"]
            self.assertEqual(len(fronts), 8)
            for points in fronts:
                self.assertEqual({point[3] for point in points}, {0, 2})
                # The source shows three metres of wall for each repetition. The facade ends lower.
                self.assertAlmostEqual(points[2][4] - points[0][4], 9.8 / 3)
                left, right = sorted(points[:2], key=lambda point: point[0] / (point[2] + 24))
                self.assertLess(left[3], right[3])

    def test_lights_belong_to_the_wall(self):
        wall = picture("ARC_TOWER", (10, 20, 250, 200), key=1)
        textures = {1: wall, 2: picture("ARC_TOWER_LIT", (5, 0, 90, 255), light=True), 3: picture("SFX_GLOW", light=True),
                    4: picture("ARC_SIDEWALK2"), 5: picture("SGN_BAR_NEON", light=True)}
        found = city._materials(textures)
        self.assertEqual(set(found), {key | turn << 32 for key in (1, 2, 5) for turn in range(3)})
        self.assertIs(found[2].wall, wall)
        self.assertEqual(found[2].image().getpixel((3, 3)), (15, 20, 255, 200))

    def test_pictures_that_lie_on_their_side_are_turned(self):
        marked = Image.new("RGBA", (4, 2))
        marked.putpixel((0, 0), (255, 0, 0, 255))
        textures = {1: SimpleNamespace(name="ARC_X", adds_light=False, image=lambda: marked)}
        found = city._materials(textures)
        for turn, corner in ((1, (1, 0)), (2, (0, 3))):
            image = found[1 | turn << 32].image()
            self.assertEqual((image.size, image.getpixel(corner)[0]), ((2, 4), 255))

    def test_a_tile_that_repeats_has_no_seam(self):
        # A single wave from edge to edge.
        wave = np.uint8(127 + 100 * np.sin((np.arange(64) + 16) / 64 * 2 * np.pi))
        image = Image.fromarray(np.dstack([np.tile(wave, (64, 1))] * 3 + [np.full((64, 64), 255, dtype=np.uint8)]))
        texture = SimpleNamespace(name="SGN_WAVE", image=lambda: image)
        plain = city._curves((1, 1, 1))
        seam = [np.abs(np.diff(np.asarray(city._tile(texture, {}, (32, 32), plain, False, (wrap, wrap)))[8, :, 0]
                               .astype(int)[[0, -1]])).item() for wrap in (True, False)]
        self.assertLess(seam[0], 16)
        self.assertLessEqual(seam[0], seam[1])

    def test_memory_goes_where_it_is_seen(self):
        pictures = {key: noise(key) for key in range(60)}
        names = {key: SimpleNamespace(name="ARC_WALL") for key in pictures}
        # Picture 0 stands everywhere, 1 repeats six times, 2 is far from the street.
        sectors = [[self.card(1, 1, key=0), self.card(6, 1, key=1, x=-10.), self.card(1, 1, key=2, x=60., height=2.),
                    self.card(1, 1, key=3 + i % 57, x=14.)] for i in range(114)]
        losses, stays = city._losses(sectors, names, pictures.get), city._stays(sectors)
        for room, store in ((192, 900), (60, 900), (192, 100)):
            shapes = city._shapes(losses, stays, room, store)
            self.assertEqual(set(shapes), set(pictures))
            self.assertEqual(shapes[0][2:4], (128, 128))
            # Six repetitions of more than 32 texels do not fit on a panel.
            self.assertEqual(shapes[1].width, 32)
            self.assertLess(shapes[2].width * shapes[2].height, 128 * 128)
            self.assertLessEqual(sum(shape.w * shape.h for shape in shapes.values()), store)
            load = sum(stays[key] * shape.w * shape.h for key, shape in shapes.items())
            self.assertLessEqual(load.max(), room)
        # Noise has more than 16 colours. With all the room of the world there still are only so many large palettes.
        shapes = city._shapes(losses, stays, 9999, 9999)
        self.assertEqual(sum(shape.colours == 256 for shape in shapes.values()), 2 * city.ROWS)
        self.assertEqual(len(city._palettes(shapes)), 60)
        # One place can have less room than the others.
        room = np.full(114, 192)
        room[40] = 20
        load = sum(stays[key] * shape.w * shape.h for key, shape in city._shapes(losses, stays, room, 900).items())
        self.assertLessEqual(load[40], 20)
        self.assertGreater(load.max(), 60)
        with self.assertRaises(ValueError):
            city._shapes(losses, stays, 192, 59)
        with self.assertRaises(ValueError):
            city._shapes(losses, stays, 15, 900)

    def test_a_picture_with_few_colours_takes_the_small_palette(self):
        plain = Image.fromarray(np.uint8(np.dstack([np.kron(np.arange(16).reshape(4, 4), np.ones((32, 32)))*16]*3+[np.full((128, 128), 255)])))
        pictures = {1: plain, 2: noise(2)}
        names = {key: SimpleNamespace(name="ARC_WALL") for key in pictures}
        sectors = [[self.card(1, 1, key=1), self.card(1, 1, key=2, x=-10.)] for _ in range(40)]
        shapes = city._shapes(city._losses(sectors, names, pictures.get), city._stays(sectors), 192, 900)
        # Large squares need no large tile either.
        self.assertEqual((shapes[1], shapes[2].colours), (city.SHAPES[0], 256))
        numbers, palette = city._own(plain, 16)
        shown = np.dstack([palette[numbers] >> shift & 31 for shift in (0, 5, 10)])
        self.assertEqual((shown == np.asarray(plain)[:, :, :3] >> 3).all(), True)

    def test_clear_texels_and_black(self):
        tile = Image.new("RGBA", (64, 32), (0, 0, 0, 255))
        numbers, palette = city._own(tile, 16)
        # Black is solid, and an even picture needs a single colour.
        self.assertEqual({int(palette[number]) for number in numbers.ravel()}, {0x8000})
        tile.paste((250, 120, 40, 0), (0, 0, 20, 32))
        for colours in (16, 256):
            numbers, palette = city._own(tile, colours)
            self.assertFalse(numbers[:, :20].any() or palette[0])
            self.assertEqual({int(palette[number]) for number in numbers[:, 20:].ravel()}, {0x8000})
        self.assertFalse(np.any(city._own(Image.new("RGBA", (64, 32)), 16)[0]))

    def test_palettes_lie_apart(self):
        large, small = city.SHAPES[-1], city.SHAPES[0]
        for wide, narrow in ((40, 140), (0, 780), (3, 200), (1, 0)):
            shapes = {key: large if key % 7 == 0 and key < 7 * wide else small for key in range(7 * wide)}
            shapes = dict(list({key: shape for key, shape in shapes.items() if shape is large}.items())
                          + [(1000 + key, small) for key in range(narrow)])
            places = city._palettes(shapes)
            self.assertEqual(set(places), set(shapes))
            used = np.zeros((512, 1024), int)
            for key, place in places.items():
                self.assertLess(place % 64 * 16 + shapes[key].colours, 641)
                used[place // 64, place % 64 * 16:place % 64 * 16 + shapes[key].colours] += 1
            self.assertEqual(used.max(), 1)
            # Below the picture, but not on the mask of the spray or on the other palettes.
            self.assertFalse(used[:480].any() or used[500:].any() or used[:, 512:528].any())
        with self.assertRaises(ValueError):
            city._palettes({key: small for key in range(781)})
        with self.assertRaises(ValueError):
            city._palettes({key: large for key in range(41)})

    def test_when_a_picture_has_to_be_there(self):
        # The street program draws ten panels of a sector near the car, six from 48 m on and three from 80 m.
        row = [self.card(1, 1, key=key) for key in range(12)]
        stays = city._stays([[]] * 30 + [row] + [[]] * 9)
        self.assertEqual(set(stays), set(range(10)))
        for keys, ahead in ((range(3), 15), (range(3, 6), 9), (range(6, 10), 5)):
            for key in keys:
                self.assertEqual(np.flatnonzero(stays[key]).tolist(), list(range(30 - ahead - 2, 32)))
        # A lap goes on over the line, also on a very short road.
        self.assertEqual(np.flatnonzero(city._stays([row] + [[]] * 39)[0]).tolist(), [0, 1, *range(23, 40)])
        self.assertTrue(city._stays([row] + [[]] * 5)[0].all())

    def test_places_never_overlap(self):
        random = np.random.default_rng(5)
        for closed in (False, True):
            shapes, stays = {}, {}
            for key in range(120):
                shapes[key] = city.Shape(*map(int, random.choice([1, 1, 2, 4], 2)), 0, 0, 0)
                stays[key] = np.zeros(200, bool)
                for start in random.integers(0, 200, 1 + key % 3):
                    stays[key][(start + np.arange(random.integers(1, 30))) % 200] = True
                if closed and not key:
                    stays[key][:] = True
            places, tight = city._places(shapes, stays)
            self.assertIsNone(tight)
            used = np.zeros((3, 8, 8, 200), int)
            for key, (w, h, *_) in shapes.items():
                self.assertEqual((places[key] >= 0).tolist(), stays[key].tolist())
                here = places[key][stays[key]]
                # A window needs a place at a multiple of its size.
                self.assertFalse(np.any(here % 8 % w) or np.any(here // 8 % 8 % h))
                for sector in np.flatnonzero(stays[key]):
                    page, y, x = places[key][sector] // 64, places[key][sector] // 8 % 8, places[key][sector] % 8
                    used[page, y:y + h, x:x + w, sector] += 1
                    # It moves only while it is away.
                    if stays[key][sector - 1]:
                        self.assertEqual(places[key][sector], places[key][sector - 1])
            self.assertEqual(used.max(), 1)
        large = city.SHAPES[-1]
        self.assertEqual(large, (4, 4, 128, 128, 256))
        # Twelve large pictures fill the memory. The one that does not fit is only there for a while.
        stays = {key: np.ones(9, bool) for key in range(12)} | {12: np.arange(9) // 3 == 1}
        self.assertEqual(city._places({key: large for key in range(13)}, stays)[1].tolist(), [3, 4, 5])
        self.assertIsNone(city._places({key: large for key in range(12)}, {key: stays[key] for key in range(12)})[1])

    def test_the_store_has_what_the_panels_show(self):
        keys = range(1, 41)
        names = {key: SimpleNamespace(name="SGN_SIGN", image=lambda key=key: noise(key)) for key in keys}
        # The panels of the first three keys repeat their pictures.
        sectors = [[self.card(1 + 2 * (key < 4), 1, key=key) for key in {1 + i % 3, 4 + i // 3 % 37, 4 + i // 2 % 37}]
                   for i in range(90)]
        pages, palettes, places, store = city._loaded(sectors, names)
        self.assertEqual(([len(page) for page in pages], len(palettes)), ([65536] * 3, city.ROWS * 1280))
        self.assertLessEqual(len(store), city.STORE)
        below = np.frombuffer(palettes, "<u2").reshape(city.ROWS, 640)

        def texels(memory, look, u, v):
            """What the GPU reads in its memory, as rows of bytes from x = 768 on."""
            row, column = divmod(look >> 16, 64)
            x, y = (look & 15) * 128 - 1536, (look >> 4 & 1) * 256
            self.assertEqual(look & 0xff60, 0)
            if look & 0x80:
                numbers = memory[y + v, x + u]
            else:
                numbers = memory[y + v, x + u // 2] >> u % 2 * 4 & 15
            return below[row - city.TOP, 16 * column + numbers.astype(int)]
        plan, at, *have = city.HEADER.unpack_from(store)
        self.assertEqual((at, len(store) - plan), (0, 90 * 40))
        cells = np.frombuffer(store[:plan], np.uint8).reshape(-1, 32, 32)
        words = np.frombuffer(store[plan:], "<u4").reshape(90, 10)
        blob, kinds = city._pack(sectors, places), set()
        for i, sector in enumerate(sectors):
            for k, word in enumerate(map(int, words[i])):
                if k >= len(sector):
                    self.assertEqual(word, 0)
                    continue
                first, spot, w, h = word & 1023, word >> 10 & 255, word >> 18 & 7, word >> 21
                look, x, y, right, down = places[i][sector[k][2]]
                self.assertEqual({struct.unpack_from("<I", blob, 580 * i + at + 4 * k)[0] for at in (city.LOOKS_AT, city.OWN_AT)}, {look})
                # The cells of a picture lie row by row. The street program puts them into the memory of the GPU.
                memory = np.zeros((512, 512), np.uint8)
                memory[spot // 16 * 32:, spot % 16 * 32:][:h * 32, :w * 32] = cells[first:first + w * h].reshape(
                    h, w, 32, 32).swapaxes(1, 2).reshape(h * 32, w * 32)
                v, u = np.indices((down + 1, right + 1))
                self.assertTrue(right + 1 in city.SIDES and x + right < 256 and y + down < 256)
                colors = texels(memory, look, x + u, y + v)
                shown = np.dstack([colors >> shift & 31 for shift in (0, 5, 10)]) * 8.
                tile = city._tile(names[sector[k][2]], names, (right + 1, down + 1), city._curves((.58, .68, .87)), True,
                                  [sector[k][2] < 4, False])
                self.assertLess(np.abs(shown - np.asarray(tile)[:, :, :3]).mean(), 12 if look & 0x80 else 45)
                kinds.add(look >> 7 & 1)
        self.assertEqual(kinds, {0, 1})
        # The pages hold what the first sectors need, and the notes say so.
        for k, word in enumerate(map(int, words[0][:len(sectors[0])])):
            first, spot, w, h = word & 1023, word >> 10 & 255, word >> 18 & 7, word >> 21
            self.assertEqual([have[spot + 16 * y + x] for y in range(h) for x in range(w)], list(range(first, first + w * h)))
        memory = np.frombuffer(b"".join([*pages, bytes(65536)]), np.uint8).reshape(2, 2, 256, 256).swapaxes(1, 2).reshape(512, 512)
        for spot, cell in enumerate(have):
            y, x = spot // 16 * 32, spot % 16 * 32
            self.assertTrue((memory[y:y + 32, x:x + 32] == (cells[cell] if cell else 0)).all())

    def test_boards_across_the_street_are_marked(self):
        """The view back does not turn their pictures, for they show them to both sides."""
        walls = [((-900, -400), (-900, 400)), ((-700, 100), (650, -90)), ((880, 400), (900, -400)), ((-300, 0), (300, 0))]
        sectors = bytearray(3 * city.STRIDE)
        for i, ends in enumerate(walls):
            corners = [value for top in (900, 0) for x, z in ends for value in (x, top, z, 0, 0)]
            city.QUAD.pack_into(sectors, city.STRIDE + 4 + i * city.QUAD.size, 0xe2000000, *corners)
        looks = [0x7d40008c + i for i in range(4)]
        city.describe(sectors, city.STRIDE, 4, looks)
        words = struct.unpack_from("<21I", sectors, city.STRIDE + city.LOOKS_AT)
        self.assertEqual(words, (*looks, *[0] * 6, *looks, *[0] * 6, 0b1010))
        self.assertFalse(any(sectors[:city.STRIDE]) or any(sectors[2 * city.STRIDE:]))
        header = (ROOT / "src/downtown.h").read_text(encoding="utf-8")
        self.assertIn("unsigned look[10],own[10],boards,unused[33];", header)
        self.assertEqual(city.BOARDS_AT, city.STRIDE - 34 * 4)

    def test_a_new_start_needs_no_more_than_a_frame_can_load(self):
        # Ten signs stand in each of the first sectors. The pages have room for larger ones.
        names = {key: SimpleNamespace(name="SGN_SIGN", image=lambda key=key: noise(key)) for key in range(40)}
        sectors = [[self.card(1, 1, key=10 * i + k) for k in range(10)] if i < 4 else [] for i in range(60)]
        *_, store = city._loaded(sectors, names)
        words = np.frombuffer(store, "<u4", offset=city.HEADER.unpack_from(store)[0])
        needed = sum((int(word) >> 18 & 7) * (int(word) >> 21) for word in words)
        self.assertTrue(60 < needed <= city.BURST, needed)

    def test_view_from_the_road(self):
        n = 40
        sectors = [[] for _ in range(n)]
        sectors[20] = [self.card(2, 1, key=1), self.card(1, 1, key=2, x=-10.)]
        sectors[2] = [self.card(1, 1, key=3)]
        route = np.arange(n) * 8 + 0j
        ahead, level = np.ones(n) + 0j, np.zeros(n)
        seen = city._views(sectors, (route, ahead, level))
        # The same wall on both sides. One of them repeats its picture.
        np.testing.assert_allclose(seen[1][0], seen[2][0])
        np.testing.assert_allclose(seen[1][1] * 2, seen[2][1])
        np.testing.assert_allclose(seen[1][2], seen[2][2])
        # Nobody looks at the third sector from the far end of the road.
        self.assertEqual(seen[3].shape[1], 1)
        # From two sectors away a wall is several times as large as from eleven.
        self.assertGreater(seen[2][2].max(), 5 * seen[2][2].min())
        # A road that comes from the side does not show it from as far away.
        bent = np.concatenate([1j * np.arange(-15, 0) * 8 + 120, np.arange(15, n) * 8 + 0j])
        turn = np.concatenate([np.full(15, 1j), np.ones(n - 15) + 0j])
        self.assertLess(city._views(sectors, (bent, turn, level))[1].shape[1], seen[1].shape[1])

    def test_a_fence_does_not_make_a_bridge(self):
        def piece(key, a, b, high):
            corners = [(x, h, 0., u, v) for h, v in ((high, 0.), (6., 1.)) for x, u in ((a, 0.), (b, 1.))]
            return 1., a > 0, key, corners, "detail"
        fence, beam, lamp = piece(1, -14., 14., 12.), piece(2, -14., 14., 7.), piece(3, 1., 2., 7.)
        self.assertEqual({card[2] for card in city._overhead([fence, beam, lamp], 8., {1}, True)}, {2})
        self.assertEqual(city._overhead([fence, lamp], 8., {1}, True), [])
        self.assertEqual({card[2] for card in city._overhead([fence, beam], 8.)}, {1})
        # The beam shows its picture as large as the piece did, once in 28 m. A post shows a strip of it.
        for _, _, _, points, kind in city._overhead([beam], 8., (), True):
            self.assertAlmostEqual(abs(points[1][3] - points[0][3]), .5 if kind == "beam" else .2)


@unittest.skipUnless(os.getenv("NSFU_TEST_DATA"), "private media is optional")
class PrivateCityTests(unittest.TestCase):
    def test_v19_layout(self):
        pages, palettes, blob, store = city.bake(Path(os.environ["NSFU_TEST_DATA"]), 1001, ta=True, urban=True)
        self.assertEqual(len(blob), 551 * 580)
        self.assertLessEqual(len(store), city.STORE)
        self.assertEqual(len(store), city.HEADER.unpack_from(store)[0] + 551 * 40)
        self.assertEqual([len(page) for page in pages], [65536] * 3)
        self.assertEqual(len(palettes), city.ROWS * 1280)
        pages, repeated = set(), 0
        for at in range(0, len(blob), 580):
            count, = struct.unpack_from("<I", blob, at)
            self.assertLessEqual(count, 10)
            for i in range(count):
                word, = struct.unpack_from("<I", blob, at + 4 + 36 * i)
                self.assertEqual(word >> 20, 0xe20)
                pages.add(struct.unpack_from("<I", blob, at + city.LOOKS_AT + 4 * i)[0] & 0xffff)
                repeated += bool(word & 0xfffff)
        # All pages with 16 colours, and some with 256.
        self.assertLessEqual({12, 13, 14, 15, 28, 29}, pages)
        self.assertTrue(pages - {12, 13, 14, 15, 28, 29} and pages <= {12, 13, 14, 15, 28, 29, 0x8c, 0x8e, 0x9c})
        self.assertGreater(repeated, 500)

    def test_v16_layout(self):
        pages, cluts, blob, _ = city.bake(Path(os.environ["NSFU_TEST_DATA"]), 1001, ta=True)
        self.assertEqual(len(blob), 551 * 580)
        self.assertEqual([len(page) for page in pages], [65536] * 3)
        self.assertEqual([len(clut) for clut in cluts], [512] * 3)
        counts = [row[0] for row in struct.iter_unpack("<I576x", blob)]
        self.assertLessEqual(max(counts), 10)
        self.assertGreater(sum(bool(n) for n in counts), 530)
        for i, n in enumerate(counts):
            self.assertEqual(blob[i * 580 + 4 + n * 36:(i + 1) * 580], bytes((16 - n) * 36))

    def test_route_1001(self):
        pages, cluts, blob, store = city.bake(Path(os.environ["NSFU_TEST_DATA"]), 1001)
        self.assertEqual(store, b"")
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
