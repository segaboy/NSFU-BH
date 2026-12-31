# SPDX-License-Identifier: Apache-2.0
"""The converter for the decals of the PC game's cars, with made-up ones in files like the game's."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"scripts"), str(ROOT/"tests")]
import car_art as art
import decals
import demo_car
import demo_decals
import kits
import pcgame
import skins
import stickers
import vinyls

CAR = pcgame.CAR
SIDE = stickers.SIDE


def solid(corners, uv, material=art.PAINT, normal=(0, 0, 1)):
    """Some triangles as a model of the game: their corners in metres, and their places on a texture."""
    vertices = np.zeros(3*len(corners), art.VERTEX)
    vertices["p"], vertices["uv"], vertices["n"] = np.reshape(corners, (-1, 3)), np.reshape(uv, (-1, 2)), normal
    faces = np.column_stack((np.arange(len(vertices)).reshape(-1, 3), np.tile([material, art.key("DUMMY_DECAL1")], (len(corners), 1))))
    return SimpleNamespace(vertices=vertices, faces=faces)


def sheet(left, right, low, high, z=0., scale=1., shift=(0, 0)):
    """A flat rectangle of two triangles, seen from above. On its texture a metre is one, or a scale of it."""
    a, b, c, d = ((x, y, z) for x, y in ((left, low), (right, low), (right, high), (left, high)))
    corners = np.array([(a, b, c), (a, c, d)])
    return corners, corners[:, :, :2]*scale+shift


class Places(unittest.TestCase):
    """From a decal above some paint to the texels of the skin."""
    @staticmethod
    def decal(left, right, low, high, z=.004):
        corners, _ = sheet(left, right, low, high, z)
        spots = (corners[:, :, :2]-(left, low))/(right-left, high-low)
        return decals.faces(solid(corners, spots), 0)

    def test_a_decal_covers_the_paint_below_it(self):
        """The skin has 512 texels for the metre here, so the decal begins at the texel 51.2 and is 102.4 texels wide."""
        paint = decals.Paint([solid(*sheet(0, 1, 0, 1))])
        place, twice = decals.placed(paint, self.decal(.1, .3, .5, .6))
        rows, columns = np.flatnonzero(place.mask.any(1)), np.flatnonzero(place.mask.any(0))
        self.assertEqual((columns[0], columns[-1], rows[0], rows[-1], twice), (51, 153, 256, 307, 0))
        full = place.starts[(place.texels // SIDE == 280) & (place.texels % SIDE == 100)][0]
        spots, share = place.spot[full:full+decals.FINE**2], place.share[full:full+decals.FINE**2]
        np.testing.assert_allclose(spots.mean(0), ((100.5/512-.1)/.2, (280.5/512-.5)/.1), atol=.002)
        np.testing.assert_allclose(share, decals.FINE**-2)

    def test_the_nearest_paint_below_counts(self):
        """Not a side that looks away, not one far below, and none at all without paint."""
        paint = decals.Paint([solid(*sheet(0, .4, 0, .4)), solid(*sheet(0, .4, 0, .4, -.02, shift=(.5, 0)), normal=(0, 0, -1)),
                              solid(*sheet(0, .4, 0, .4, -.2, shift=(0, .5)))])
        place, twice = decals.placed(paint, self.decal(.1, .3, .1, .2))
        self.assertTrue((place.texels % SIDE < 256).all() and (place.texels // SIDE < 256).all())
        self.assertEqual(twice, 0)
        self.assertEqual(decals.placed(paint, self.decal(.6, .7, .1, .2)), (None, 0.))
        self.assertEqual(decals.placed(paint, self.decal(.1, .3, .1, .2)[:0]), (None, 0.))

    def test_another_side_of_the_car_can_share_the_texels(self):
        paint = decals.Paint([solid(*sheet(0, .4, 0, .4)), solid(*sheet(2, 2.2, 0, .4, shift=(-2, 0)))])
        _, twice = decals.placed(paint, self.decal(.1, .3, .1, .2))
        self.assertAlmostEqual(twice, .5, delta=.02)

    def test_a_sticker_goes_on_for_one_texel_behind_the_paint(self):
        """The picture is smooth between two texels, so what lies beside the last one counts too. Where other paint is, it ends."""
        texel = np.repeat([100*SIDE+10, 100*SIDE+11], 2)
        spot, used = np.array([(.1, .1), (.2, .1), (.3, .1), (.4, .1)]), np.zeros(SIDE*SIDE, bool)
        used[[100*SIDE+10, 100*SIDE+11, 100*SIDE+12, 101*SIDE+10]] = True
        place = stickers.Place(*decals.bled(texel, spot, np.full(4, .5), used))
        self.assertEqual([(value // SIDE, value % SIDE) for value in place.texels.tolist()], [(99, 10), (99, 11), (100, 9), (100, 10), (100, 11), (101, 11)])
        np.testing.assert_allclose(np.add.reduceat(place.share, place.starts), 1)
        self.assertEqual(place.spot[place.texel == 100*SIDE+9].tolist(), [[.1, .1], [.2, .1]])


class Package(unittest.TestCase):
    """The decals of a car, from the files of the game to the package and back."""
    @classmethod
    def setUpClass(cls):
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.car, cls.data, cls.root = pcgame.package(folder.name)
        kits.write(cls.root, cls.data)
        vinyls.write(cls.root, cls.data)
        cls.about, facts = decals.write(cls.root, cls.data)
        cls.facts, cls.index = facts[CAR], stickers.load(cls.root, kits.digest(b"{}"))
        cls.shared = kits.Shared(cls.data)

    def file(self, digest):
        return (self.root/stickers.FOLDER/f"{digest}.bin").read_bytes()

    def test_the_makers(self):
        """One has built the car, and a career has another one from the start. The names have to fit the menu."""
        self.assertEqual([(maker["name"], maker["cars"], maker["offered"], maker["rows"]) for maker in self.index["makers"]],
                         [("MAZDA", [CAR], False, [1, 1]), ("NOODLES", [], False, [2, 2]), ("EXTREMEDIMENS", [], True, [3, 4]), ("PAPER", [], False, [5, 5])])
        self.assertEqual(self.about, dict(makers=4, pictures=6, colours=[3, 1], offered=1, lost=["LOST"], incomplete=["PAPER"], cars_without_maker=[]))
        for maker, second in zip(self.index["makers"][:3], (None, None, (226, 40, 32))):
            for ink, colours in zip((pcgame.WHITE, pcgame.BLACK), np.array(maker["colours"])):
                strong = colours[colours[:, 3] > 200, :3]
                for rgb in filter(None, (ink, second)):
                    self.assertLess(abs(strong-rgb).max(1).min(), 8, maker["name"])
        self.assertEqual([maker.name for maker in decals.makers(self.shared, ["RX7", "CIVIC"])[0]], ["MAZDA", "NOODLES", "EXTREMEDIMENS", "PAPER"])

    def test_the_layouts_of_a_zone(self):
        """The one with the larger places comes first, wherever the list has it."""
        found = decals.zones(self.shared, CAR)
        self.assertEqual({zone: tuple(part.name for part in parts) for zone, parts in found.items()}, {zone: names for zone, (_, names, _) in pcgame.ZONES.items()})
        self.assertFalse(any(decals.zones(self.shared, "VAN").values()))

    def test_every_place_is_where_the_car_has_it(self):
        """The made-up car says which texels lie in the rectangle of each place, so its stickers have to look the same without any model.
        Some letters are only four texels high, so this looks at the pictures from a little further away. The panels of this car are no
        higher than that as a whole, and bent."""
        def far(picture):
            return np.mean([np.roll(picture, (y, x), (0, 1)) for y in (-1, 0, 1) for x in (-1, 0, 1)], axis=0)

        forms = [pcgame.ZONES[zone][2] for zone, layouts in stickers.LAYOUTS.items() for count, _ in layouts for _ in range(count)]
        there = demo_decals.places(self.car)
        exact = {number: (there[number][0], forms[number]) for number in range(stickers.USUAL)}
        # The panels of its wide body have the smaller places only. The first one of them stands for the layout with a single one.
        exact.update({stickers.numbered(number, 1): exact[{12: 13, 15: 16}.get(number, number)] for number in range(stickers.SIDES)})
        makers, _ = decals.makers(self.shared, [CAR])
        want, places = stickers.fitted(exact, makers)
        of = self.index["cars"][CAR]
        raw, plain = self.file(of["sha256"]), np.full((SIDE, SIDE), 0x4208, np.uint16)
        self.assertEqual((self.facts["places"], self.facts["wide"], self.facts["lost"], of["windows"]), (30, 18, [], ["WIDE", "WIDE"]))
        self.assertEqual([bool(row["bytes"]) for row in of["places"]], [number in exact for number in range(stickers.PLACES)])
        for number, (mine, other) in enumerate(zip(of["places"][:max(exact)+1], places)):
            texels = np.zeros((SIDE, SIDE), bool)
            for x, y, width, height in other["pieces"]:
                texels[y:y+height, x:x+width] = True
            for maker in (1, 2):
                row, colours = self.index["makers"][maker]["rows"][0], np.array(self.index["makers"][maker]["colours"][0])
                pictures = [far(skins.colours(stickers.stuck(plain, place["pieces"], data[place["at"]+row*place["bytes"]:], colours)))
                            for place, data in ((mine, raw), (other, want))]
                with self.subTest(place=number, maker=maker):
                    shown = abs(pictures[1][texels]-pictures[1][0, 0]).mean()
                    self.assertGreater(shown, 6)
                    self.assertLess(abs(pictures[0]-pictures[1])[texels].mean(), (.55 if 12 <= (number-stickers.USUAL if number >= stickers.USUAL else number) < 18 else .25)*shown)
        self.assertLess(self.facts["twice"], 12)

    def test_only_the_hood_that_the_car_comes_with_has_stickers(self):
        """What lies below the hood would shine through on the skin otherwise."""
        it = kits.Car(self.shared, CAR)
        hood = decals.Paint([it.model(it.offers["hood"][0])])
        for n, place in enumerate(self.index["cars"][CAR]["places"][18:stickers.USUAL]):
            covered = np.zeros((SIDE, SIDE), bool)
            for x, y, width, height in place["pieces"]:
                covered[y:y+height, x:x+width] = True
            with self.subTest(n):
                self.assertGreater(hood.used.reshape(SIDE, SIDE)[covered].mean(), .95)

    def test_the_same_files_come_out_of_the_cache(self):
        library, of = self.root.parent/"art-cache", self.index["cars"][CAR]
        with mock.patch.object(decals, "convert_car", side_effect=AssertionError("made again")):
            raw, places, windows, layouts, facts = decals.job(self.data, library, [CAR], CAR)
        self.assertEqual((kits.digest(raw), places, windows, layouts), (of["sha256"], of["places"], of["windows"], of["layouts"]))
        self.assertEqual(facts, {name: self.facts[name] for name in facts})

    def test_other_packages_are_refused(self):
        with self.assertRaisesRegex(ValueError, "decals already"):
            decals.write(self.root, self.data)
        with TemporaryDirectory() as folder, self.assertRaisesRegex(ValueError, "game data"):
            decals.write(pcgame.another(self.root, folder), self.data)
        with TemporaryDirectory() as folder:
            _, data, root = pcgame.package(folder)
            with self.assertRaisesRegex(ValueError, "needs the vinyls"):
                decals.write(root, data)

    def test_sheets_to_look_at(self):
        with TemporaryDirectory() as folder, mock.patch.object(decals.Image, "fromarray") as image:
            decals.draw(folder, self.root, CAR)
        cars = image.call_args.args[0]
        self.assertEqual(cars.shape, (4*300, 4*480, 3))
        frames, others = cars[:300], cars[600:900]
        self.assertGreater((abs(frames.astype(int)-others).max(2) > 40).mean(), .004)  # The same paint, with other stickers.
        self.assertEqual(decals.catalogue(self.index, self.root).shape, (2*36, 4*260, 3))


if __name__ == "__main__":
    unittest.main()
