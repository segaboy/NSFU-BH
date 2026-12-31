# SPDX-License-Identifier: Apache-2.0
"""The converter for the rivals and the traffic of the PC game, with made-up cars in files like the game's."""
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"scripts"), str(ROOT/"tests")]
import car_art as art
import cast
import demo_car
import demo_cast
import kits
import mesh
import pcgame
import presets
import rivals

CAR, key = pcgame.CAR, art.key
RED, LIME, NAVY = (210, 30, 40), (120, 230, 20), (20, 30, 90)


def cross(u, v):
    return u[..., 0]*v[..., 1]-u[..., 1]*v[..., 0]


def heights(xyz, faces, places):
    """How high a surface is above places on the ground."""
    a, b, c = np.moveaxis(xyz[faces][None], 2, 0)
    p = np.array(places, float)[:, None]
    whole = cross(b-a, c-a)
    whole[abs(whole) < 1e-9] = np.nan
    s, t = cross(p-a[..., :2], (c-a)[..., :2])/whole, cross((b-a)[..., :2], p-a[..., :2])/whole
    z = a[..., 2]+s*(b-a)[..., 2]+t*(c-a)[..., 2]
    return np.where((s >= -1e-9) & (t >= -1e-9) & (s+t <= 1+1e-9), z, -np.inf).max(1)


def wheels(axles, side, radius):
    return [(x, y, radius, .2) for x in axles for y in (side, -side)]


def whole(name):
    """A car with its bumpers and its hood, but without mirrors and wheels, and what shell() needs to know of those."""
    car = demo_car.Car(name)
    return car, demo_car.join(car.body(), car.bumper(1, 1), car.bumper(-1, 1), car.skirts(0), car.hood(0)), wheels(car.axles, .94*car.b, demo_car.RADIUS)


