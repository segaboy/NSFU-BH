# SPDX-License-Identifier: Apache-2.0
"""The converter for the vinyls of the PC game's cars, with made-up ones in files like the game's."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"scripts"), str(ROOT/"tests")]
import car_art as art
import demo_car
import kits
import pcgame
import skins
import vinyls

CAR = pcgame.CAR
SHOWN = [("LONG STRIPES", 2, 1, 3), ("CLAWS BIG AND", 12, 3, 1), ("CLAWS BIG A 2", 12, 1, 1), ("GRIDLIGHT", 16, 1, 0), ("BODY 1", 17, 1, 2)]


class Names(unittest.TestCase):
    def test_short_ones(self):
        self.assertEqual(vinyls.named(["Tribal 1", "tribal (1)", "A very long name of one", "A very long name of two", "Über 4x4", "&"]),
                         ["TRIBAL 1", "TRIBAL 1 2", "A VERY LONG N", "A VERY LONG 2", "BER 4X4", "VINYL"])
        many = vinyls.named(["The same long name again"]*120)
        self.assertEqual(len(set(many)), 120)
        self.assertLessEqual(max(map(len, many)), vinyls.LONGEST)


class Pictures(unittest.TestCase):
    """From two pictures of the game to a layer."""
    @staticmethod
    def pair(side=64):
        colours, cover = np.zeros((side, side, 4), np.uint8), np.zeros((side, side, 4), np.uint8)
        colours[:, :side//2, 0], colours[:, side//2:, 1] = 255, 255
        cover[:side//2, :, 2], cover[side//2, :, 2] = 255, 64
        return colours, cover

    def test_a_mask_covers_all_from_the_middle_of_its_range_on(self):
        colours, cover = self.pair()
        raw, away = vinyls.layer(colours, cover, np.zeros((1, 1), bool), 2)
        found = skins.colours(skins.mixed((100, 60, 20), [(raw, ((200, 10, 0), (0, 250, 100), (0, 0, 0)))]))[4::8, 4::8]
        self.assertLess(away, .5)
        for (row, column), rgb in {(0, 0): (200, 10, 0), (31, 63): (0, 250, 100), (32, 0): (150, 35, 10), (33, 0): (100, 60, 20)}.items():
            np.testing.assert_allclose(found[row, column], rgb, atol=5)

    def test_corners_with_paints_of_their_own_stay_free(self):
        colours, cover = self.pair()
        own = np.zeros((16, 16), bool)
        own[:4, 12:] = True
        raw, _ = vinyls.layer(colours, cover, own, 2)
        index = skins.unpack(raw)["index"]
        self.assertFalse(index[:128, 384:].any())
        self.assertTrue(index[:256, :384].all() and index[128:256].all())

    def test_a_mask_of_another_size_is_refused(self):
        colours, cover = self.pair()
        with self.assertRaisesRegex(ValueError, "another size"):
            vinyls.layer(colours, cover[:32], np.zeros((1, 1), bool), 2)

    def test_the_distance_from_what_a_layer_was_made_of(self):
        ramp = np.repeat(np.linspace(0, 255, 256), 2)[None, :, None]*np.ones((512, 1, 3))
        cover = np.ones((512, 512))
        good, plain = skins.away(skins.pack(ramp, cover), ramp, cover), skins.away(skins.pack(ramp*0+128, cover), ramp, cover)
        self.assertLess(good, 6)
        self.assertGreater(plain, 40)
        self.assertEqual(skins.away(skins.pack(ramp, cover*0), ramp, cover*0), 0)


class Package(unittest.TestCase):
    """All vinyls of a car, from the files of the game to the package and back."""
    @classmethod
    def setUpClass(cls):
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.car, cls.data, cls.root = pcgame.package(folder.name)
        kits.write(cls.root, cls.data)
        cls.facts = vinyls.write(cls.root, cls.data)[CAR]
        cls.cars = skins.load(cls.root, kits.digest(b"{}"))

    def layer(self, digest):
        return (self.root/skins.FOLDER/f"{digest}.bin").read_bytes()

    def test_the_shop_offers_what_the_car_has(self):
        """No prizes, nothing of another car, and none without a picture."""
        self.assertEqual([tuple(row[name] for name in ("name", "group", "level", "inks")) for row in self.cars[CAR]["vinyls"]], SHOWN)
        self.assertEqual([row["points"] for row in self.cars[CAR]["vinyls"]], [1200, 3400, 700, None, 5100])
        self.assertEqual((self.facts["vinyls"], self.facts["inks"], self.facts["lost"]), (5, [1, 2, 1, 1], ["LOST"]))
        shared = kits.Shared(self.data)
        self.assertEqual([name for name, _ in vinyls.offers(shared.parts, "VAN")][-1], "BODY 1")
        self.assertEqual(vinyls.offers(shared.parts, "VAN")[:-1], vinyls.offers(shared.parts, CAR)[:-1])

    def test_a_vinyl_looks_as_in_the_game(self):
        sources, inks = pcgame.vinyls(self.car), ((200, 40, 30), (30, 220, 60), (40, 60, 230))
        row, column = pcgame.CORNER
        for part, found in zip(("LONG_STRIPES", "CLAWS_7", "CLAWS_8", "BIG_LOGO", CAR+"_BODY_1"), self.cars[CAR]["vinyls"], strict=True):
            colours, cover = sources[part]
            cover = np.minimum(cover[:, :, None]/128, 1)
            cover[row:, :column] = 0
            rgb = colours @ np.array(inks)/255 if found["inks"] else colours
            want = np.clip(np.array([90, 100, 110])*(1-cover)+rgb*cover, 0, 255)
            with self.subTest(part):
                away = abs(skins.colours(skins.mixed((90, 100, 110), [(self.layer(found["sha256"]), inks)]))-want)
                self.assertLess(away.mean(), 5)
                self.assertGreater((cover > 0).mean(), .004)
        self.assertLess(self.facts["off"][1], 4)

    def test_the_corner_and_the_doors(self):
        """The wild one covers all of the skin but the corner for a spoiler."""
        row, column = pcgame.CORNER
        wild = skins.unpack(self.layer(self.cars[CAR]["vinyls"][-1]["sha256"]))["index"]
        self.assertFalse(wild[row:, :column].any())
        self.assertTrue(pcgame.vinyls(self.car)[CAR+"_BODY_1"][1][row:, :column].any())
        for name, wide in (("lines", False), ("wide", True)):
            self.assertEqual(self.layer(self.cars[CAR][name]), skins.doors(self.car.lines(wide)))

    def test_the_same_files_come_out_of_the_cache(self):
        library = self.root.parent/"art-cache"
        with mock.patch.object(skins, "pack", side_effect=AssertionError("made again")):
            lines, wide, rows, facts = vinyls.job(self.data, library, CAR)
        self.assertEqual([kits.digest(raw) for raw in (lines, wide, *(row["raw"] for row in rows))],
                         [self.cars[CAR]["lines"], self.cars[CAR]["wide"], *(row["sha256"] for row in self.cars[CAR]["vinyls"])])
        self.assertEqual(facts, {name: self.facts[name] for name in facts})

    def test_other_packages_are_refused(self):
        with self.assertRaisesRegex(ValueError, "vinyls already"):
            vinyls.write(self.root, self.data)
        with TemporaryDirectory() as folder, self.assertRaisesRegex(ValueError, "game data"):
            vinyls.write(pcgame.another(self.root, folder), self.data)
        with TemporaryDirectory() as folder:
            _, data, root = pcgame.package(folder)
            with self.assertRaisesRegex(ValueError, "needs the body parts"):
                vinyls.write(root, data)

    def test_sheets_to_look_at(self):
        with TemporaryDirectory() as folder, mock.patch.object(vinyls.Image, "fromarray") as image:
            vinyls.draw(folder, self.data, self.root, CAR)
            cars, skin = (call.args[0] for call in image.call_args_list)
        self.assertEqual((cars.shape, skin.shape), ((2*180, 4*640, 3), (128, 20*128, 3)))
        # The stripes of the first one are on the car, from both sides.
        red = (cars[:180, :640] @ np.array([1, -.7, -.7]) > 60).reshape(180, 2, 320).sum((0, 2))
        self.assertGreater(red.min(), 300)


if __name__ == "__main__":
    unittest.main()
