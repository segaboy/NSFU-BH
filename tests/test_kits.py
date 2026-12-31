# SPDX-License-Identifier: Apache-2.0
"""The converter for the body parts of the PC game's cars, with a made-up car in files like the game's."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"scripts"), str(ROOT/"tests")]
import bodywork
import car_art as art
import demo_car
import kits
import mesh
import pcgame
import shapes
import stickers

CAR = pcgame.CAR


def levels(parts):
    return [None if part is None else part.level for part in parts]


class Rows(unittest.TestCase):
    """What the shop has for a car."""
    @classmethod
    def setUpClass(cls):
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.data = Path(folder.name)
        pcgame.write(cls.data)
        cls.shared = kits.Shared(cls.data)

    def test_the_list_of_parts(self):
        rows = {part.name: part for part in self.shared.parts}
        lamp, rim = rows[f"{CAR}_KIT01_HEADLIGHT"], rows["KITE_STYLE01_23"]
        self.assertEqual((lamp.slot, lamp.level, lamp.number, lamp.car), (13, 3, 1, art.key(CAR)))
        self.assertEqual(lamp.more, {kits.TEXTURE: art.key(lamp.name)})
        self.assertEqual((lamp.model, rim.brand, rim.more[kits.TYRE]), (art.key(lamp.name+"_A"), art.key("KITE"), 23))

    def test_a_shop_has_own_parts_and_shared_ones_that_fit(self):
        found = kits.offers(self.shared.parts, CAR, 2, pcgame.TYRE)
        self.assertEqual(levels(found["front bumper"]), [0, 1, 2, 1, 4])  # The one of level one at the end has lost its model.
        self.assertEqual(levels(found["body"]), [None, 4])
        self.assertEqual(levels(found["spoiler"]), [0, 1, 2, 3])
        self.assertEqual([part.name for part in found["rims"]], ["WHEEL", "KITE_STYLE01_23", "NOVA_STYLE00_23", "NOVA_STYLE02_23", "KITE_STYLE04_23"])
        self.assertEqual([part.name for part in found["exhaust"]], ["PIPE", "EXHAUST_STYLE00", "EXHAUST_STYLE01"])
        # The prizes come last, so that a save from before they were here has the numbers of the same parts.
        self.assertEqual({kind for kind, row in found.items() if 4 in levels(row)}, {"body", "front bumper", "rims"})
        self.assertTrue(all(4 not in levels(row)[:-1] for row in found.values()))

    def test_a_short_car_and_another_size_of_tyres_get_less(self):
        self.assertEqual(levels(kits.offers(self.shared.parts, CAR, kits.HATCHBACKS[0], pcgame.TYRE)["spoiler"]), [0, 1, 2])
        self.assertEqual([part.name for part in kits.offers(self.shared.parts, CAR, 2, 25)["rims"]], ["WHEEL", "NOVA_STYLE03_25"])
        other = kits.offers(self.shared.parts, "OTHER", 2, 26)
        self.assertEqual([len(row) for kind, row in other.items() if kind != "exhaust"], [1]*10)

    def test_lamps_shine_and_have_no_glass(self):
        car = kits.Car(self.shared, CAR)
        light = car.offers["headlights"][1]
        look = car.look("headlights", light)
        plain, glass = art.key("HEADLIGHT"), art.key("HEADLIGHTGLASS")
        left, right, middle = (kits.key_from(end, light.more[kits.TEXTURE]) for end in ("_LEFT", "_RIGHT", "_CENTRE"))
        self.assertEqual([look.of(plain, lamp) for lamp in (left, right)], [mesh.HEADLAMP]*2)
        self.assertNotEqual(look.of(plain, middle), mesh.HEADLAMP)
        self.assertEqual(look.of(plain, kits.key_from("_GLASS_LEFT", light.more[kits.TEXTURE])), kits.NOTHING)
        self.assertEqual((look.of(glass, left), look.of(art.CLEAR, 5)), (kits.NOTHING, kits.NOTHING))
        self.assertEqual(look.of(art.CLEAR, 5, cover=False), art.GLASS)
        # The picture is the one of this light, not of the one that the car came with.
        np.testing.assert_array_equal(look.images[mesh.HEADLAMP], demo_car.pictures(lamp=1)[mesh.HEADLAMP])
        np.testing.assert_array_equal(car.look().images[mesh.HEADLAMP], demo_car.pictures()[mesh.HEADLAMP])

    def test_a_lamp_that_names_its_dark_picture_shines_with_it(self):
        car = kits.Car(self.shared, CAR)
        light = car.offers["headlights"][1]
        dark, left = (kits.key_from(end, light.more[kits.TEXTURE]) for end in ("_OFF", "_LEFT"))
        plain, found, picture = art.key("HEADLIGHT"), car.textures.get, np.full((8, 8, 4), 77, np.uint8)
        car.textures.get = lambda name: picture if name == dark else found(name)
        look = car.look("headlights", light)
        self.assertEqual(look.of(plain, dark), mesh.HEADLAMP)
        np.testing.assert_array_equal(look.images[mesh.HEADLAMP], picture)
        # Beside a light that names its side it is one more texture.
        look = car.look("headlights", light)
        self.assertEqual(look.of(plain, left), mesh.HEADLAMP)
        self.assertNotEqual(look.of(plain, dark), mesh.HEADLAMP)
        np.testing.assert_array_equal(look.images[mesh.HEADLAMP], demo_car.pictures(lamp=1)[mesh.HEADLAMP])

    def test_the_frame_of_a_lamp_stays_dark(self):
        """It names the picture of the lamp, but its material is no light. A light without any material of that name shines as a whole."""
        car = kits.Car(self.shared, CAR)
        part = car.offers["taillights"][1]
        look, solid, left = car.look("taillights", part), car.models.of(part), kits.key_from("_LEFT", part.more[kits.TEXTURE])
        lamp, frame = art.key("BRAKELIGHT"), art.key("CARBONFIBER")
        self.assertEqual({*solid.faces[solid.faces[:, 4] == left, 3]}, {lamp, frame})
        number = look.of(frame, left)
        self.assertEqual(look.of(lamp, left), art.LAMP)
        self.assertLess(number, kits.OTHER+1)
        rgb, _ = look.colour(np.array([number, art.LAMP]), np.zeros((2, 3)), np.array([[-1., 0, 0]]*2), np.full((2, 2), .5))
        self.assertLess(rgb[0].max(), 40)
        self.assertGreater(rgb[1].max(), 120)
        solid.faces = solid.faces[solid.faces[:, 3] == frame]
        look = car.look()
        look.lights, look.lit = dict.fromkeys((left,), 5), {5: art.LAMP}
        look.house(solid)
        self.assertEqual((look.housing, look.of(frame, left)), (set(), art.LAMP))

    def test_a_third_brake_light_stays(self):
        """It is a thin strip that touches nothing else, so the budget would take it away first."""
        car = kits.Car(self.shared, CAR)
        part = car.offers["taillights"][1]
        look = car.look("taillights", part)
        whole = kits.surface(kits.corners(car.model(part), look))
        found = kits.reduced(whole, np.ones(len(whole.faces), bool), "taillights")
        strip = found.faces[abs(found.xyz[found.faces][:, :, 1]).max(1) < .21]
        self.assertEqual(len(strip), 4)
        np.testing.assert_allclose(np.ptp(found.xyz[strip], axis=(0, 1)), (0, .4, .015), atol=1e-6)
        self.assertLessEqual(len(found.xyz), kits.BUDGET["taillights"][0])
        self.assertLessEqual(len(found.faces), kits.BUDGET["taillights"][1])

    def test_a_roof_with_its_pillars_gets_more_of_the_budget(self):
        def of(count):
            return mesh.Surface(np.zeros((3, 3)), np.zeros((count, 3), int), np.zeros(count), np.zeros((count, 3, 2)), np.zeros((count, 3, 3)))
        both = np.add(kits.BUDGET["body"], kits.BUDGET["roof scoop"]).tolist()
        for roof, least, most in (10, 60, 60), (100, 90, 94), (900, 138, 138):
            found = kits.budgets({"body": of(900), "roof scoop": of(roof)})
            self.assertTrue(least <= found["roof scoop"][1] <= most, found["roof scoop"])
            self.assertEqual(np.add(found["body"], found["roof scoop"]).tolist(), both)
            self.assertEqual(found["hood"], kits.BUDGET["hood"])
        self.assertEqual(kits.budgets({"body": of(900)}), kits.BUDGET)

    def test_other_materials_show_their_own_texture(self):
        look = kits.Car(self.shared, CAR).look()
        silver, unknown = look.of(art.key("MAGSILVER"), art.key("NOVA_WHEEL")), look.of(art.key("GRILLE"), 0)
        self.assertEqual(look.roles(np.array([silver, unknown, art.PAINT])).tolist(), [3, 0, 1])
        rgb, opaque = look.colour(np.array([silver, unknown]), np.zeros((2, 3)), np.array([[0, 0, 1.]]*2), np.full((2, 2), .5))
        self.assertTrue(opaque.all())
        self.assertGreater(rgb[0].min(), rgb[1].max())


class Shapes(unittest.TestCase):
    """What happens to a surface on its way to a block."""
    def test_distances(self):
        flat = demo_car.patch([[(x, y, 0) for y in (0, 1)] for x in (0, 1)], art.PAINT)
        found = kits.distance(np.array([(.2, .3, .5), (.5, .5, 0), (1.3, .5, .4), (-3, -4, 0)]), flat)
        np.testing.assert_allclose(found, (.5, 0, .5, 5), atol=1e-9)
        place, away = kits.nearest(np.array([(.5, 1, 0)]), np.array([[(0, 0, 0), (1, 0, 0)], [(0, 3, 0), (1, 3, 0)]], float))
        np.testing.assert_allclose((*place[0], away[0]), (.5, 0, 0, 1))

    @staticmethod
    def shoulder(steps, low, high):
        """A strip of a round hull between two angles. Every number of steps ends it with other points."""
        turn, along = np.linspace(low, high, 13), np.linspace(-1, 1, steps)
        return demo_car.patch([[(x, np.cos(a)*(1-.2*x*x), .4+.4*np.sin(a)) for a in turn] for x in along], art.PAINT, (0, 0, .4))

    def test_parts_meet_on_one_line_after_they_lost_points(self):
        side, tops = self.shoulder(81, .1, .7), [self.shoulder(steps, .7, 1.4) for steps in (81, 65)]
        seams = kits.Seams({"body": side, "hood": tops[0]})
        budget, kits.BUDGET["hood"] = kits.BUDGET["hood"], (30, 40)
        self.addCleanup(kits.BUDGET.__setitem__, "hood", budget)

        def reduced(kind, surface):
            found = kits.reduced(surface, np.ones(len(surface.faces), bool), kind, seams)
            if kind not in seams.after:
                seams.set(kind, found)
            return found

        def edge(surface):
            """The ends of its lines at the height where both meet, and places between them."""
            lines = surface.xyz[kits.borders(surface)[0]]
            lines = lines[abs(lines[:, :, 2]-.4-.4*np.sin(.7)).max(1) < .03]
            return np.concatenate([lines[:, 0]*(1-t)+lines[:, 1]*t for t in np.linspace(0, 1, 5)]), lines

        body = reduced("body", side)
        self.assertLess(len(body.xyz), .5*len(side.xyz))
        for top in tops:
            hood = reduced("hood", top)
            self.assertLess(len(hood.xyz), 40)
            for one, other in ((body, hood), (hood, body)):
                self.assertLess(kits.nearest(edge(one)[0], edge(other)[1])[1].max(), .006)

    def test_wheels(self):
        car, look = demo_car.Car("COUPE"), Plain()
        solid = pcgame.Geometry()
        names = {art.TIRE: (art.TIRE, 1), art.RIM: (art.RIM, 2), art.WHEEL_BACK: (art.WHEEL_BACK, 3)}
        solid.add("WHEEL", pcgame.named(pcgame.wheel(5, .32), names))
        whole = art._solids(bytes(solid.raw), {"WHEEL": "WHEEL"})["WHEEL"]
        rings, page, shares = kits.rim(whole, look)
        radius, deep = zip(*rings)
        self.assertEqual(radius[0], radius[1])
        self.assertAlmostEqual(radius[0], .32, 3)
        self.assertTrue(.66*.32 < radius[2] < .74*.32 and radius[3] < radius[2])
        self.assertAlmostEqual(deep[0], .184, 2)
        self.assertTrue(max(deep[1:]) < .03)        # The spokes count for the depth, not what lies behind them.
        # The page has five bright spokes with dark holes between them.
        turn = np.linspace(0, 2*np.pi, 360, endpoint=False)
        x, y = (np.rint(64+30*wave(turn)).astype(int) for wave in (np.cos, np.sin))
        bright = (page[y, x] & 31) > 12
        self.assertEqual(np.count_nonzero(bright & ~np.roll(bright, 1)), 5)
        self.assertTrue((page >= 0x8000).all())
        # The paint for the rim is on the spokes, and between them one sees the brake disc. It is brighter than what the wheel has there.
        spoke, caliper = shares[y, x] & 15, shares >> 4
        self.assertTrue((spoke[bright] > 7).mean() > .9 and (spoke[~bright] < 8).mean() > .9)
        self.assertFalse(caliper[:, :80].any())
        away = np.hypot(*(np.indices(page.shape)-63.5))
        self.assertTrue((away[caliper > 0] > 24).all() and np.count_nonzero(caliper > 10) > 100)
        self.assertTrue(((shares & 15)+caliper <= 15).all())
        # The tread has neither. The rim that turns has the paint of its spokes and no caliper.
        self.assertFalse(shares[:kits.CORNER, :kits.CORNER].any())
        turning = shares[-kits.CORNER:, :kits.CORNER]
        self.assertTrue(0 < turning[4:10].max() < 8 and turning.max() == 15)

        mounts = np.array([(axle, side*.7, .32, 0, .32, .2, 0, side*.9, 0, 0, 0, 0) for axle in car.axles for side in (1, -1)])
        surface, near, label, spots = kits.wheels(rings, mounts)
        self.assertEqual((len(surface.xyz), len(set(label))), (4*4*kits.RINGS, 20))
        self.assertTrue((abs(surface.xyz[:, 1]) <= .9+1e-9).all() and (abs(surface.xyz[:, 1]) > .69).all())
        self.assertAlmostEqual(surface.xyz[:, 2].min(), 0, 3)
        raw, facts = shapes.pack(surface, near, label, spots, page, accents=shares)
        self.assertLess(facts["near_records"], facts["records"])
        found = shapes.unpack(raw)
        np.testing.assert_array_equal(found["shares"], shares)
        # Both sides of the car show the rim to the outside, so none of them is mirrored.
        flat = surface.normals[:, 0, 1]*surface.xyz[surface.faces][:, :, 1].mean(1) > 0
        self.assertTrue(flat[label % 5 == 3].all() and not flat[label % 5 == 4].any())
        self.assertEqual(found["width"], 128)
        # On both sides, the calipers are behind the front axle and before the rear one.
        still = np.arange(len(found["place"])) >= found["near_records"]
        place, (u, v) = found["place"][still], 128*found["uv"][still].T
        where, at = np.floor(np.column_stack((v, u))).astype(int).T, place[:, 0]
        for axle in car.axles:
            wheel = abs(at-axle) < .33
            right = u[wheel] > 90  # There the picture has its caliper.
            self.assertTrue(right.any() and (np.sign(at[wheel][right]-axle) == -np.sign(axle)).all())

    def test_rooms_follow_each_other(self):
        import re
        source = (ROOT/"src/blocks.h").read_text("utf-8")
        row = re.search(r"block_place\[[^]]*\]\s*=\s*\{([^}]*)\}", source)[1]
        self.assertEqual([int(word, 0) for word in row.split(",")], np.cumsum([0, *list(shapes.ROOM.values())[:-1]]).tolist())


class Plain:
    """Materials without textures: rubber, silver and what is behind it."""
    @staticmethod
    def of(material, texture, cover=True):
        return material

    @staticmethod
    def colour(mat, points, normals, uv):
        return np.where(mat[:, None] == art.RIM, 220., np.where(mat[:, None] == art.TIRE, 40., 12.))*np.ones(3), np.ones(len(mat), bool)

    @staticmethod
    def roles(mat):
        return np.where(mat == art.RIM, 3, 0)

    @staticmethod
    def share(mat, uv):
        return np.where(mat == art.RIM, 1., 0.)


class Package(unittest.TestCase):
    """A whole car, from the files of the game to the package and back."""
    @classmethod
    def setUpClass(cls):
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.car, cls.data, cls.root = pcgame.package(folder.name)
        cls.facts = kits.write(cls.root, cls.data)[CAR]
        kinds, cls.brands = bodywork.load(cls.root, kits.digest(b"{}"))[CAR]
        cls.parts = dict(zip(shapes.BLOCKS, kinds))

    def block(self, kind, number=0):
        key = self.parts[kind][number]["sha256"]
        return shapes.unpack((self.root/bodywork.FOLDER/f"{key}.bin").read_bytes())

    def test_every_offer_has_its_block(self):
        found = {kind: [(part["level"], part["sha256"] is not None) for part in row] for kind, row in self.parts.items()}
        self.assertEqual(found, {
            "body": [(0, True), (4, True)], "front bumper": [(0, True), (1, True), (2, True), (4, True)], "rear bumper": [(0, True), (1, True), (3, True)],
            "skirts": [(0, True), (2, True)], "hood": [(0, True), (1, True), (3, True)], "roof scoop": [(0, True), (2, True)],
            "spoiler": [(0, False), (1, True), (2, True)], "headlights": [(0, True), (3, True)], "taillights": [(0, True), (2, True)],
            "rims": [(0, True), (2, True), (1, True), (3, True), (4, True)], "exhaust": [(0, True), (1, True), (3, True)]})
        self.assertEqual([part["brand"] for part in self.parts["rims"]], ["", "KITE", "NOVA", "NOVA", "KITE"])
        self.assertEqual(self.brands, ["", "KITE", "NOVA"])

    def test_no_part_is_larger_than_the_board_can_draw_in_time(self):
        roof = np.floor(np.add(kits.BUDGET["body"], kits.BUDGET["roof scoop"])*kits.ROOF+.5)  # It may take some from the body.
        for kind, (points, faces) in {**kits.BUDGET, "roof scoop": roof}.items():
            with self.subTest(kind=kind):
                self.assertLessEqual(self.facts[kind]["points"], points)
                self.assertLessEqual(self.facts[kind]["faces"], faces)
                self.assertLess(self.facts[kind].get("off", 0), 20)
        for name, most in dict(near_points=1250, near_records=2300, points=1400, records=3400).items():
            self.assertLess(kits.total(self.facts, name), most, name)

    def test_the_car_keeps_its_size_and_place(self):
        car, ground = self.car, demo_car.RADIUS-demo_car.RADIUS
        body = self.block("body")["place"]
        np.testing.assert_allclose((body[:, 0].min(), abs(body[:, 1]).max(), body[:, 2].max()+ground), (car.tail, 1.02*car.b, car.h), atol=.01)
        front, rear = (self.block(kind)["place"][:, 0] for kind in ("front bumper", "rear bumper"))
        self.assertAlmostEqual(front.max(), car.nose, delta=.015)  # Its mouth lies a little in front of it.
        self.assertAlmostEqual(rear.min(), 1.02*car.tail, 1)
        rims = self.block("rims")["place"]
        self.assertAlmostEqual(abs(rims[:, 1]).max(), .94*car.b, delta=.015)

    def test_a_wide_body_is_the_sides_the_bumpers_and_the_skirts_in_one(self):
        """All of it is wider than the car, with more room for the wheels, and it has the pipes of its own rear. The page of its paint is
        the one of the whole car, so a vinyl lies on it as in the game."""
        usual, wide = (self.block("body", number) for number in (0, 1))
        self.assertGreater(abs(wide["place"][:, 1]).max(), abs(usual["place"][:, 1]).max()+.03)
        front, rear = (self.block(kind)["place"][:, 0] for kind in ("front bumper", "rear bumper"))
        self.assertGreater(wide["place"][:, 0].max(), front.max()-.03)
        self.assertLess(wide["place"][:, 0].min(), rear.min()+.03)
        self.assertLess(usual["place"][:, 0].max(), front.max()-.1)
        self.assertEqual((len(usual["pipes"]), len(usual["mount"])), (0, 0))
        np.testing.assert_allclose(sorted((np.array(wide["pipes"])/1024).tolist()), sorted(map(list, self.car.pipes(2))), atol=.002)
        (front, rear, up), = wide["mount"]
        self.assertTrue(.03 < front < .12 and .03 < rear < .12 and up == 0, wide["mount"])
        self.assertEqual(self.facts["wide body"]["parts"], 1)

    def test_pipes_and_lights_have_their_places(self):
        for number, style in enumerate((0, 1, 2)):
            found = np.array(self.block("rear bumper", number)["pipes"])/1024
            places = self.car.pipes(style)
            self.assertEqual(len(found), len(places))
            np.testing.assert_allclose(sorted(found.tolist()), sorted(map(list, places)), atol=.002)
        for number in (0, 1):
            np.testing.assert_allclose(self.block("taillights", number)["mount"], self.car.brakes(), atol=.002)
            np.testing.assert_allclose(self.block("headlights", number)["mount"], self.car.beams(number), atol=.002)
        self.assertEqual({self.block("exhaust", number)["copies"] for number in range(3)}, {2})

    def test_single_parts_take_a_paint(self):
        """The game has a picture for the rims of one maker that says where. The ones of the other maker and those that the car comes with
        stay as they are, but every caliper can have a color. Spoilers and the tips of exhausts have a part of the table of light."""
        for number, share in enumerate((0, 0, 13, 13)):
            found = self.block("rims", number)["shares"]
            self.assertEqual((found & 15).max(), share)
            self.assertGreater(np.count_nonzero(found >> 4 == 15), 100)
        ways = {kind: {shapes.polygons.MATERIALS[way] for number in range(1, 3) for way in set(self.block(kind, number)["light"][:, 0] // 16)}
                for kind in ("spoiler", "exhaust", "hood")}
        self.assertTrue("spoiler" in ways["spoiler"] and "paint" not in ways["spoiler"])
        self.assertTrue("pipe" in ways["exhaust"] and "metal" not in ways["exhaust"])
        self.assertTrue("paint" in ways["hood"] and not ways["hood"] & {"spoiler", "pipe"})

    def test_a_plate_is_on_the_bumper(self):
        """Paint is grey before it gets its colour, and a plate is a little yellow."""
        def yellow(kind):
            page = self.block(kind)["page"]
            return np.count_nonzero(((page >> 10 & 31) > 25) & ((page >> 10 & 31) > (page & 31)+2))
        self.assertGreater(yellow("rear bumper"), 200)
        self.assertEqual(yellow("body"), 0)

    def test_the_stickers_on_the_windows(self):
        """Both have a place a little above the glass. The rear one starts with the name of the car's maker, the other one with nothing."""
        body = self.block("body")
        self.assertEqual(body["panes"], [True, True])
        height, band = body["height"], body["uv"][:, 1]*body["height"] > body["height"]-stickers.HIGH
        glass = self.car.body()
        for number, end in enumerate((1, -1)):
            mine = band & (body["uv"][:, 0]*body["width"] // stickers.WIDE == number)
            places = body["place"][mine]
            self.assertEqual((len(places), (np.flatnonzero(mine) < body["near_records"]).all()), (2*shapes.COLUMNS, end < 0))
            want = np.array([self.car.banner(end, u, v) for u in np.linspace(0, 1, shapes.COLUMNS) for v in (0, 1)])
            np.testing.assert_allclose(places, want, atol=.035)
            self.assertGreater(np.sign(end)*(places-want)[:, 0].mean(), 0)
            self.assertLess(kits.distance(places, glass).max(), .035)
        shown = body["page"][height-stickers.HIGH:]
        self.assertFalse(shown[:, :stickers.WIDE].any())
        maker = pcgame.demo_decals.picture(pcgame.MAKER, "ring", None, "WIDE", pcgame.WHITE)
        covered = maker[::2, :, 3] > 128
        self.assertGreater(((shown[:, stickers.WIDE:2*stickers.WIDE] >= 0x8000) == covered).mean(), .97)

    def test_without_places_for_them_the_maker_is_on_the_rear_window(self):
        """As in the v19 package, but only on glass that asks for it."""
        it = kits.Car(kits.Shared(self.data), CAR)
        self.assertEqual([place is None for place in it.panes(self.car.body())], [False, False])
        it.windows = [None, None]
        self.assertIsNone(it.panes(self.car.body()))
        with mock.patch.object(kits.art, "_banner") as banner:
            it.shell()
        self.assertEqual(banner.call_count, 1)

    def test_the_same_files_come_out_of_the_cache(self):
        library = self.root.parent/"art-cache"
        before = {path.name: path.stat().st_mtime_ns for path in library.glob("*")}
        kinds, facts = kits.job(self.data, library, CAR)
        self.assertEqual({path.name: path.stat().st_mtime_ns for path in library.glob("*")}, before)
        self.assertEqual(facts, self.facts)
        self.assertEqual([[None if part["raw"] is None else kits.digest(part["raw"]) for part in row] for row in kinds],
                         [[part["sha256"] for part in row] for row in self.parts.values()])

    def test_other_data_is_refused(self):
        with self.assertRaisesRegex(ValueError, "body parts already"):
            kits.write(self.root, self.data)
        with TemporaryDirectory() as folder, self.assertRaisesRegex(ValueError, "game data"):
            kits.write(pcgame.another(self.root, folder), self.data)

    def test_the_v19_converter_reads_the_same_files(self):
        points, faces, *_, facts = mesh.bake(self.data, CAR)
        self.assertEqual((len(points), len(faces)), (facts["vertices"], facts["faces"]))
        self.assertLessEqual(len(points), mesh.VERTEX_TARGET+20)
        self.assertEqual(len(facts["exhaust"]), 2)


if __name__ == "__main__":
    unittest.main()
