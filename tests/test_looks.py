# SPDX-License-Identifier: Apache-2.0
"""The colours of the player's car: the converter with a made-up list of parts, and the guest's mixer on the PC."""
import os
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
import convert
import demo
import looks
import polygons

key = convert.solid_key


def chunk(tag, raw):
    return struct.pack("<2I", tag, len(raw))+raw


def material(name, low, high, solid=.5, shine=(1., 1., 1.), sheen=(1., 1., 1.)):
    """A material as the game stores it: each colour has a factor of its own."""
    values = [2., *(v/2 for v in low), .5, *(v*2 for v in high), 0., solid, 9., 0., 0., 0., 0., 1., *shine, 3., 0., 0., 0., 0., 4.,
              *(v/4 for v in sheen)]
    return chunk(0x135200, struct.pack("<12xI4x28s28f", key(name), name, *values))


def game_file(parts, materials):
    """GLOBALB.BUN with a list of parts. Each part is a slot, a level, a brand and its attributes."""
    records, attributes = b"", b""
    for slot, level, brand, more, *name in parts:
        records += looks.PART.pack(key(*name) if name else 0, key(brand), slot, level, len(attributes)//8, len(more))
        attributes += b"".join(struct.pack("<2I", key(name), value) for name, value in more.items())
    lists = [(0x34603, struct.pack("<6I", 0, 0, 0, 0, len(parts), 0)), (0x34604, records), (0x34605, attributes), (0x34606, b"\0")]
    return chunk(0x34600, bytes(64))+b"".join(materials)+chunk(0x80034602, b"".join(chunk(*box) for box in lists))


def rgb(*values, suffix="", **more):
    return {**{name+suffix: value for name, value in zip(("RED", "GREEN", "BLUE"), values)}, **more}


# The name whose key is the one of a part's material does not matter here.
def made_of(name, **attributes):
    return dict(attributes, MATERIAL=key(name))


class Converter(unittest.TestCase):
    def convert(self, parts, materials):
        before = looks.MATERIAL
        looks.MATERIAL = key(b"MATERIAL")
        try:
            return looks.convert_looks(game_file([(slot, level, brand, {name.encode(): value for name, value in more.items()}, *part)
                                                  for slot, level, brand, more, *part in parts], materials))
        finally:
            looks.MATERIAL = before

    def test_paints_tints_and_lights(self):
        found = self.convert([
            (30, 2, b"GLOSS", made_of(b"SHINY", **rgb(200, 0, 0)), b"RED"), (30, 1, b"GLOSS", made_of(b"SHINY", **rgb(0x1ff, 255, 255)), b"WHITE"),
            (30, 3, b"PEARL", made_of(b"SHELL", **rgb(100, 100, 100)), b"SEA"), (30, 1, b"METAL", made_of(b"FLAKE", **rgb(255, 128, 0)), b"SUN"),
            (30, 4, b"GLOSS", {}), (30, 1, b"RIMS", {}), (7, 1, b"GLOSS", {}),
            (115, 0, b"", {}), (115, 1, b"", made_of(b"SMOKE"), b"DARK"), (115, 2, b"", made_of(b"RUBY"), b"RED GLASS"),
            (116, 0, b"", {}), (116, 1, b"", {**rgb(0, 0, 255, ALPHA=255), **rgb(0, 0, 0, suffix="2", ALPHA2=255)}, b"BLUE"),
            (116, 3, b"", {**rgb(200, 100, 0, ALPHA=128), **rgb(0, 200, 0, suffix="2", ALPHA2=255)}, b"TWO"),
            (30, 2, b"VINYL", rgb(9, 9, 9), b"VINYL_L2_COLOR01"), (30, 1, b"VINYL", rgb(2, 2, 2), b"VINYL_L1_COLOR02"),
            (30, 1, b"VINYL", rgb(1, 1, 1), b"VINYL_L1_COLOR01"), (30, 1, b"VINYL", rgb(3, 3, 3), b"ANOTHER"),
            (30, 3, b"RIM", rgb(7, 8, 9), b"LAST RIM"), (30, 1, b"RIM", rgb(4, 5, 0x1ff), b"RIM"), (30, 1, b"CALIPER", rgb(255, 0, 0), b"BRAKE"),
            (30, 2, b"MUFFLER", rgb(0, 0, 80), b"PIPE"), (30, 1, b"HOSE", rgb(1, 2, 3), b"HOSE"), (41, 1, b"RIM", rgb(9, 9, 9))],
            [material(b"SHINY", (.4,)*3, (.8,)*3, shine=(.5,)*3, sheen=(.2,)*3),
             material(b"FLAKE", (.1,)*3, (.8,)*3, shine=(1., 1., .5), sheen=(.1,)*3),
             material(b"SHELL", (.8, .1, .4), (.4, .4, .8)), material(b"SMOKE", (0,)*3, (.1,)*3, solid=.25),
             material(b"RUBY", (0,)*3, (.5, 0, 0), solid=2.)])
        self.assertEqual([(row["finish"], row["level"], row["key"]) for row in found["paints"]],
                         [(0, 1, key(b"WHITE")), (0, 2, key(b"RED")), (1, 1, key(b"SUN")), (2, 3, key(b"SEA"))])
        white, red, metal, pearl = found["paints"]
        # White gloss gets all the light from every side, and it is the measure for the others.
        self.assertEqual([white[name] for name in ("facing", "turned", "shine", "sheen")], [[255]*3, [255]*3, [128]*3, [128]*3])
        self.assertEqual((red["facing"], red["turned"]), ([200, 0, 0],)*2)
        self.assertEqual((metal["facing"], metal["turned"]), ([255, 128, 0], [64, 32, 0]))
        self.assertEqual((metal["shine"], metal["sheen"]), ([255, 255, 128], [64]*3))
        self.assertEqual((pearl["facing"], pearl["turned"]), ([50, 50, 100], [200, 25, 100]))
        # A vinyl on a finish is as bright as the finish itself. White gloss shows all of it.
        self.assertEqual([row["strength"] for row in found["paints"]], [128, 128, 128, 85])
        self.assertEqual(found["inks"], [dict(level=level, color=[i]*3, key=key(name)) for level, i, name in (
            (1, 1, b"VINYL_L1_COLOR01"), (1, 2, b"VINYL_L1_COLOR02"), (1, 3, b"ANOTHER"), (2, 9, b"VINYL_L2_COLOR01"))])
        # The colours of single parts are among the paints as well. The one for hoses has no use here, and slot 41 has none.
        self.assertEqual([found[name] for name in ("rims", "pipes", "brakes")], [
            [dict(level=1, color=[4, 5, 255], key=key(b"RIM")), dict(level=3, color=[7, 8, 9], key=key(b"LAST RIM"))],
            [dict(level=2, color=[0, 0, 80], key=key(b"PIPE"))], [dict(level=1, color=[255, 0, 0], key=key(b"BRAKE"))]])
        self.assertEqual(found["tints"], [dict(level=1, glass=[51]*3, depth=63, key=key(b"DARK")),
                                          dict(level=2, glass=[255, 0, 0], depth=255, key=key(b"RED GLASS"))])
        self.assertEqual(found["neons"], [dict(level=1, light=[0, 0, 255], other=[0]*3, key=key(b"BLUE")),
                                          dict(level=3, light=[100, 50, 0], other=[0, 200, 0], key=key(b"TWO"))])

    def test_bad_files_are_refused(self):
        white, shiny = (30, 1, b"GLOSS", made_of(b"SHINY", **rgb(255, 255, 255))), material(b"SHINY", (.4,)*3, (.8,)*3)
        self.assertEqual(len(self.convert([white], [shiny])["paints"]), 1)
        for name, parts, materials in (("unknown material", [white], []), ("no gloss", [(30, 1, b"PEARL", white[3])], [shiny]),
                                       ("too many", [white]*129, [shiny]), ("invalid", [white], [material(b"SHINY", (.4,)*3, (float("nan"),)*3)])):
            with self.subTest(name), self.assertRaises(ValueError):
                self.convert(parts, materials)
        with self.assertRaises(ValueError):
            looks.database(chunk(0x34600, bytes(64)))
        whole = game_file([(30, 1, b"GLOSS", {b"RED": 1})], [])
        with self.assertRaises(ValueError):
            looks.database(whole.replace(struct.pack("<2I", key(b"RED"), 1), b"").replace(struct.pack("<2I", 0x34605, 8), struct.pack("<2I", 0x34605, 0)))


class Table(unittest.TestCase):
    def test_layout(self):
        source = (ROOT/"src/looks.h").read_text("utf-8")
        most = {name: int(value) for name, value in re.findall(r"LOOK_(PAINTS|TINTS|NEONS|INKS|ACCENTS)=(\d+)", source)}
        accents = {looks.MOST[kind] for kind in looks.ACCENTS}
        self.assertEqual(most, {kind.upper()+"S": most for kind, most in looks.MOST.items() if kind not in looks.ACCENTS} |
                         dict(ACCENTS=accents.pop()))
        self.assertFalse(accents)
        table = looks.pack(demo.looks())
        self.assertEqual(len(table), looks.BYTES)
        self.assertEqual(looks.HEAD.unpack_from(table), (b"NHL3", 24, 12, 13, 8, 12, 72, 26, 6, 6))
        self.assertEqual(looks.pack(looks.unpack(table)), table)
        # A package from before the colours for single parts still works.
        older = {name: rows for name, rows in demo.looks().items() if name[:-1] not in looks.ACCENTS}
        self.assertEqual(looks.HEAD.unpack_from(looks.pack(older))[-3:], (0, 0, 0))
        # The guest has no use for the key by which the game knows a look.
        self.assertEqual(looks.unpack(table), {name: [{word: list(value) if isinstance(value, tuple) else value for word, value in row.items()
                                                       if word != "key"} for row in rows] for name, rows in demo.looks().items()})

    def test_what_the_guest_cannot_hold(self):
        for change in (lambda table: table["paints"].reverse(), lambda table: table["paints"].clear(),
                       lambda table: table["tints"].extend(table["tints"]*4), lambda table: table["neons"][0].update(level=0),
                       lambda table: table["paints"][3].update(facing=[0, 256, 0]), lambda table: table["paints"][0].update(strength=0),
                       lambda table: table["inks"].extend(table["inks"]), lambda table: table["rims"].extend(table["rims"]*2),
                       lambda table: table["brakes"][0].update(color=[0, 0, -1])):
            table = demo.looks()
            change(table)
            with self.assertRaises(ValueError):
                looks.pack(table)

    def test_the_way_over_the_page(self):
        """The keys of the menu's checks lead to every cell. The cursor moves as in src/looks_menu.h."""
        page = check_hub.Palette(looks.pack(demo.looks()))
        cells = [(group, cell) for group in range(5) for cell in range(page.cells(group))]
        lines = [[pick for pick in cells if pick[0] == group][at:at+10] for group in range(5) for at in range(0, page.cells(group), 10)]
        row = column = 0
        for pick in cells[::7]+cells[::-5]:
            for value, frames in page.go(*pick, lambda key, times: [(key, 1)]*times):
                if value in (check_hub.UP, check_hub.DOWN):
                    row = (row+(1 if value == check_hub.DOWN else -1)) % len(lines)
                else:
                    column = min(column, len(lines[row])-1)+(1 if value == check_hub.RIGHT else -1)
            self.assertEqual(lines[row][min(column, len(lines[row])-1)], pick)
        # The paints count through all finishes. Zero is the first kind of paint, clear glass or no light.
        self.assertEqual(page.look((1, 0), (check_hub.WINDOWS, 2), (check_hub.NEON, 3)), 25 | 2 << 8 | 3 << 13)

    def test_the_way_to_the_colours_of_a_part(self):
        """The first row picks a part. Below it are the part as it is and its colours, and there the cursor begins on what the car wears."""
        page, wide = check_hub.Palette(looks.pack(demo.looks())), check_hub.Palette.WIDE
        cells = [1+page.colours(part) for part in range(1, 5)]
        page.open()
        part, row, column, worn = 0, 1, 0, [0]*5

        def last():
            """The last cell of this row."""
            return min(wide, cells[part-1]-(row-1)*wide)-1

        for wish, share in ((2, 1), (2, .3), (1, .7), (4, 1), (3, .5), (2, 0), (1, 1), (4, 0), (1, 0)):
            number = round(share*(cells[wish-1]-1))
            for value, _ in page.dye(wish, number, lambda key, times=1: [(key, 1)]*times):
                if value == check_hub.UP:
                    row -= 1
                elif value == check_hub.DOWN:
                    row += 1
                    if row == 1:
                        row, column = 1+worn[part]//wide, worn[part] % wide
                elif value == check_hub.SPACE:
                    worn[part] = (row-1)*wide+min(column, last())
                elif row:
                    column = min(column, last())+(1 if value == check_hub.RIGHT else -1)
                else:
                    part = (part+(1 if value == check_hub.RIGHT else -1)) % 5
            self.assertEqual((part, worn[part]), (wish, number))
        self.assertEqual(page.word(), sum(number << 8*i for i, number in enumerate(worn[1:])))


class Mixer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which("clang") or shutil.which("cc")
        if not compiler:
            raise unittest.SkipTest("needs a C compiler for this PC")
        cls.folder = TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.tmp = Path(cls.folder.name)
        cls.exe = cls.tmp/"looks.exe"
        polygons.optics(cls.tmp/"optics.h")
        subprocess.run([compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-Wno-unused-const-variable", "-I", cls.tmp,
                        "-I", ROOT/"src", ROOT/"tests/looks.c", "-o", cls.exe], check=True, timeout=60)

    def mix(self, table, steps):
        """The table of light after each step, and what the program says. A step has a number for the paint, the tint, the spoiler and
        the pipes, and how many slopes the guest mixes."""
        (self.tmp/"table.bin").write_bytes(looks.pack(table))
        out = subprocess.run([self.exe, self.tmp/"table.bin", self.tmp/"light.bin"], input="".join(
            " ".join(map(str, step))+"\n" for step in steps), capture_output=True, text=True, check=True, timeout=60).stdout.split("\n")
        light = np.fromfile(self.tmp/"light.bin", "<u4").reshape(len(steps), len(polygons.MATERIALS), 16, 64, 2)
        return np.stack([light >> shift & 255 for shift in (24, 16, 8, 0)], -1).astype(int), out

    def test_the_first_paints(self):
        exact = [np.array(list(polygons.colours(paint))).reshape(len(polygons.MATERIALS), 16, 64, 2) for paint in polygons.PAINTS]
        plain = dict(finish=0, level=1, shine=[128]*3, sheen=[128]*3, strength=128)
        table = dict(paints=[dict(plain, facing=list(c), turned=list(c)) for c in polygons.PAINTS], tints=[], neons=[], inks=[])
        found, _ = self.mix(table, [(style, 0, style, 0, 64) for style in (0, 1, 2, 3, 4, 5, 6, 7, 0)])
        for style, light in enumerate(found):
            wanted = np.stack([exact[style % 4] >> shift & 255 for shift in (24, 16, 8, 0)], -1).astype(int)
            self.assertLessEqual(abs(light-wanted).max(), 1, f"paint {style}")

    def test_a_paint_in_two_colours_and_a_tint(self):
        table = dict(paints=[dict(finish=2, level=3, facing=[200, 20, 60], turned=[30, 60, 200], shine=[255, 128, 0], sheen=[0]*3, strength=128)],
                     tints=[dict(level=1, glass=[255, 0, 0], depth=200)], neons=[], inks=[])
        found, out = self.mix(table, [(0, 0, 0, 0, 8), (4, 1, 0, 0, 12), (4, 1, 0, 0, 12), (4, 1, 0, 0, 12), (4, 1, 0, 0, 12),
                                      (4, 0, 0, 0, 32), (4, 1, 0, 0, 32)])
        # The number of the table's state, whether something was left before and after the step, and how far each part is.
        self.assertEqual(out[:7], ["0 00 16 16 16 16", "1 11 12 16 16 16", "3 11 16 8 16 16", "4 10 16 16 16 16", "4 00 16 16 16 16",
                                   "5 10 16 16 16 16", "6 10 16 16 16 16"])
        self.assertTrue((found[4] == found[6]).all())  # In steps or at once.
        paint, glass = found[-1][1], found[-1][2]
        others = [0, 3, 4, 5, 6, 7]
        self.assertTrue((found[-1][others] == found[0][others]).all())
        self.assertTrue((found[-1][:, :, :32] == found[-1][:, :, 32:]).all())
        self.assertGreater(paint[3, 0, 0, 1], 4*paint[3, 0, 0, 3]//2)     # Upright, it is red
        self.assertGreater(paint[15, 0, 0, 3], 3*paint[15, 0, 0, 1])      # and from above it is blue.
        self.assertEqual(paint[:, :, 1, 3].max(), 0)                      # No blue light in its reflections.
        self.assertTrue((glass[:, :, 0, 1:] == 155).all())                # The tint covers some of the glass.
        self.assertTrue((glass[:, :, 1, 1] > found[-2][2][:, :, 1, 1]+20).all())

    def test_a_paint_that_was_ready_before(self):
        """The paint below a picture changes in one frame. It is the same as one that the guest mixes in place."""
        table = dict(paints=[dict(finish=2, level=3, facing=[200, 20, 60], turned=[30, 60, 200], shine=[255, 128, 0], sheen=[90]*3, strength=90)],
                     tints=[], neons=[], inks=[])
        red, other = 0, 4 | 256  # LIGHT_PICTURE
        found, out = self.mix(table, [(red, 0, red, 0, 64), (other, 0, red, 0, 64), (red, 0, red, 0, 64), (other, 0, red, 0, -15), (other, 0, red, 0, -1),
                                      (other, 0, red, 0, -3), (red, 0, red, 0, -16), (2, 0, red, 0, -9), (3, 0, red, 0, -9), (3, 0, red, 0, -7)])
        same = [int(line.split()[0]) for line in out[:len(found)]]
        for step, like in ((3, 2), (4, 1), (5, 1), (6, 2), (8, 2)):  # In the last one another wish begins anew.
            self.assertTrue((found[step] == found[like]).all(), step)
        self.assertFalse((found[9] == found[2]).all())
        # Its own number for every state, and nothing left behind a paint that came at once.
        self.assertEqual(same, [0, 1, 2, 2, 3, 3, 4, 4, 4, 5])
        self.assertEqual([line.split()[1] for line in out[:len(found)]], ["00", "10", "10", "11", "10", "00", "10", "11", "11", "10"])

    def test_the_check_of_the_menu_knows_both_colours_of_a_paint(self):
        """A gloss paint of the PC game can have another hue from the side. check_hub.py once took that for a wrong colour."""
        facing, turned, pipe = [230, 90, 10], [180, 60, 40], [70, 130, 240]
        table = dict(paints=[dict(finish=0, level=1, facing=facing, turned=turned, shine=[128]*3, sheen=[128]*3, strength=128)],
                     tints=[], neons=[], inks=[], pipes=[dict(level=1, color=pipe)])
        self.mix(table, [(0, 0, 4, 1, 64)])
        light = np.fromfile(self.tmp/"light.bin", "<u4").reshape(len(polygons.MATERIALS), -1)
        paint, spoiler, exhaust = (light[polygons.MATERIALS.index(name)].tobytes() for name in ("paint", "spoiler", "pipe"))
        self.assertLessEqual(check_hub.lit(paint, polygons.PAINTS[0]), 1)
        self.assertEqual(check_hub.lit(spoiler, facing, turned), 0)
        self.assertEqual(check_hub.lit(exhaust, pipe, None, 32), 0)
        self.assertGreater(check_hub.lit(spoiler, facing), 5)
        self.assertGreater(check_hub.lit(spoiler, polygons.PAINTS[0]), 100)

    def test_a_black_car_is_not_see_through(self):
        """The board shows the street where a pixel of a car is black, so every highlight has some green."""
        dark = dict(finish=0, level=1, facing=[0]*3, turned=[0]*3, shine=[0]*3, sheen=[0]*3, strength=1)
        table = dict(paints=[dark], tints=[dict(level=1, glass=[0]*3, depth=255)], neons=[], inks=[], pipes=[dict(level=1, color=[0]*3)])
        found, _ = self.mix(table, [(4, 1, 4, 1, 64), (4 | 256, 1, 4, 1, 64)])
        for light in found:
            self.assertEqual(light[:, :, :, 1, 2].min(), 4)
        self.assertEqual(found[0][1, :, :, 1].reshape(-1, 4).max(0).tolist(), [0, 0, 4, 0])

    def test_a_picture_on_the_paint(self):
        """The picture has the colours. The table keeps the finish, and adds what the second colour of a pearl has more."""
        same = dict(level=1, shine=[128]*3, sheen=[128]*3, strength=128)
        table = dict(paints=[dict(same, finish=0, facing=[200, 20, 60], turned=[200, 20, 60]),
                             dict(same, finish=2, facing=[200, 20, 60], turned=[30, 220, 60], shine=[0]*3, sheen=[0]*3)], tints=[], neons=[], inks=[])
        skin = 256  # LIGHT_PICTURE
        found, out = self.mix(table, [(paint, 0, 0, 0, 64) for paint in (0, 0 | skin, 2 | skin, 4 | skin, 5 | skin, 5)])
        self.assertEqual([line.split()[0] for line in out[:6]], [*"012345"])
        exact = np.array(list(polygons.colours(polygons.PAINTS[0], True))).reshape(len(polygons.MATERIALS), 16, 64, 2)
        wanted = np.stack([exact >> shift & 255 for shift in (24, 16, 8, 0)], -1).astype(int)
        self.assertLessEqual(abs(found[1]-wanted).max(), 2)
        for light in found[1:4]:
            self.assertTrue((light == found[1]).all())                    # Of these three paints only the picture differs.
        paint = found[4][1]
        self.assertTrue((np.ptp(paint[:, :, 0, 1:], axis=-1) == 0).all())  # Grey light on every slope,
        self.assertEqual(paint[:, :, 1, [1, 3]].max(), 0)                  # and nothing but green on top of it,
        self.assertGreater(paint[15, 0, 1, 2], paint[3, 0, 1, 2]+20)       # most of all from above.
        others = [0, 2, 3, 4, 5, 6, 7]
        self.assertTrue((found[4][others] == found[5][others]).all())

    def test_a_spoiler_and_pipes_in_colours_of_their_own(self):
        table = demo.looks()
        blue, orange = (next(i for i, row in enumerate(table["paints"]) if row["facing"] == colour) for colour in ([0, 102, 255], [255, 153, 0]))
        table["pipes"][0].update(color=[240, 0, 0])
        table["pipes"][1].update(color=[0, 0, 0])
        found, _ = self.mix(table, [(4+blue, 0, 4+blue, 0, 64), (4+blue, 0, 4+orange, 1, 64), (4+blue | 256, 0, 4+blue, 2, 64), (4+blue, 0, 4+blue, 0, 64)])
        start, own, dark, back = found
        spoiler, pipe = map(polygons.MATERIALS.index, ("spoiler", "pipe"))
        # The spoiler of a car without another paint looks like its paint, also below a picture on the rest of the car.
        for light in (start, dark):
            self.assertTrue((light[spoiler] == start[1]).all())
        self.assertGreater((own[spoiler, :, :, 0, 1]-own[spoiler, :, :, 0, 3]).min(), 0)  # Orange,
        self.assertTrue((own[1] == start[1]).all())                                       # on a car that stays blue.
        # Bare pipes are grey and gleam in the colours of the lights. Rims are flat, so they gleam much less, and nearly in white.
        # Paint takes the other colours away, and a black one still gleams.
        metal = start[polygons.MATERIALS.index("metal")]
        self.assertEqual(np.ptp(start[pipe][:, :, 0, 1:], axis=-1).max(), 0)
        self.assertLess(3*np.ptp(metal[:, :, 1, 1:], axis=-1).max(), np.ptp(start[pipe][:, :, 1, 1:], axis=-1).max())
        self.assertLess(3, 2*metal[:, :, 1, 1:].mean())
        self.assertLess(2*metal[:, :, 1, 1:].mean(), start[pipe][:, :, 1, 1:].mean())
        self.assertEqual(own[pipe, :, :, 0, 2:].max(), 0)
        self.assertGreater(own[pipe, :, :, 0, 1].min(), 90)
        self.assertGreater(own[pipe, :, :, 1, 1].max(), 2*own[pipe, :, :, 1, 2].max())
        self.assertEqual(dark[pipe, :, :, 0, 1:].max(), 0)
        self.assertGreater(dark[pipe, :, :, 1, 1:].max(), 10)
        self.assertLessEqual(abs(back-start).max(), 1)

    def test_the_words_of_the_save_page(self):
        table = demo.looks()
        table["neons"][0].update(light=[0, 80, 255], other=[255, 80, 0])
        _, out = self.mix(table, [(0, 0, 0, 0, 8)])
        # Paint 200 is not on this disc.
        self.assertEqual(out[1], f"{200 | 3 << 8 | 1 << 13:x} {3 << 8 | 1 << 13:x}")
        glow = [int(value, 16) for value in out[2:42]]
        self.assertEqual((glow[0], glow[20], glow[:20]), (0x0050ff, 0x0050ff, glow[20:]))
        self.assertEqual((max(v >> 16 for v in glow), {v >> 8 & 255 for v in glow}), (254, {80}))
        # The last number of each kind of part, and for two of them one more than there is.
        counts = [len(table[name]) for name in ("paints", "rims", "pipes", "brakes")]
        self.assertEqual(out[42], f"{sum(n+(i & 1) << 8*i for i, n in enumerate(counts)):x} {counts[0] | counts[2] << 16:x} {counts[2]}")


@unittest.skipUnless(os.getenv("NSFU_TEST_DATA"), "private media is optional")
class Private(unittest.TestCase):
    def test_the_colours_of_the_game(self):
        raw = convert.unpack((Path(os.environ["NSFU_TEST_DATA"])/"Global/GLOBALB.BUN").read_bytes())
        found = looks.convert_looks(raw)
        # The numbers that the tests of re-nfsu publish.
        self.assertEqual([[(row["finish"], row["level"]) for row in found["paints"]].count((0, level)) for level in (1, 2, 3)],
                         [10, 20, 30])
        self.assertEqual([sum(row["finish"] == finish for row in found["paints"]) for finish in range(3)], [60, 30, 30])
        self.assertEqual((len(found["tints"]), len(found["neons"])), (18, 24))
        self.assertGreater(len(found["inks"]), 3)
        self.assertEqual(len(found["rims"]), 60)
        self.assertTrue(found["pipes"] and found["brakes"])


if __name__ == "__main__":
    unittest.main()
