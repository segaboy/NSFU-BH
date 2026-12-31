# SPDX-License-Identifier: Apache-2.0
"""Stickers: how they are cut, packed and listed, and the guest's side of it on the PC."""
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
import hub
import skins
import stickers

SIDE = stickers.SIDE
DISC, STAR = 0, 1


def guest_program(folder):
    """tests/sticker.c, built for this PC."""
    compiler, program = shutil.which("clang") or shutil.which("cc"), Path(folder)/"sticker"
    if not compiler:
        raise unittest.SkipTest("needs a C compiler for this PC")
    subprocess.run([compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-I", ROOT/"src", ROOT/"tests/sticker.c", "-o", program], check=True)
    return program


def drawn(shape, size, rgb, second=None):
    """A sticker: a disc or a cross with soft edges in one colour, maybe with a stripe of a second one."""
    width, height = size
    y, x = np.mgrid[:height, :width]+.5
    away = np.hypot(x-width/2, y-height/2)-.45*height if shape == DISC else np.minimum(abs(x-width/2)-.1*width, abs(y-height/2)-.12*height)
    found = np.zeros((height, width, 4), np.uint8)
    found[:, :, :3], found[:, :, 3] = rgb, np.rint(255*np.clip(.5-away/2, 0, 1))
    if second is not None:
        found[height//2:, :, :3] = second
    return found


def forms(shape, rgb, second=None):
    return {form: drawn(shape, size, rgb, second) for form, size in zip(stickers.FORMS, ((64, 64), (128, 64), (256, 64)))}


def makers():
    """One whose stickers only differ in their colour, one with two colours of its own, and one that lacks two forms."""
    return [stickers.Maker("NOVA", (forms(DISC, (240, 240, 240)), forms(DISC, (16, 16, 16))), ("COUPE",), True),
            stickers.Maker("KITE", (forms(STAR, (250, 250, 250), (220, 30, 20)), forms(DISC, (10, 10, 10), (220, 30, 20)))),
            stickers.Maker("OAK", tuple({"WIDE": drawn(STAR, (256, 64), rgb)} for rgb in ((255, 255, 255), (0, 0, 0))), ("COUPE", "HATCH"))]


def flat(left, top, width, height, turn=0., hole=None):
    """A place that lies on the skin as a rectangle of some texels, maybe turned by some degrees, or with a strip in it that is no paint."""
    y, x = (np.mgrid[:SIDE*stickers.FINE, :SIDE*stickers.FINE]+.5)/stickers.FINE
    c, s = np.cos(np.radians(turn)), np.sin(np.radians(turn))
    along, down = x-left-width/2, y-top-height/2
    spot = np.stack(((c*along+s*down)/width+.5, (c*down-s*along)/height+.5), -1)
    inside = ((spot >= 0) & (spot <= 1)).all(-1)
    paint = np.ones(x.shape, bool)
    if hole:
        paint[:, hole[0]*stickers.FINE:hole[1]*stickers.FINE] = False
    texel = y.astype(int)*SIDE+x.astype(int)
    count = np.bincount(texel[paint], minlength=SIDE*SIDE)
    texel, spot = texel[inside & paint], spot[inside & paint]
    return stickers.Place(texel, spot, 1/count[texel])


def paint():
    y, x = np.mgrid[:SIDE, :SIDE]
    return skins._encode(np.stack((x//2, y//2, 255-(x+y)//4), -1)).astype(np.uint16)


def sticker(place, form, maker, black):
    raw = stickers.images(place, form, [maker])
    return raw[1+(black and not maker.shared)], maker.colours[black]


class Cutting(unittest.TestCase):
    def test_pieces_hold_every_texel(self):
        for place, count in ((flat(100, 200, 41, 17), 1), (flat(101, 40, 60, 20, 30), 1), (flat(480, 490, 32, 22), 1), (flat(40, 300, 90, 30, 0, (70, 90)), 2)):
            self.assertEqual(len(place.pieces), count)
            seen = np.zeros((SIDE, SIDE), bool)
            for x, y, width, height in place.pieces:
                self.assertTrue(x % 2 == 0 and width % 8 == 0 and 0 <= x <= SIDE-width and 0 <= y <= SIDE-height)
                seen[y:y+height, x:x+width] = True
            self.assertFalse((place.mask & ~seen).any())
        for x, y, width, height in flat(40, 300, 90, 30, 0, (70, 90)).pieces:
            self.assertTrue(x+width <= 72 or x >= 88)
        self.assertEqual(stickers.cut(np.zeros((SIDE, SIDE), bool)), [])
        with self.assertRaises(ValueError):
            stickers.Place(np.array([5]), np.array([[.5, 1.5]]), np.ones(1))

    def test_a_small_picture_keeps_the_mean(self):
        """A sticker with many more texels than the skin has there covers as much as before, and no texel shows more than all."""
        place = flat(100, 200, 40, 20)
        parts = place.picture(makers()[0].levels[0]["RECT"])
        self.assertAlmostEqual(parts[:, 3].mean(), drawn(DISC, (128, 64), (0, 0, 0))[:, :, 3].mean()/255, delta=.02)
        self.assertLessEqual(parts[:, 3].max(), 1+1e-9)
        # Texels on the edge of the sticker have less of it, but as much as there is on their paint.
        cut = flat(100, 200, 40, 20, 0, (110, 111))
        self.assertAlmostEqual(cut.picture([np.ones((4, 4, 4))])[:, 3].min(), 1)
        self.assertLess(flat(100.5, 200, 40, 20).picture([np.ones((4, 4, 4))])[:, 3].min(), .6)

    def test_the_frame(self):
        place = flat(100, 200, 40, 20)
        frame = place.frame()
        self.assertEqual(sorted(set(frame.ravel().tolist())), [0, 15])
        self.assertTrue((frame[200, 100:140] == 15).all() and (frame[202:218, 102:138] == 0).all() and frame.sum()/15 == 40*20-36*16)

    def test_makers_with_one_and_with_more_colours(self):
        nova, kite, oak = makers()
        self.assertEqual([maker.shared for maker in (nova, kite, oak)], [True, False, True])
        self.assertEqual(stickers.rows([nova, kite, oak]), ([(1, 1), (2, 3), (4, 4)], 5))
        self.assertEqual(nova.colours[1][15].tolist(), [16, 16, 16, 255])
        self.assertEqual(nova.colours[0][:, 3].tolist(), [17*i for i in range(16)])
        full = kite.colours[0][kite.colours[0][:, 3] > 250][:, :3]
        for rgb in ((250, 250, 250), (220, 30, 20)):
            self.assertLessEqual(abs(full-rgb).max(1).min(), 6)
        with self.assertRaises(ValueError):
            stickers.Maker("NOBODY", ({}, {}))

    def test_a_dim_picture_covers_all_the_same(self):
        """Some pictures of the PC game stop at half of the usual cover."""
        dim, plain = drawn(DISC, (64, 64), (200, 100, 0)), drawn(DISC, (64, 64), (200, 100, 0))
        dim[:, :, 3] = plain[:, :, 3]//2
        self.assertLess(abs(stickers.halves(dim)[0]-stickers.halves(plain)[0]).max(), 2)


class Drawing(unittest.TestCase):
    def test_a_sticker_on_paint(self):
        nova, kite, _ = makers()
        place, before = flat(100, 200, 48, 24), paint()
        for maker, black, rgb in ((nova, 0, (240, 240, 240)), (nova, 1, (16, 16, 16)), (kite, 0, (220, 30, 20))):
            raw, colours = sticker(place, "RECT", maker, black)
            after = stickers.stuck(before, place.pieces, raw, colours)
            middle = 216 if maker is kite else 212
            self.assertLessEqual(abs(skins.colours(after)[middle, 124].astype(int)-rgb).max(), 12)
            changed = after != before
            self.assertTrue(changed.any() and not (changed & ~place.mask).any())
        # On a finish that swallows light it is as dark as the paint.
        raw, colours = sticker(place, "RECT", nova, 0)
        self.assertLessEqual(abs(skins.colours(stickers.stuck(before, place.pieces, raw, colours, 64))[212, 124].astype(int)-120).max(), 8)

    def test_a_window(self):
        rows = stickers.panes("WIDE", makers())
        self.assertEqual([len(row) for row in rows], [stickers.PANE]*5)
        texels = stickers.pane(rows[1], makers()[0].colours[0])
        self.assertEqual(texels[16, 128], 0x8000 | 30 << 10 | 30 << 5 | 30)
        self.assertEqual(texels[0, 0], 30 << 10 | 30 << 5 | 30)      # A hole has the colour of what is beside it.
        self.assertFalse(any(stickers.panes("RECT", makers())[4]))   # This maker has none of that form.

    def test_the_guest_does_the_same(self):
        """src/sticker.h has the same texels, to the last bit."""
        nova, kite, oak = makers()
        with TemporaryDirectory() as folder:
            folder = Path(folder)
            run, before = guest_program(folder), paint()
            (folder/"car").write_bytes(before.astype("<u2").tobytes())

            def guest(what, raw, colours, bright=128, pieces=()):
                (folder/"raw").write_bytes(raw)
                rows = [str(bright), *(f"{r | g << 8 | b << 16 | cover << 24:x}" for r, g, b, cover in colours.tolist())]
                rows += [f"{y*SIDE//2+x//2} {width//8} {height}" for x, y, width, height in pieces]
                subprocess.run([str(run), what, str(folder/"car"), str(folder/"raw"), str(folder/"out")], input="\n".join(rows), text=True, check=True)
                return np.frombuffer((folder/"out").read_bytes(), "<u2")

            for place, form, maker, black, bright in ((flat(100, 200, 48, 24), "RECT", nova, 0, 128), (flat(60, 40, 90, 60, 25), "SQUARE", kite, 0, 128),
                                                      (flat(300, 460, 201, 50, -4), "WIDE", oak, 1, 90), (flat(40, 300, 90, 30, 0, (70, 90)), "RECT", kite, 1, 128)):
                raw, colours = sticker(place, form, maker, black)
                np.testing.assert_array_equal(guest("put", raw, colours, bright, place.pieces).reshape(SIDE, SIDE),
                                              stickers.stuck(before, place.pieces, raw, colours, bright))
            for row, colours in zip(stickers.panes("WIDE", [nova, kite, oak])[1:], (nova.colours[1], *kite.colours, oak.colours[0])):
                np.testing.assert_array_equal(guest("pane", row, colours).reshape(stickers.HIGH, stickers.WIDE), stickers.pane(row, colours))


class Keeping(unittest.TestCase):
    def package(self, folder):
        places = {0: (flat(100, 200, 48, 24), "RECT"), 13: (flat(40, 300, 90, 30, 0, (70, 90)), "SQUARE"), 29: (flat(10, 20, 24, 12), "WIDE"),
                  stickers.numbered(4, 2): (flat(60, 100, 24, 12), "RECT")}
        made = makers()
        stickers.keep(folder, "base", made, {"COUPE": (*stickers.fitted(places, made), ("WIDE", "RECT")), "HATCH": (b"", stickers.fitted({}, made)[1], (None, None))})
        return places, made, stickers.load(folder, "base")

    def test_a_package_and_its_lists(self):
        with TemporaryDirectory() as folder:
            places, made, index = self.package(folder)
            with self.assertRaises(ValueError):
                stickers.load(folder, "another")
            files = {path.stem: path.read_bytes() for path in (Path(folder)/stickers.FOLDER).glob("*.bin")}
            self.assertEqual(len(files), 2)
            self.assertEqual(files[index["windows"]], b"".join(stickers.panes("RECT", made)+stickers.panes("WIDE", made)))
            car = index["cars"]["COUPE"]
            place, form = places[13]
            row = car["places"][13]
            self.assertEqual(files[car["sha256"]][row["at"]+3*row["bytes"]:][:row["bytes"]], stickers.images(place, form, made)[3])
            self.assertEqual([i for i, row in enumerate(car["places"]) if row["bytes"]], [0, 13, 29, 52])

            raw = stickers.listed(index, ["HATCH", "COUPE"], 7)
            self.assertEqual(len(raw), stickers.MAKERS.size+stickers.MAKER.size*stickers.MOST)
            self.assertEqual(stickers.MAKERS.unpack_from(raw), (b"NHM1", 7, 3, 5))
            name, white, black, cars, colours = stickers.MAKER.unpack_from(raw, stickers.MAKERS.size)
            self.assertEqual((name.rstrip(b"\0"), white, black, cars), (b"NOVA", 1, 1, stickers.OFFERED | 2))
            self.assertEqual(colours[60:68], bytes((240, 240, 240, 255, 0, 0, 0, 0)))
            self.assertEqual(stickers.MAKER.unpack_from(raw, stickers.MAKERS.size+2*stickers.MAKER.size)[3], 3)

            tail = stickers.tail(index, "COUPE", 1000, 5000)
            wind, rear, sector, *rest = stickers.TAIL.unpack_from(tail)
            self.assertEqual((wind, rear, sector), (5000+2*5, 5000, 1000))  # The pictures of RECT come first.
            first, where = rest[:stickers.PLACES+2], rest[stickers.PLACES+2:]
            self.assertEqual([first[i] for i in (0, 1, 13, 14, 29, 30, 52, 53, 84, 85)], [0, 1, 1, 3, 3, 4, 4, 5, 5, 5])
            self.assertEqual(where[26:28], [row["at"], row["bytes"]])
            at, wide, high = stickers.PIECE.unpack_from(tail, stickers.TAIL.size)
            self.assertEqual((at, wide, high), (200*256+50, 6, 24))
            self.assertEqual(stickers.TAIL.unpack_from(stickers.tail(index, "HATCH", 1000, 5000))[:3], (0, 0, 0))
            self.assertEqual(stickers.tail({}, "COUPE", 0, 0), bytes(len(tail)))

    def test_what_a_package_cannot_hold(self):
        with TemporaryDirectory() as folder:
            nova = makers()[0]
            for number, made in enumerate(([], [nova, nova], [stickers.Maker("A NAME THAT IS TOO LONG", nova.pictures)])):
                (Path(folder)/str(number)).mkdir()
                with self.assertRaises(ValueError):
                    stickers.keep(Path(folder)/str(number), "base", made, {})

    def test_the_lists_can_be_read_again(self):
        with TemporaryDirectory() as folder:
            places, made, index = self.package(folder)
        found = stickers.makers_of(stickers.listed(index, ["HATCH", "COUPE"], 7))
        self.assertEqual([(maker["name"], maker["rows"], maker["cars"], maker["offered"]) for maker in found],
                         [(maker.name, tuple(rows), {"NOVA": 2}.get(maker.name, found[i]["cars"]), maker.offered)
                          for i, (maker, rows) in enumerate(zip(made, stickers.rows(made)[0]))])
        for maker, of in zip(made, found):
            np.testing.assert_array_equal(of["colours"], np.array(maker.colours))
        windows, sector, rows = stickers.places_of(stickers.tail(index, "COUPE", 1000, 5000))
        self.assertEqual((windows, sector), ([5000+2*5, 5000], 1000))
        self.assertEqual([number for number, row in enumerate(rows) if row["pieces"]], sorted(places))
        for number, (place, _) in places.items():
            self.assertEqual((rows[number]["pieces"], rows[number]["bytes"]),
                             ([tuple(piece) for piece in place.pieces], sum(width*height//2 for _, _, width, height in place.pieces)))

    def test_the_words_of_the_save(self):
        """The guest finds every sticker, and the layout of every zone that has two."""
        worn = {("windshield", 0): 5, ("rear window", 0): stickers.BARE, ("left door", 5): 3 | stickers.BLACK, ("right door", 0): 96,
                ("left panel", 0): 1, ("right panel", 1): 2, ("hood", 7): 9}
        small = {"right panel", "hood"}
        pairs = [(stickers.SLOTS[zone]+place, value) for (zone, place), value in worn.items()]+[(stickers.SMALL, 6)]
        with TemporaryDirectory() as folder:
            out = subprocess.run([guest_program(folder), "save"], input=" ".join(f"{at} {value}" for at, value in pairs), capture_output=True,
                                 text=True, check=True).stdout
        kept = list(struct.pack(f"<{stickers.WORDS}I", *stickers.words(worn, small)))
        self.assertEqual(list(map(int, out.split())), kept+[int(zone in small) for zone in stickers.ZONES])

    def test_the_guest_has_the_same_layout(self):
        text = (ROOT/"src/sticker.h").read_text("utf-8")
        for number, zone in enumerate(stickers.ZONES):
            self.assertLess(text.index("ZONE_FRONT"), text.index("ZONES }"))
            layouts = stickers.LAYOUTS.get(zone, ((1, 0),))
            self.assertIn(f"{{{','.join(str(n) for n in [count for count, _ in layouts]+[0]*(2-len(layouts)))}}},"
                          f"{{{','.join(str(n) for n in [first for _, first in layouts]+[0]*(2-len(layouts)))}}}", text)
        self.assertIn(f"STICKER_PLACES={stickers.PLACES}", text)
        self.assertIn(f"STICKER_WORDS={stickers.WORDS}, STICKER_BYTES=4*STICKER_WORDS, STICKER_LAYOUT={stickers.SMALL}", text)
        self.assertIn(f"STICKER_BLACK={stickers.BLACK}, STICKER_MARK={stickers.BARE-1}, STICKER_NONE={stickers.BARE}", text)
        first = re.findall(r"\{(\d+),\{", text.split("sticker_zone[ZONES]={")[1])
        self.assertEqual(list(map(int, first)), list(stickers.SLOTS.values()))
        self.assertIn(f"PANE_WIDE={stickers.WIDE}, PANE_HIGH={stickers.HIGH}", text)


class Page:
    """What src/decal_menu.h does with keys. zones has the number of places in each layout that the car has."""
    def __init__(self, zones, offered):
        self.zones, self.offered = zones, offered
        self.kept, self.zone, self.row, self.black = bytearray(4*stickers.WORDS), 0, 0, 0
        self.go(0)
        if not self.some():
            self.turn(1)

    def layouts(self):
        return self.zones.get(stickers.ZONES[self.zone], [0])

    def some(self):
        return any(self.layouts())

    def layout(self):
        layout = self.kept[stickers.SMALL] >> (self.zone-4) & 1 if self.zone >= 4 else 0
        return layout if self.layouts()[layout] else 1-layout

    def arrange(self, layout):
        if self.zone >= 4:
            self.kept[stickers.SMALL] = self.kept[stickers.SMALL] & ~(1 << self.zone-4) | layout << self.zone-4

    def at(self):
        return stickers.SLOTS[stickers.ZONES[self.zone]]+self.spot

    def go(self, spot):
        self.spot = spot
        self.black = self.kept[self.at()] & 128 if self.kept[self.at()] & 127 not in (0, 127) else self.black

    def turn(self, step):
        while True:
            self.zone = (self.zone+step) % len(stickers.ZONES)
            if self.some():
                break
        self.go(0)

    def keep(self, value):
        self.kept[self.at()] = value
        self.arrange(self.layout())

    def press(self, keys):
        for key, _ in keys:
            step = {check_hub.RIGHT: 1, check_hub.LEFT: -1}.get(key, 0)
            if key in (check_hub.UP, check_hub.DOWN):
                self.row = (self.row+(1 if key == check_hub.DOWN else -1)) % 5
                self.go(self.spot)
            elif step and self.row == 0:
                self.turn(step)
            elif step and self.row == 1 and all(self.layouts()) and len(self.layouts()) > 1:
                self.arrange(1-self.layout())
                self.go(0)
            elif step and self.row == 2:
                self.go((self.spot+step) % self.layouts()[self.layout()])
            elif step and self.row == 3:
                choices = [127, 0] if self.zone == 1 else [0]
                choices += [1+maker for maker in self.offered]
                value = choices[(choices.index(self.kept[self.at()] & 127)+step) % len(choices)]
                self.keep(value | self.black if value not in (0, 127) else value)
            elif step and self.row == 4:
                self.black ^= 128
                if self.kept[self.at()] & 127 not in (0, 127):
                    self.keep(self.kept[self.at()] ^ 128)


class Fake:
    """The disc of a car that has some of the zones, for the menu checker."""
    def __init__(self, zones):
        self.zones = zones

    def makers(self):
        return [None]*9

    def places(self, _):
        there = [1000 if zone in self.zones else 0 for zone in stickers.ZONES[:2]]
        places = [dict(pieces=[]) for _ in range(stickers.PLACES)]
        for zone, layouts in stickers.LAYOUTS.items():
            for (count, first), own in zip(layouts, self.zones.get(zone, [0, 0])):
                for i in range(count if own else 0):
                    places[first+i]["pieces"] = [(0, 0, 8, 1)]
        return there, 2000, places


class Way(unittest.TestCase):
    def test_the_way_over_the_page(self):
        whole = {"windshield": [1], "rear window": [1], "left door": [6], "right door": [6], "left panel": [1, 2], "right panel": [1, 2], "hood": [4, 8]}
        picks = [("hood", True, 7, 8, True), ("rear window", False, 0, 3, False), ("left door", False, 5, 0, True), ("left door", False, 2, 6, True),
                 ("left panel", True, 1, 4, False), ("hood", False, 3, 1, False), ("windshield", False, 0, 7, True), ("hood", False, 3, 8, True),
                 ("right panel", False, 0, 2, True)]
        for zones, offered in ((whole, None), (whole, [0, 3, 8]), ({**whole, "left panel": [0, 2], "hood": [4, 0]}, None),
                               ({zone: whole[zone] for zone in ("rear window", "right door", "right panel")}, [2])):
            labels, page = check_hub.Labels(Fake(zones), 0, offered), Page(zones, list(range(9)) if offered is None else offered)
            for zone, small, spot, maker, black in picks:
                if zone not in zones:
                    continue
                keys = labels.turn(zone)+labels.arrange(small)
                keys += labels.place(spot % zones[zone][labels.layout(zone)])+labels.pick(maker if offered is None else offered[maker % len(offered)], black)
                page.press(keys)
                self.assertEqual((labels.zone, labels.spot, labels.row, labels.black), (stickers.ZONES[page.zone], page.spot, page.row, page.black))
                self.assertEqual(struct.pack(f"<{stickers.WORDS}I", *labels.words()), bytes(page.kept))


if __name__ == "__main__":
    unittest.main()
