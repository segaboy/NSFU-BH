# SPDX-License-Identifier: Apache-2.0
"""The covers of the magazines: the screens and tables of the PC game that they come from, the camera, and the picture and mask for the guest."""
from dataclasses import replace
from math import atan2, degrees, pi
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"scripts"), str(ROOT/"tests")]
import covers
import demo_covers
import demo_papers
import papers
import pcgame
import screens

WIDE = 2*degrees(atan2(320, 400))  # The angle of the guest's own lens.
SIDE = demo_covers.WIDE            # Of a page of the made-up covers.


def pose(turn=0, tilt=90, away=8, move=(0, 0, 0), angle=WIDE, lean=0, target=(0, 0, 0)):
    return turn, tilt, away, *move, angle, lean, *target


def plain(red, green, blue, alpha=255, size=(8, 8)):
    return Image.new("RGBA", size, (red, green, blue, alpha))


class Camera(unittest.TestCase):
    def test_the_sides_of_a_car(self):
        """Level with the wheels, eight metres away: to the right of the car, behind it, in front of it and above it."""
        high = 240-400*covers.GROUND/8     # The road of the game is a bit below the wheels.
        for turn, nose, left in ((0, (370, high), (320, high*8/9+240/9)), (90, (320, high*8/9+240/9), (270, high)), (270, (320, None), (370, high))):
            with self.subTest(turn=turn):
                rows = covers.camera(pose(turn))
                for place, wanted in (((1, 0, 0), nose), ((0, 1, 0), left)):
                    x, y, _ = covers.spot(rows, *place)
                    self.assertAlmostEqual(x, wanted[0], 4)
                    if wanted[1]:
                        self.assertAlmostEqual(y, wanted[1], 4)
                x, y, ahead = covers.spot(rows, 0, 0, 1)
                self.assertAlmostEqual(x, 320, 4)
                self.assertAlmostEqual(y, 240-400*1.02/8, 4)
                self.assertAlmostEqual(ahead, 8, 4)
        rows = covers.camera(pose(tilt=150))    # The camera goes up with the tilt.
        self.assertLess(covers.spot(rows, 0, 1, 0)[1], covers.spot(rows, 0, -1, 0)[1])
        self.assertLess(covers.spot(rows, 0, 0, 1)[2], covers.spot(rows, 0, 0, 0)[2])

    def test_zoom_and_lean(self):
        near, far = (covers.camera(pose(angle=angle)) for angle in (WIDE, 2*degrees(atan2(160, 400))))
        self.assertAlmostEqual(covers.spot(far, 1, 0, 0)[0]-320, 2*(covers.spot(near, 1, 0, 0)[0]-320), 4)
        rows = covers.camera(pose(lean=10))
        (ax, ay, _), (bx, by, _) = covers.spot(rows, -1, 0, 0), covers.spot(rows, 1, 0, 0)
        self.assertAlmostEqual(abs(degrees(atan2(by-ay, bx-ax))), 10, 4)

    def test_a_target_and_a_move(self):
        """The camera looks at its target wherever it is, and a move takes it along."""
        rows = covers.camera(pose(30, 100, 7, target=(.4, -.2, .6)))
        x, y, _ = covers.spot(rows, .4, -.2, .6-covers.GROUND)
        self.assertAlmostEqual(x, 320, 4)
        self.assertAlmostEqual(y, 240, 4)
        self.assertAlmostEqual(covers.spot(covers.camera(pose(move=(0, 0, 1))), 0, 0, 0)[2], 9, 4)

    def test_what_the_guest_sees(self):
        """It has a nearest and a farthest row. With a car of another size there, a camera that is too near or too far away sees the same."""
        def ratio(rows):                # The depth of a corner of the car, and the one of all others.
            return np.linalg.norm(rows[2][:3])
        for away, size in ((8.8, 1), (4.4, None), (60, None)):
            with self.subTest(away=away):
                rows = covers.camera(pose(20, 95, away))
                depths = [covers.spot(rows, x, y, z)[2] for x in covers.BOX[0] for y in covers.BOX[1] for z in covers.BOX[2]]
                self.assertGreaterEqual(min(depths), covers.NEAR-1e-9)
                self.assertLessEqual(max(depths), covers.FAR)
                if size:
                    self.assertAlmostEqual(ratio(rows), size, 6)
                else:
                    self.assertAlmostEqual(min(depths), covers.NEAR, 6)
                    self.assertEqual(ratio(rows) > 1, away < 8)
                # A point in the middle of the car, seen from there without any limits.
                turn, tilt = np.radians((20, 95))
                eye = away*np.array([-np.sin(tilt)*np.sin(turn), -np.sin(tilt)*np.cos(turn), -np.cos(tilt)])
                ahead = -eye/away
                right = np.cross(ahead, (0, 0, 1))/np.sin(tilt)
                for place in (2, .5, .4), (-2, -.5, 1.2):
                    way = np.array(place)+(0, 0, covers.GROUND)-eye
                    wanted = 320+400*(right @ way)/(ahead @ way), 240-400*(np.cross(right, ahead) @ way)/(ahead @ way)
                    np.testing.assert_allclose(covers.spot(rows, *place)[:2], wanted, atol=1e-6)
        for bad in (pose(away=1), pose(90, away=2.7), pose(angle=0), pose(angle=170), pose(tilt=float("nan")), pose(tilt=180), pose(away=float("inf"))):
            with self.subTest(pose=bad):
                self.assertIsNone(covers.camera(bad))

    def test_the_light_turns_with_the_camera(self):
        found = [covers.light(covers.camera(pose(turn))) for turn in (0, 90, 180, 270)]
        self.assertEqual([(b-a) % 128 for a, b in zip(found, found[1:])], [96]*3)


