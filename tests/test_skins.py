# SPDX-License-Identifier: Apache-2.0
"""Vinyls: how they are packed, listed and kept, and the guest's mixer on the PC."""
import collections
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import check_hub
import skins

SIDE = skins.SIDE
Y, X = np.mgrid[:SIDE, :SIDE]


def soft(distance):
    """A cover that runs out over eight texels."""
    return np.clip(distance/8+.5, 0, 1)


def disc(x, y, radius):
    return soft(radius-np.hypot(X-x, Y-y))


def shares():
    """Three inks: a disc in the first, a ring in the second and a corner in the third, with soft edges."""
    parts = np.zeros((SIDE, SIDE, 3))
    inner, outer, corner = disc(200, 220, 70), disc(200, 220, 120), soft(X+Y-880)
    parts[:, :, 0], parts[:, :, 1], parts[:, :, 2] = 255*inner, 255*(1-inner)*(corner == 0), 255*corner
    return parts, np.maximum(outer, corner)


def colours():
    """A vinyl that brings its own colours, and covers the paint only in part."""
    parts = np.zeros((SIDE, SIDE, 3))
    parts[:, :, 0], parts[:, :, 1] = 40+200*(X//64 % 2), 220*(Y//128 % 2)
    return parts, .6*(abs(X-Y) < 60)


def doors():
    picture = np.zeros((SIDE, SIDE, 4))
    picture[(X % 128 < 2) | (Y == 300)] = 0, 0, 0, 255
    return picture


class Packing(unittest.TestCase):
    def test_a_layer_and_back(self):
        parts, cover = shares()
        raw = skins.pack(parts, cover, 3)
        layer = skins.unpack(raw)
        self.assertEqual((layer["inks"], len(raw)), (3, skins.FIRST+128*layer["tiles"]))
        self.assertLess(len(raw), skins.BYTES//3)  # Most tiles have no edge.
        self.assertEqual(skins.trimmed(raw+bytes(1000)), raw)
        found = layer["colours"][layer["index"]]
        hidden = cover < 1/32
        self.assertTrue((layer["index"][hidden] == 0).all() and (found[hidden] == 0).all())
        # Full cover stays full, and every texel adds about what it did before.
        self.assertTrue((found[:, :, 3][cover == 1] == 255).all())
        self.assertLess(abs(found[:, :, 3]/255-cover).max(), .16)  # 15 entries for the edges of all three.
        off = abs(found[:, :, :3]*found[:, :, 3:]/255-parts*cover[:, :, None])[~hidden]
        self.assertLess(off.max(), 48)
        self.assertLess(off.mean(), 2)
        for ink, spot in enumerate(((220, 200), (310, 200), (500, 500))):
            self.assertEqual(found[spot].tolist(), [255*(i == ink) for i in range(3)]+[255])

    def test_other_sizes(self):
        """A small picture is repeated, and a large one is averaged."""
        parts, cover = np.zeros((64, 64, 3)), np.zeros((64, 64))
        parts[10:20, 30:50], cover[10:20, 30:50] = (10, 200, 90), 1
        small = skins.pack(parts, cover)
        self.assertEqual(small, skins.pack(*(np.repeat(np.repeat(v, 16, 0), 16, 1) for v in (parts, cover))))
        layer = skins.unpack(small)
        self.assertEqual(sorted(map(tuple, np.argwhere(layer["index"] > 0)[[0, -1]])), [(80, 240), (159, 399)])
        for shape in ((64, 32, 3), (96, 96, 3), (32, 32, 3)):
            with self.assertRaises(ValueError):
                skins.pack(np.zeros(shape), np.zeros(shape[:2]))

    def test_an_empty_one(self):
        layer = skins.unpack(skins.pack(np.zeros((SIDE, SIDE, 3)), np.zeros((SIDE, SIDE))))
        self.assertEqual((layer["tiles"], layer["shown"], layer["index"].any()), (0, 0, False))

    def test_damage(self):
        raw = skins.pack(*shares(), 3)
        for bad in (b"", raw[:-1], raw+b"\0", b"NSK2"+raw[4:], raw[:4]+struct.pack("<I", 4)+raw[8:],
                    raw[:skins.HEAD.size+4*skins.ENTRIES]+b"\xff\xff"+raw[skins.HEAD.size+4*skins.ENTRIES+2:]):
            with self.assertRaises(ValueError):
                skins.about(bad)
        for parts, cover, inks in ((np.full((64, 64, 3), 256.), np.ones((64, 64)), 0), (np.zeros((64, 64, 3)), np.full((64, 64), 1.1), 0),
                                   (np.zeros((64, 64, 3)), np.ones((64, 64)), 4), (np.zeros((64, 64, 4)), np.ones((64, 64)), 0)):
            with self.assertRaises(ValueError):
                skins.pack(parts, cover, inks)


class Mixing(unittest.TestCase):
    def test_what_lies_on_top(self):
        paint, below, above = (20, 40, 200), np.zeros((64, 64)), np.zeros((64, 64))
        below[:, :40], above[:20] = 1, 1
        layers = [(skins.pack(np.zeros((64, 64, 3))+(255, 0, 0), below, 3), [(250, 0, 0), (0, 0, 0), (0, 0, 0)]),
                  (skins.pack(np.zeros((64, 64, 3))+(0, 90, 0), above), [(0, 0, 0)]*3)]
        picture = skins.colours(skins.mixed(paint, layers))
        for (y, x), wanted in {(100, 100): (0, 90, 0), (100, 500): (0, 90, 0), (400, 100): (250, 0, 0), (400, 500): paint}.items():
            self.assertLessEqual(abs(picture[y, x].astype(int)-wanted).max(), 8)
        # On a finish that swallows light, a vinyl is as dark as the paint.
        dim = skins.colours(skins.mixed(paint, layers, 64))
        self.assertLessEqual(abs(dim[400, 100].astype(int)-(125, 0, 0)).max(), 8)
        self.assertTrue((dim[400, 500] == picture[400, 500]).all())

    def test_the_guest_mixes_the_same(self):
        """src/skin.h has the same picture, to the last bit."""
        compiler = shutil.which("clang") or shutil.which("cc")
        if not compiler:
            self.skipTest("needs a C compiler for this PC")
        files = [skins.pack(*shares(), 3), skins.pack(*colours()), skins.pack(*(v[::-1] for v in shares()), 2), skins.pack(*shares(), 1),
                 skins.doors(doors())]
        inks = [[(250, 250, 250), (200, 30, 0), (20, 20, 20)], [(0, 0, 0)]*3, [(0, 80, 255), (255, 200, 0), (0, 0, 0)], [(7, 3, 1)]*3, [(0, 0, 0)]*3]
        with TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            subprocess.run([compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-I", ROOT/"src", ROOT/"tests/skin.c", "-o", tmp/"skin.exe"],
                           check=True, timeout=60)
            for i, raw in enumerate(files):
                (tmp/f"{i}.bin").write_bytes(raw)
            for paint, bright, order in (((255, 255, 255), 128, (0, 4)), ((9, 99, 180), 128, (1, 0, 2, 3, 4)), ((130, 12, 0), 77, (3, 2, 1, 4)),
                                         ((0, 0, 0), 255, (1, 1, 2, 4)), ((64, 64, 64), 128, ())):
                with self.subTest(order=order):
                    lines = ["%02x%02x%02x %d" % (*paint[::-1], bright)]
                    lines += [" ".join((str(tmp/f"{i}.bin"), *("%02x%02x%02x" % ink[::-1] for ink in inks[i]))) for i in order]
                    subprocess.run([tmp/"skin.exe", tmp/"picture.bin"], input="\n".join(lines)+"\n", text=True, capture_output=True, check=True, timeout=60)
                    seen = np.fromfile(tmp/"picture.bin", "<u2").reshape(SIDE, SIDE)
                    self.assertEqual(int((seen != skins.mixed(paint, [(files[i], inks[i]) for i in order], bright)).sum()), 0)


class Lists(unittest.TestCase):
    layers = [skins.pack(np.zeros((64, 64, 3)), np.eye(64)*(i+1)/4, i) for i in range(4)]

    def row(self, name, group, layer=0, level=1):
        return dict(name=name, group=group, level=level, raw=self.layers[layer])

    def kept(self, **cars):
        """Every car has the last layer for its doors, and the HATCH has other ones for a wide body."""
        with TemporaryDirectory() as tmp:
            skins.keep(tmp, "base", {car: (self.layers[3], self.layers[1] if car == "HATCH" else None, rows) for car, rows in cars.items()})
            files = {row["raw"] for rows in cars.values() for row in rows}|{self.layers[3]}|({self.layers[1]} if "HATCH" in cars else set())
            self.assertEqual(len(list((Path(tmp)/skins.FOLDER).glob("*.bin"))), len(files))
            with self.assertRaises(ValueError):
                skins.load(tmp, "another")
            return skins.load(tmp, "base")

    def test_a_number_for_every_vinyl(self):
        found = self.kept(COUPE=[self.row("TEAR 1", 0), self.row("TEAR 9", 0, 1), self.row("BODY 1", 17, 2)],
                          HATCH=[self.row("TEAR 1", 0), self.row("TEAR 2", 0), self.row("TEAR 9", 0, 1), self.row("KITE", 16, 2), self.row("BODY 1", 17)])
        numbers = skins.numbered(found)
        # By group, then by its first place in a list, then by name.
        self.assertEqual(numbers, {(0, "TEAR 1"): 1, (0, "TEAR 2"): 2, (0, "TEAR 9"): 3, (16, "KITE"): 4, (17, "BODY 1"): 5})
        places = {row["sha256"]: (100+i, 3) for i, row in enumerate(found["COUPE"]["vinyls"])}
        places[found["COUPE"]["lines"]] = 90, 2
        raw = skins.listed(found["COUPE"], numbers, places, 9, lambda row: 7 if row["group"] == 17 else 0)
        self.assertEqual(len(raw), skins.LIST.size+skins.MOST*skins.VINYL.size)
        self.assertEqual(skins.LIST.unpack_from(raw), (b"NHV1", 9, 90 << 8 | 2, 0, 3))
        self.assertEqual((found["COUPE"]["wide"], found["HATCH"]["wide"]), (None, found["HATCH"]["vinyls"][2]["sha256"]))
        self.assertEqual(skins.LIST.unpack_from(skins.listed(found["HATCH"], numbers, collections.defaultdict(lambda: (70, 4), places), 9))[2:],
                         (90 << 8 | 2, 101 << 8 | 3, 5))
        rows = [skins.VINYL.unpack_from(raw, skins.LIST.size+i*skins.VINYL.size) for i in range(4)]
        self.assertEqual([(row[0].rstrip(b"\0").decode(), *row[1:]) for row in rows],
                         [("TEAR 1", 1, 100, 3, 16, 0, 0), ("TEAR 9", 3, 101, 3, 17, 0, 0), ("BODY 1", 5, 102, 3, 18, 17, 7), ("",)+(0,)*6])  # Of level 1.

    def test_what_the_menu_cannot_show(self):
        good = self.row("TEAR 1", 0)
        for name, rows in {"none": [], "too many": [self.row(f"TEAR {i}", 0) for i in range(skins.MOST+1)], "out of order": [self.row("BODY 1", 17), good],
                           "twice": [good, good], "a long name": [self.row("FOURTEEN CHARS", 0)], "no name": [self.row("", 0)],
                           "another alphabet": [self.row("TÊAR", 0)], "an unknown group": [self.row("X", 18)], "a level": [self.row("X", 0, 0, 4)],
                           "a prize": [dict(good, points=-1)]}.items():
            with self.subTest(name), self.assertRaises(ValueError):
                self.kept(COUPE=rows)
        many = {f"CAR{i}": dict(vinyls=[dict(group=0, name=f"{i} {k}") for k in range(128)]) for i in range(8)}
        with self.assertRaisesRegex(ValueError, "too many vinyls"):
            skins.numbered(many)
        many["CAR0"]["vinyls"].pop()
        self.assertEqual(max(skins.numbered(many).values()), skins.NUMBERS)

    def test_the_guest_has_the_same_groups(self):
        source = (ROOT/"src/livery_menu.h").read_text("utf-8")
        names = re.findall(r'"([A-Z ]+)"', source[source.index("vinyl_group[HUB_VINYL_GROUPS]"):].split("};")[0])
        self.assertEqual(tuple(names), skins.GROUPS)
        unique, = map(int, re.findall(r"VINYL_UNIQUE=(\d+), VINYL_MAKERS", source))
        self.assertEqual(skins.GROUPS[unique:unique+2], ("UNIQUE", "MAKERS"))
        hoods = re.findall(r"1u<<(\d+)", re.search("hoods=([^;]+);", source)[1])  # For these the plate shows the hood.
        self.assertEqual([skins.GROUPS[int(bit)] for bit in hoods], [name for name in names if "HOOD" in name])


class Page(unittest.TestCase):
    """The keys that the checks and the tour press. The page itself is src/livery_menu.h, which moves the same way."""
    COLOURS = 72

    def press(self, page, keys):
        """What such a page does, with all vinyls unlocked."""
        offers, state = page
        for key, _ in keys:
            layers, layer, row, table = state["layers"], state["layer"], state["row"], state["table"]
            vinyl, inks = layers[layer]
            taken = {other[0]["number"] for i, other in enumerate(layers) if other[0] and i != layer}
            free = [offer for offer in offers if offer["number"] not in taken]
            step = {check_hub.RIGHT: 1, check_hub.LEFT: -1}.get(key, 0)
            line = {check_hub.DOWN: 1, check_hub.UP: -1}.get(key, 0)
            if row >= 3 and (table or step):
                ink = inks[row-3]+step+16*line
                if 0 <= ink < self.COLOURS or step:
                    inks[row-3] = ink % self.COLOURS
            elif line:
                state["row"] = (row+line) % (3+vinyl["inks"] if vinyl else 2)
            elif row == 0 and step:
                state["layer"] = (layer+step) % 4
            elif row == 0 and key == check_hub.SPACE:
                below = (layer+1) % 4
                layers[layer], layers[below], state["layer"] = layers[below], layers[layer], below
            elif row == 1 and step:
                kinds = [None, *dict.fromkeys(offer["group"] for offer in free)]
                kind = kinds[(kinds.index(vinyl and vinyl["group"])+step) % len(kinds)]
                layers[layer][0] = next((offer for offer in free if offer["group"] == kind), None)
            elif row == 2 and step:
                alike = [offer for offer in free if offer["group"] == vinyl["group"]]
                layers[layer][0] = alike[(alike.index(vinyl)+step) % len(alike)]
            if row >= 3 and key == check_hub.SPACE:
                state["table"] = not table

    def test_the_way_over_the_page(self):
        offers = [dict(number=i+1, group=group, inks=inks) for i, (group, inks) in enumerate(((0, 3), (0, 2), (2, 1), (4, 0), (4, 3), (4, 2), (9, 1), (17, 0)))]
        sheet = check_hub.Sheet(offers)
        page = offers, dict(layers=[[None, [1, 0, 2]] for _ in range(4)], layer=0, row=1, table=False)
        for layer, vinyl, inks in ((0, 5, (71, 40)), (2, 1, (16, 0)), (1, 2, (70,)), (3, 7, ()), (2, 4, (3, 65, 2)), (0, 0, (15, 64, 1))):
            keys = sheet.turn(layer)+sheet.pick(offers[vinyl])
            for i, ink in enumerate(inks):
                keys += sheet.dye(i, ink)
            self.press(page, keys)
            self.assertEqual((sheet.layers, sheet.layer, sheet.row), (page[1]["layers"], page[1]["layer"], page[1]["row"]))
            self.assertIs(sheet.layers[layer][0], offers[vinyl])
        self.press(page, sheet.turn(3)+sheet.lower())
        self.assertEqual((sheet.layers, sheet.layer), (page[1]["layers"], 0))
        self.assertEqual(sheet.words()[0], 8 | 1 << 10 | 0 << 17 | 2 << 24)


if __name__ == "__main__":
    unittest.main()