class Shells(unittest.TestCase):
    """The few triangles that stand for another car."""
    def verify(self, model):
        self.assertTrue(len(model.xyz) <= rivals.POINTS and len(model.faces) <= rivals.FACES)
        np.testing.assert_array_equal(np.unique(model.faces), np.arange(len(model.xyz)))
        self.assertTrue(mesh._cross(np.rint(100*model.xyz)[model.faces]).any(1).all(), "a triangle without an area")
        self.assertEqual(model.xyz[:, 2].min(), 0)
        # Everything but a wing is the same on both sides.
        left, right = (np.array(sorted(map(tuple, (model.xyz*[1, side, 1]).round(6)+0.))) for side in (1, -1))
        np.testing.assert_allclose(left, right)

    def follows(self, model, body, most, high=.02):
        self.verify(model)
        places = [(x, y) for x in np.linspace(body.xyz[:, 0].min()+.1, body.xyz[:, 0].max()-.12, 40) for y in (0, .3, .5)]
        away = abs(heights(model.xyz, model.faces, places)-heights(body.xyz, body.faces, places))
        self.assertLess(away.mean(), .03)
        self.assertLess(away.max(), most)
        for axis, allowed in enumerate((.06, .03, high)):
            self.assertAlmostEqual(model.xyz[:, axis].max(), body.xyz[:, axis].max(), delta=allowed)
        self.assertAlmostEqual(model.xyz[:, 0].min(), body.xyz[:, 0].min(), delta=.06)

    def test_a_shell_follows_its_car(self):
        for name in ("COUPE", "HATCH"):
            with self.subTest(name):
                _, body, places = whole(name)
                self.follows(rivals.shell(body, places), body, .15)
        for name in demo_cast.VEHICLES:
            with self.subTest(name):
                body, frame = demo_cast.vehicle(name)
                # The sign on the roof of a taxi is only in its pictures.
                self.follows(rivals.shell(body, wheels(frame.axles, .94*frame.b, frame.radius)), body, .3, .12 if name == "TAXI" else .02)

    def test_a_box_has_no_empty_triangles(self):
        body = demo_car.box((-2.6, -.95, .35), (2.1, .95, 2.05), art.PAINT)
        self.follows(rivals.shell(body, wheels((-1.6, 1.3), .93, .36)), body, .02)

    def test_a_wing_stands_on_the_boot(self):
        car, body, places = whole("COUPE")
        plain, high = rivals.shell(body, places), car.deck+.3
        model = rivals.shell(body, places, ((car.tail, -.7, high-.1), (car.tail+.6, .7, high)))
        self.verify(model)
        blade = model.xyz[np.unique(model.faces[[chart == "wing" for chart in model.chart]])]
        self.assertEqual(len(model.xyz)-len(plain.xyz), len(blade))
        np.testing.assert_allclose((blade[:, 0].min(), blade[:, 0].max(), abs(blade[:, 1]).max(), blade[:, 2].max()), (car.tail, car.tail+.3, .7, high), atol=1e-6)
        self.assertLess(blade[:, 2].min(), heights(plain.xyz, plain.faces, [(car.tail+.15, 0)])[0])

    def test_ends_and_slits_are_no_gaps(self):
        """A nose that is round from above, the thin lip of a bumper before it, and the slit behind the cab of a pickup."""
        def box(*corners):
            return demo_car.box(*corners, art.PAINT)
        cabin, places = box((-2.2, -.9, .3), (2., .9, 1.3)), wheels((-1.4, 1.4), .85, .3)
        plain = rivals.shell(cabin, places)
        for name, body, nose in (("round", demo_car.join(cabin, box((2., -.45, .3), (2.13, .45, 1.))), 2.13),
                                 ("lip", demo_car.join(cabin, box((2., -.8, .3), (2.1, .8, .36))), 2.1),
                                 ("slit", demo_car.join(box((-2.2, -.9, .3), (.2, .9, 1.3)), box((.27, -.9, .3), (2., .9, 1.3))), 2.)):
            with self.subTest(name):
                model = rivals.shell(body, places)
                self.verify(model)
                self.assertAlmostEqual(model.xyz[:, 0].max(), nose, delta=.06)
                np.testing.assert_allclose(abs(model.xyz).max(0)[1:], abs(plain.xyz).max(0)[1:], atol=.03)

    def test_what_is_no_car_is_refused(self):
        half = demo_car.box((-2.2, -.9, .3), (-.8, .9, 1.2), art.PAINT)
        apart = demo_car.join(half, mesh.Surface(half.xyz+[3, 0, 0], half.faces, half.mat, half.uv, half.normals))
        with self.assertRaisesRegex(ValueError, "a gap in its side"):
            rivals.shell(apart, wheels((-1.4, 1.4), .8, .3))
        with self.assertRaisesRegex(ValueError, "outside of its limits"):
            rivals.shell(demo_car.box((-5, -.9, .3), (2, .9, 1.2), art.PAINT), wheels((-1.4, 1.4), .8, .3))


class Colours(unittest.TestCase):
    def test_vinyls_cover_each_other(self):
        """The shares of a picture take three colours. A mask covers all from the middle of its range on."""
        def flat(*rgb):
            return np.full((2, 2, len(rgb)), rgb, np.uint8)
        paint, shares, plain = np.tile((100., 60., 20.), (2, 2, 1)), flat(255, 0, 0, 255), flat(9, 99, 199, 255)
        shares[1] = 0, 51, 0, 255
        inks = np.array([(200, 10, 0), (0, 250, 100), (0, 0, 0)], float)
        found = rivals.layered(paint, [(shares, flat(0, 0, 128, 0), inks)])
        np.testing.assert_allclose(found[0], [(200, 10, 0)]*2)
        np.testing.assert_allclose(found[1], [(0, 50, 20)]*2)
        found = rivals.layered(paint, [(shares, flat(0, 0, 255, 0), inks), (plain, flat(255, 255, 64, 255), None)])
        np.testing.assert_allclose(found[0], [(104.5, 54.5, 99.5)]*2)
        with self.assertRaisesRegex(ValueError, "another size"):
            rivals.layered(paint, [(shares[:1], shares[:1], inks)])

    def test_marks_can_be_seen_on_the_map(self):
        self.assertEqual([rivals.bright(colour) for colour in (NAVY, (0, 0, 0), (250, 125, 0))], [[80, 90, 150], [60]*3, [235, 118, 0]])