class Screens(unittest.TestCase):
    thing = staticmethod(demo_covers.thing)

    def test_from_a_file(self):
        """The objects of a screen come back from a file as they were, also from a packed one."""
        things, files = [*demo_covers.objects()[1]], ["C:\\menu\\SOLID.tga", "BLANK.tga"]
        raw = pcgame.screen("DummyMagazine.fng", things, files)
        self.assertEqual(screens.parse(raw), ("DummyMagazine.fng", things))
        other = pcgame.chunk(0x30203, pcgame.screen("Other.fng", things[:1], files))
        for name, box in {"plain": pcgame.chunk(0x30203, raw), "packed": pcgame.chunk(0x30210, bytes(4)+pcgame.squeezed(raw)),
                          "in another one": pcgame.chunk(0x30203, pcgame.chunk(0x30210, bytes(4)+pcgame.squeezed(raw)))}.items():
            with self.subTest(name=name):
                self.assertEqual(screens.find(other+box, ("dummymagazine.FNG", "Missing.fng")), {"dummymagazine.FNG": things})
        for cut in (raw[:-1], b"FEnX"+raw[4:], raw[:8]):
            with self.assertRaises(ValueError):
                screens.parse(cut)

    def test_a_group_moves_what_is_in_it(self):
        """It scales, turns and tints, and the first script of an object says where it stands in the end."""
        half = 2**.5/2
        script = {screens.INIT: (10, screens.key("next"), [(0, screens.PLACE, 12, [(0, struct.pack("<3f", 10, 0, 0)), (5, struct.pack("<3f", 0, 7, 0)),
                                                                                  (10, struct.pack("<3f", 0, 20, 0)), (99, struct.pack("<3f", 0, 500, 0))])]),
                  screens.key("next"): (0, 0, [(6, screens.COLOUR, 16, [(0, struct.pack("<4i", 255, 0, 128, 255))])])}
        things = [self.thing("group", screens.GROUP, 7, place=(100, 0, 3), size=(2, 1), turn=(0, 0, half, half), colour=(255, 255, 255, 51)),
                  self.thing("inside", screens.PICTURE, 8, "INK", (0, 0, 1), (30, 40), 7, scripts=script)]
        layer, = screens.layers(things)
        # The group is twice as wide and then turned by 90 degrees, so what was right is below.
        np.testing.assert_allclose(layer.place, (100-20, 20), atol=1e-4)
        np.testing.assert_allclose([layer.across, layer.down], [(0, 60), (-40, 0)], atol=1e-4)
        np.testing.assert_allclose(layer.colours, [(128/255, 0, 1, .2)]*4, atol=1e-6)
        for change in dict(flags=screens.HIDDEN), dict(parent=9):
            broken = [replace(things[0], **change), things[1]]
            if "flags" in change:
                self.assertEqual(screens.layers(broken), [])
            else:
                with self.assertRaisesRegex(ValueError, "lost its group"):
                    screens.layers(broken)
        with self.assertRaisesRegex(ValueError, "in itself"):
            screens.layers([replace(things[0], parent=7), things[1]])

    def test_the_order_and_the_pictures(self):
        """The farthest one comes first, and of two in one place the later one."""
        things = [self.thing("a", screens.PICTURE, 1, "A", (0, 0, 5)), self.thing("b", screens.PICTURE, 2, "B", (0, 0, 5)), self.thing("c", screens.PICTURE, 3, "C", (0, 0, 9)),
                  self.thing("text", 2, 4), self.thing("empty", screens.PICTURE, 5), self.thing("clear", screens.PICTURE, 6, "D", colour=(255, 255, 255, 0))]
        self.assertEqual([layer.name for layer in screens.layers(things)], ["c", "b", "a"])
        self.assertEqual([(layer.name, layer.texture) for layer in screens.layers(things, dict(A=77, EMPTY=78, C=None))], [("b", screens.key("B")), ("a", 77), ("empty", 78)])
        self.assertEqual([layer.name for layer in screens.layers(things, hidden=("a", "c"))], ["b"])

    def test_painting(self):
        """Part of a texture, turned, with a colour for each corner."""
        texture = plain(255, 255, 255, size=(20, 10))
        texture.paste((255, 0, 0, 255), (10, 0, 20, 10))
        image = screens.canvas((0, 0, 0, 255))
        # Its red half goes to a square of 40 by 40 whose upper side is on the right.
        screens.paint(image, screens.Layer("", 1, (-300, -220), (0, 40), (-40, 0), ((1, 1, 1, 1),)*4, (.25, 0, 1, 1)), texture)
        small = np.asarray(screens.small(image).convert("RGB")).astype(int)
        self.assertEqual((small.sum(2) > 0).sum(), 1600)
        self.assertEqual([small[4, 20].tolist(), small[36, 20].tolist()], [[255, 255, 255], [255, 0, 0]])
        corners = (1, 0, 0, 1), (0, 1, 0, 1), (0, 0, 1, 1), (1, 1, 1, 0)
        image = screens.canvas((0, 0, 0, 255))
        screens.paint(image, screens.Layer("", 1, (0, 0), (100, 0), (0, 100), corners), plain(255, 255, 255, size=(64, 64)))
        small = np.asarray(screens.small(image).convert("RGB")).astype(int)
        for (x, y), wanted in {(272, 192): (255, 0, 0), (367, 192): (0, 255, 0), (367, 287): (0, 0, 255), (272, 287): (0, 0, 0)}.items():
            np.testing.assert_allclose(small[y, x], wanted, atol=16)
        # Nothing happens outside, or without an area.
        before = image.tobytes()
        for place, across in (((900, 0), (10, 0)), ((0, 0), (0, 0))):
            screens.paint(image, screens.Layer("", 1, place, across, (0, 10), ((1, 1, 1, 1),)*4), texture)
        self.assertEqual(image.tobytes(), before)


class Files(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.data = Path(folder.name)/"data"
        pcgame.write_papers(cls.data, demo_papers.read())
        cls.made = pcgame.write_covers(cls.data)

    def test_from_the_game(self):
        """The made-up covers go through files like those of the PC game and come back the same."""
        found = covers.read(self.data)
        self.assertEqual((found.back, found.front), (self.made.back, self.made.front))
        for look, made in zip(found.looks, self.made.looks, strict=True):
            self.assertEqual((look.head, look.model, look.back), (made.head, made.model, made.back))
            np.testing.assert_allclose(look.pose, made.pose, rtol=1e-6)
            for key in filter(None, (look.head, look.model, look.back)):
                np.testing.assert_array_equal(np.asarray(found.texture(key)), self.made.texture(key))
        self.assertIsNone(found.texture(screens.key("unknown")))

    def test_a_package_gets_them(self):
        """papers.py makes a picture for each one, and a package without covers when it cannot read them."""
        with TemporaryDirectory() as folder:
            root, bare = Path(folder)/"package", Path(folder)/"bare"
            for path in root, bare:
                path.mkdir()
                (path/"nsfu.images.json").write_text("{}")
            found, said = papers.write(root, self.data, Path(folder)/"pictures")
            self.assertEqual((said, len(list((Path(folder)/"pictures").glob("cover-*.png")))), (dict(covers=papers.ISSUES, objects_without_a_texture=[]), papers.ISSUES))
            base = papers.digest(b"{}")
            loaded = papers.load(root, base)
            self.assertEqual({**loaded, "covers": 0}, {**found, "covers": 0})
            self.assertTrue(all((root/papers.FOLDER/f"{row['sha256']}.bin").stat().st_size == covers.BYTES for row in loaded["covers"]))
            for name, change in {covers.TEXTURES: None, "Global/GLOBALB.BUN": lambda raw: raw.replace(struct.pack("<I", covers.TABLES), struct.pack("<I", 1), 1)}.items():
                path = self.data/name
                raw = path.read_bytes()
                try:
                    path.write_bytes(change(raw)) if change else path.unlink()
                    found, said = papers.write(bare, self.data)
                finally:
                    path.write_bytes(raw)
                self.assertEqual((said["covers"], bool(said["why"])), (0, True))
                self.assertEqual(papers.load(bare, base)["covers"], [None]*papers.ISSUES)
                (bare/papers.FOLDER/"index.json").unlink()
                (bare/papers.FOLDER).rmdir()

    def test_the_tables(self):
        with self.assertRaisesRegex(ValueError, "no covers"):
            covers.tables(pcgame.chunk(1, b""))
        raw = pcgame.cover_tables([1], [2], [3], [pose()], [[[0], [], [], [0], [0]]], [[0]])
        with self.assertRaisesRegex(ValueError, "another layout"):
            covers.tables(raw[:8]+struct.pack("<I", 9)+raw[12:])


class Choice(unittest.TestCase):
    def looks(self, *args):
        return covers.looks(covers.tables(pcgame.cover_tables(*args)))

    def test_every_magazine_looks_different(self):
        """All may have the same things. While some of these are left, nobody gets one that another magazine has."""
        poses = [pose(turn) for turn in range(0, 300, 12)]
        lists = [[*range(10)], [0], [0, -1], [*range(12)], [*range(16)]]
        found = self.looks([*range(100, 110)], [200], [*range(300, 312)], poses, [lists, [lists[0], [0], [-1], [*range(12, 0, -1)][:5], [3]]], [[0]]*12+[[1]]+[[0, 1]]*10)
        self.assertEqual(len(found), covers.ISSUES)
        first = found[:10]
        self.assertEqual((len({look.head for look in first}), len({look.back for look in first}), len({look.pose for look in first})), (10, 10, 10))
        self.assertIsNone(found[12].model)
        self.assertEqual(found, self.looks([*range(100, 110)], [200], [*range(300, 312)], poses, [lists, [lists[0], [0], [-1], [*range(12, 0, -1)][:5], [3]]],
                                           [[0]]*12+[[1]]+[[0, 1]]*10))

    def test_a_list_that_says_it_is_empty(self):
        """The game takes its first entry."""
        row = pcgame.cover_tables([7, 8], [], [9], [pose()], [[[1], [], [], [0], [0]]], [[0]])
        at = row.index(struct.pack("<5i", 1, 0, 0, 1, 1))
        found = covers.looks(covers.tables(row[:at]+struct.pack("<5i", 0, 0, 0, 0, 0)+row[at+20:]))
        self.assertEqual((found[0].head, found[0].model, found[0].back), (8, None, 9))
        self.assertEqual(found[1:], [None]*(covers.ISSUES-1))

    def test_what_nobody_can_show(self):
        """A camera that the guest cannot have is left out, and a magazine for which none is left has no cover."""
        good, bad = pose(20), pose(away=1)
        found = self.looks([7], [], [9], [bad, good], [[[0], [], [], [0], [0, 1]], [[0], [], [], [0], [0]]], [[0], [1], [5], [5, 0]])
        self.assertEqual([look and round(look.pose[0]) for look in found[:4]], [20, None, None, 20])


class Pictures(unittest.TestCase):
    INKS = dict(BACK=(200, 100, 40), HEAD=(20, 220, 60), SOLID=(255, 255, 255))

    def design(self, **alpha):
        """The screens of the made-up covers, but each texture has one ink."""
        textures = {screens.key(name): plain(*ink, alpha.get(name, 255)) for name, ink in self.INKS.items()}
        look = covers.Look(screens.key("HEAD"), None, screens.key("BACK"), pose(20, 95, 8.8, target=(0, 0, .6)))
        back, front = demo_covers.objects()
        # The head only has the uppermost quarter of the page.
        front = [demo_covers.thing(row.name, row.kind, row.number, "BLANK", (0, -180, 60), (SIDE, 120)) if row.name == "MagazineFront" else row for row in front]
        return covers.Design(back, front, textures.get, [look]+[None]*(covers.ISSUES-1))

    def test_a_cover_and_its_mask(self):
        design = self.design()
        (cover, *others), lost = covers.press(design)
        self.assertEqual((others, lost), ([None]*(covers.ISSUES-1), []))
        raw = np.frombuffer(cover["raw"], "<u2")
        self.assertEqual(2*len(raw), covers.BYTES)
        picture, mask = raw[:640*480].reshape(480, 640), raw[640*480:].reshape(covers.MASK, covers.MASK)

        def ink(x, y):
            v = int(picture[y, x])
            return (v >> 11)*255/31, (v >> 5 & 63)*255/63, (v & 31)*255/31

        def hides(x, y):
            return bool(mask[y*covers.MASK//480, x*covers.MASK//640])
        self.assertEqual(set(np.unique(mask)), {0, 0x8000})
        np.testing.assert_allclose(ink(320, 200), self.INKS["BACK"], atol=9)
        np.testing.assert_allclose(ink(320, 60), self.INKS["HEAD"], atol=9)
        np.testing.assert_allclose(ink(50, 200), (0, 0, 0), atol=1)
        # The head and the sides hide the car, which a script has brought there. The page and the shade at its fold do not.
        self.assertEqual([hides(*spot) for spot in ((320, 60), (50, 200), (600, 200), (320, 200), (110, 200), (320, 130))], [True, True, True, False, False, False])
        x, y, _ = map(int, covers.spot(covers.camera(design.looks[0].pose), 0, 0, 0))
        self.assertLess(ink(x, y)[0], 120)                      # The shadow below the car.
        self.assertEqual(cover["light"], covers.light(covers.camera(design.looks[0].pose)))

    def test_the_corner_for_the_keys(self):
        """No car is behind them, and even a white page is dark there."""
        left, top, right, bottom = covers.CORNER
        page = [demo_covers.thing("MagazineBack", screens.PICTURE, 1, "BLANK", (0, 0, 0), screens.SIZE)]
        design = covers.Design(page, [], lambda key: plain(255, 255, 255), [])
        look = covers.Look(1, None, 2, pose())
        picture, alpha, _ = covers.compose(design, look, covers.camera(look.pose))
        grey, mask = np.asarray(picture.convert("L")), np.frombuffer(covers.masked(alpha), "<u2").reshape(covers.MASK, covers.MASK)
        self.assertLess(grey[top+8:bottom-8, left+8:right-8].max(), 80)
        self.assertGreater(grey[top-20, left], 250)
        self.assertTrue(mask[top*512//480+1:bottom*512//480-1, left*512//640+1:right*512//640-1].all())
        self.assertEqual(int((mask > 0).sum()), (round(bottom*512/480)-round(top*512/480))*(round(right*.8)-round(left*.8)))

    def test_thin_things_do_not_hide_the_car(self):
        for alpha, hidden in ((covers.SOLID-20, False), (covers.SOLID+10, True)):
            (cover, *_), _ = covers.press(self.design(HEAD=alpha))
            mask = np.frombuffer(cover["raw"], "<u2")[640*480:].reshape(covers.MASK, covers.MASK)
            self.assertEqual(bool(mask[60, 256]), hidden)

    def test_a_texture_that_is_missing(self):
        design = self.design()
        solid = screens.key("SOLID")
        found, lost = covers.press(replace(design, texture=lambda key: None if key == solid else design.texture(key)))
        self.assertTrue(found[0])
        self.assertEqual(lost, ["behind", "fold", "left_side", "right_side"])

    def test_what_the_guest_cannot_hold(self):
        good = dict(sha256="", turn=[0]*12, light=5)
        covers.check([good]+[None]*22)
        for rows in ([good], [dict(good, turn=[0]*11)]+[None]*22, [dict(good, turn=[40000]*12)]+[None]*22, [dict(good, light=128)]+[None]*22):
            with self.assertRaises(ValueError):
                covers.check(rows)


class Demo(unittest.TestCase):
    def test_every_magazine_has_one(self):
        """Each made-up cover has a camera that the guest can have, and the car is on its page."""
        looks = demo_covers.looks()
        self.assertEqual((len(looks), len({look.back for look in looks}), len({look.head for look in looks})), (papers.ISSUES,)*3)
        names = {screens.key(name) for name in demo_covers.pictures()}
        for number, look in enumerate(looks, 1):
            with self.subTest(number=number):
                self.assertTrue({look.head, look.back, look.model or look.head} <= names)
                rows = covers.camera(look.pose)
                spots = np.array([covers.spot(rows, x, y, z)[:2] for x in (-2.1, 2.1) for y in (-.85, .85) for z in (.1, 1.2)])
                self.assertTrue((abs(spots[:, 0]-320) < SIDE/2+8).all() and (abs(spots[:, 1]-240) < 240).all(), spots.round())


if __name__ == "__main__":
    unittest.main()