class Cars(unittest.TestCase):
    """From the files of the game to the package and back."""
    @classmethod
    def setUpClass(cls):
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.car, cls.data, cls.root = pcgame.package(folder.name)
        cls.rows = rivals.write(cls.root, cls.data, 3)
        cls.found = {row["name"]: rivals.unpack(row["raw"]) for row in cls.rows}

    def share(self, name, chart, colour):
        """How much of a picture on the page of a car has the tone of a colour."""
        (x, y, width, height), _, _ = rivals.CHARTS[chart]
        page = self.found[name]["page"][y:y+height, x:x+width].ravel()
        rgb = np.stack([page >> bit & 31 for bit in (10, 5, 0)], 1).astype(float)
        size = np.linalg.norm(rgb, axis=1)
        return float((rgb @ colour > .985*size*np.linalg.norm(colour))[size > 3].sum()/len(rgb))

    def test_the_game_says_who_drives_what(self):
        found = presets.presets(art.source(self.data, rivals.FRONT))
        self.assertEqual([preset.name for preset in found.values()], ["Anvil_Coupe_1", "BIRCH_COUPE_2", "CEDAR_3", "NOBODY"])
        anvil = found[key("ANVIL_COUPE_1")]
        self.assertEqual((anvil.car, anvil.parts[30], anvil.parts[116]), (CAR, key("RED_PAINT"), key("GLOW")))
        self.assertNotIn(presets.HOOD_DECAL, anvil.parts)
        self.assertEqual(rivals.traffic(art.source(self.data, kits.GLOBAL)), {"VAN": (30., [1, 2, 3])})
        with self.assertRaisesRegex(ValueError, "no cars of rivals"):
            presets.presets(pcgame.chunk(0x30221, bytes(presets.PRESET)))

    def test_the_package_has_them_all(self):
        """The one whose paint nobody has is missing. The career knows a rival by the key of his car."""
        index = cast.load(self.root, kits.digest(b"{}"))
        self.assertEqual([(row["name"], row["key"], row["car"]) for row in index["rivals"]],
                         [(name, key(name.upper()), CAR) for name in ("Anvil_Coupe_1", "BIRCH_COUPE_2", "CEDAR_3")])
        self.assertEqual([(row["name"], row["weight"]) for row in index["traffic"]], [("VAN 1", 10), ("VAN 2", 10), ("VAN 3", 10)])
        for row, made in zip(index["rivals"]+index["traffic"], self.rows, strict=True):
            self.assertEqual((self.root/cast.FOLDER/f"{row['sha256']}.bin").read_bytes(), made["raw"])

    def test_they_have_the_size_of_their_cars(self):
        car, reach = self.car, {name: abs(shape["xyz"]).max(0) for name, shape in self.found.items()}
        for name, shape in self.found.items():
            self.assertTrue(len(shape["xyz"]) <= rivals.POINTS and len(shape["faces"]) <= rivals.FACES, name)
            self.assertTrue(((shape["uv"] > 0) & (shape["uv"] < 1)).all(), name)
        np.testing.assert_allclose(reach["CEDAR_3"], (car.nose, .98*car.b, car.h), atol=.05)
        np.testing.assert_allclose(reach["VAN 1"], (2.6, .95, 2.05), atol=.02)
        # Of these two, the second one has a wide body. It stands out over the wheels, and those stand further out as well.
        plain, wide = (abs(self.found[name]["xyz"][:, 1])[abs(self.found[name]["xyz"][:, 0]-car.axles[1]) < .3].max() for name in ("CEDAR_3", "BIRCH_COUPE_2"))
        self.assertGreater(wide, plain+.05)
        # Only the first one has a wing.
        self.assertGreater(len(self.found["Anvil_Coupe_1"]["xyz"]), len(self.found["CEDAR_3"]["xyz"]))

    def test_they_wear_what_their_drivers_chose(self):
        for name, chart, colour, low, high in (
                ("CEDAR_3", "top", LIME, .5, 1), ("CEDAR_3", "side", NAVY, 0, .02), ("BIRCH_COUPE_2", "top", NAVY, .3, 1),
                ("BIRCH_COUPE_2", "side", LIME, 0, .02), ("Anvil_Coupe_1", "side", LIME, .06, .4), ("Anvil_Coupe_1", "side", RED, .1, .5),
                ("Anvil_Coupe_1", "rear", LIME, .2, .5), ("Anvil_Coupe_1", "slope", LIME, .1, .4), ("VAN 3", "top", (255, 204, 26), .5, 1), ("VAN 1", "top", (1, 1, 1), .5, 1)):
            with self.subTest(name=name, chart=chart, colour=colour):
                share = self.share(name, chart, colour)
                self.assertTrue(low <= share <= high, share)
        self.assertEqual([self.found[name]["neon"] for name in self.found], [0x00ff80, 0, 0, 0, 0, 0])
        self.assertEqual([row["mark"] for row in self.rows], [rivals.bright(RED), [80, 90, 150], rivals.bright(LIME), [235]*3, [118]*3, [235, 188, 23]])

    def test_no_car_has_a_hole(self):
        """The board shows the street where a pixel of a car is black."""
        for name, car in self.found.items():
            self.assertTrue((car["page"] & 0x7fff).all(), name)

    def test_smoke_colours_the_windows(self):
        (x, y, width, height), _, _ = rivals.CHARTS["slope"]
        panes = {}
        for name in ("Anvil_Coupe_1", "CEDAR_3"):
            page = self.found[name]["page"][y+height//4:y+height//2, x+width//3:x+2*width//3]
            panes[name] = np.array([(page >> bit & 31).mean() for bit in (10, 5, 0)])
        self.assertGreater(panes["Anvil_Coupe_1"][1], 1.5*max(panes["Anvil_Coupe_1"][[0, 2]]))
        self.assertGreater(panes["CEDAR_3"][2], panes["CEDAR_3"][1])

    def test_their_lamps_are_lit(self):
        """White at the front and red at the back, one on each side of the car and none in its middle."""
        for chart, lit in (("front", lambda r, g, b: (r > 27) & (g > 27) & (b > 25)), ("rear", lambda r, g, b: (r > 27) & (g < 21) & (b < 16))):
            (x, y, width, height), _, _ = rivals.CHARTS[chart]
            for name in ("Anvil_Coupe_1", "CEDAR_3"):
                page = self.found[name]["page"][y:y+height, x:x+width]
                shown = lit(*(page >> bit & 31 for bit in (10, 5, 0)))
                sides = [shown[:, a*width//3:(a+1)*width//3].sum() for a in range(3)]
                with self.subTest(name=name, chart=chart):
                    self.assertGreater(min(sides[0], sides[2]), 20)
                    self.assertEqual(sides[1], 0)

    def test_the_same_cars_come_out_of_the_cache(self):
        library = self.root.parent/"art-cache"
        with mock.patch.object(rivals, "shell", side_effect=AssertionError("made again")):
            self.assertEqual(rivals.job(self.data, library, "VAN"), self.rows[3:])

    def test_a_car_that_cannot_be_made_is_left_out(self):
        with TemporaryDirectory() as cache, mock.patch.object(rivals, "shell", side_effect=ValueError("a car with a gap in its side")):
            rows = rivals.job(self.data, Path(cache), "VAN")
        self.assertEqual(rows, [dict(car="VAN", name=f"VAN {i}", weight=10, left_out="a car with a gap in its side") for i in (1, 2, 3)])

    def test_other_data_is_refused(self):
        with self.assertRaisesRegex(ValueError, "other cars already"):
            rivals.write(self.root, self.data)
        with TemporaryDirectory() as folder, self.assertRaisesRegex(ValueError, "game data"):
            rivals.write(pcgame.another(self.root, folder), self.data)
        with self.assertRaisesRegex(ValueError, "another package"):
            cast.load(self.root, "0"*64)

    def test_a_sheet_shows_each_of_them(self):
        picture = rivals.sheet(self.rows, 2)
        self.assertEqual(picture.shape, (3*150, 2*480, 3))
        self.assertEqual(picture[0, 0].tolist(), self.rows[0]["mark"])
        self.assertGreater((picture[:150, 60:240] != picture[-1, -1]).any(2).mean(), .1)


class Lists(unittest.TestCase):
    """The folder of a package and the list on the disc."""
    @staticmethod
    def rows(count, **more):
        return [dict(car="COUPE", key=i, mark=[i, 20, 30], raw=bytes([i])*cast.BYTES, **more) for i in range(count)]

    def test_the_list_of_the_disc(self):
        rows = dict(rivals=[dict(car="HATCH", mark=[1, 2, 3], sha256="a"), dict(car="VAN", mark=[4, 5, 6], sha256="b")],
                    traffic=[dict(car="VAN", mark=[7, 8, 9], sha256="b", weight=1.), dict(car="BUS", mark=[7, 8, 9], sha256="c", weight=20.),
                             dict(car="BUS", mark=[7, 8, 9], sha256="c", weight=.01)])
        raw = cast.listed(rows, dict(a=100, b=175, c=250), ["COUPE", "HATCH"], 5)
        self.assertEqual(len(raw), cast.HEAD.size+cast.MOST*cast.RIDE.size)
        self.assertEqual(cast.HEAD.unpack_from(raw), (b"NHF1", 5, 2, 3, 211))
        self.assertEqual([cast.RIDE.unpack_from(raw, cast.HEAD.size+i*cast.RIDE.size) for i in range(6)],
                         [(1 << 24 | 100, 0x010203), (128 << 24 | 175, 0x040506), (128 << 24 | 175, 10 << 24 | 0x070809),
                          (129 << 24 | 250, 200 << 24 | 0x070809), (129 << 24 | 250, 1 << 24 | 0x070809), (0, 0)])

    def test_bad_lists_are_refused(self):
        good = self.rows(3), self.rows(3, weight=1.)
        for message, some, others in (("too few", good[0][:2], good[1]), ("too few", good[0], good[1][:2]), ("too many", self.rows(251), good[1]),
                                      ("bad rows", [*good[0], good[0][0]], good[1]), ("bad rows", good[0], self.rows(3, weight=0.)),
                                      ("a bad COUPE", [dict(row, raw=b"") for row in good[0]], good[1]),
                                      ("a bad COUPE", [dict(row, mark=[0, 0, 256]) for row in good[0]], good[1])):
            with self.subTest(message), TemporaryDirectory() as folder, self.assertRaisesRegex(ValueError, message):
                cast.keep(folder, "base", some, others)

    def test_equal_cars_are_kept_once(self):
        with TemporaryDirectory() as folder:
            self.assertEqual(cast.load(folder, "base"), dict(rivals=[], traffic=[]))
            cast.keep(folder, "base", self.rows(4), self.rows(3, weight=1.))
            self.assertEqual(len(list((Path(folder)/cast.FOLDER).glob("*.bin"))), 4)
            index = cast.load(folder, "base")
        self.assertEqual([row["sha256"] for row in index["rivals"][:3]], [row["sha256"] for row in index["traffic"]])
        self.assertNotIn("raw", index["rivals"][0])

    def test_a_made_up_field_for_the_demo(self):
        """Eight rivals and three kinds of vehicles. No two of them look the same."""
        drivers, street = demo_cast.cars(3)
        self.assertEqual([row["name"] for row in drivers], [row[0] for row in demo_cast.RIVALS])
        self.assertEqual({row["car"] for row in street}, set(demo_cast.VEHICLES))
        self.assertEqual(len({row["raw"] for row in drivers+street}), 14)
        neon = [struct.unpack_from("<I", row["raw"], cast.PAGE_BYTES+8)[0] for row in drivers]
        self.assertEqual(neon[:2], [150 << 16 | 20 << 8 | 255, 0])


if __name__ == "__main__":
    unittest.main()
