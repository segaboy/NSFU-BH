# SPDX-License-Identifier: Apache-2.0
"""The blocks of a car: the converter with made-up parts, and the guest's renderer on the PC."""
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import car_art
import covers
import demo_car
import demo_covers
import mesh
import polygons
import shapes
import stickers


def ball(radius=.5, mat=car_art.PAINT, steps=9):
    """A surface with a seam, two poles and faces in every direction."""
    a, b = np.meshgrid(np.linspace(0, 2*np.pi, 2*steps), np.linspace(.05, np.pi-.05, steps), indexing="ij")
    return demo_car.patch(radius*np.dstack((np.cos(a)*np.sin(b), np.sin(a)*np.sin(b), np.cos(b)))+[0, 0, .8], mat, (0, 0, .8))


def grey(mat, points, normals, uv):
    """A material that shows where it is: red is x, green is z."""
    rgb = np.column_stack((points[:, 0]*200+128, points[:, 2]*150, np.full(len(points), 77.)))
    return rgb.clip(0, 255), np.ones(len(points))


class Converter(unittest.TestCase):
    def test_strips_cover_every_triangle_once(self):
        surface = ball()
        faces = surface.faces.tolist()
        paths = shapes.strips(faces)
        found = sorted(tuple(sorted(path[i:i+3])) for path in paths for i in range(len(path)-2))
        self.assertEqual(found, sorted(tuple(sorted(face)) for face in faces))
        self.assertLess(sum(map(len, paths)), 1.7*len(faces))  # Single triangles would take three corners each.

    def test_a_block_holds_the_surface(self):
        surface = ball()
        middle = surface.xyz[surface.faces].mean(1)
        near = middle[:, 0] < .1
        raw, facts = shapes.block(surface, near, grey, (128, 128), mounts=[(-.5, .25, .75)], pipes=[(-1, .5, .25)])
        found = shapes.unpack(raw)
        self.assertEqual(shapes.alone(raw.ljust(-(-len(raw)//2048)*2048, b"\0")), raw)
        self.assertEqual((found["near_points"], found["points"], found["near_records"], found["records"]),
                         (facts["near_records"] and found["near_points"], facts["points"], facts["near_records"], facts["records"]))
        self.assertEqual((found["mounts"], found["copies"], found["pipes"]), (1, 1, [(-1024, 512, 256)]))
        np.testing.assert_allclose(found["mount"], [(-.5, .25, .75)])

        def shape(corners):
            return sorted(tuple(sorted(map(tuple, np.rint(face*1024).astype(int).tolist()))) for face in corners)
        self.assertEqual(shape(found["place"][found["faces"]]), shape(surface.xyz[surface.faces]))
        front = found["faces"][found["faces"][:, 2] < found["near_records"]]
        self.assertEqual(shape(found["place"][front]), shape(surface.xyz[surface.faces[near]]))
        # A corner looks at the texel that was painted for its place, and gets the light of its normal.
        width, height = found["width"], found["height"]
        x, y = (np.floor(found["uv"][:, i]*side).astype(int) for i, side in enumerate((width, height)))
        texel = found["page"][y, x]
        self.assertTrue((texel >= 0x8000).all())
        rgb, _ = grey(None, found["place"], None, None)
        for shift, channel in ((10, 0), (5, 1)):
            np.testing.assert_allclose((texel >> shift & 31)*255/31, rgb[:, channel], atol=24)
        normal = (found["place"]-[0, 0, .8])/.5
        turn = np.arctan2(normal[:, 1], -normal[:, 0])*128/2/np.pi
        flat = np.hypot(normal[:, 0], normal[:, 1]) > .3
        away = (found["light"][:, 1]-turn+64) % 128-64
        self.assertLess(abs(away[flat]).max(), 6)
        np.testing.assert_allclose(found["light"][:, 0] % 16, np.clip(normal[:, 2]*10+5, 0, 15), atol=1.6)
        self.assertEqual(set(found["light"][:, 0]//16), {1})

    def test_the_paint_has_a_place_on_the_picture_of_the_car(self):
        surface = ball()
        middle = surface.xyz[surface.faces].mean(1)
        near = middle[:, 0] < .1
        surface.mat[middle[:, 2] < .6] = car_art.UNDER
        # A seam in the middle of a smooth surface: the picture has its left side next to the right one.
        left = middle[:, 1] > 0
        surface.uv[:] = surface.xyz[surface.faces][:, :, [0, 2]]*[.4, -.6]+[.3, .9]
        surface.uv[left, :, 0] += .5
        raw, facts = shapes.block(surface, near, grey, (128, 128))
        found = shapes.unpack(raw)
        paint, faces = found["paint"], found["faces"]
        self.assertEqual(found["painted"], (paint[:found["near_records"]].sum(), paint[found["near_records"]:].sum()))
        self.assertEqual(facts["painted"], found["painted"][0])
        self.assertTrue(all(found["painted"]) and not paint.all())
        np.testing.assert_array_equal(paint, found["light"][:, 0]//16 == 1)
        self.assertTrue((paint[faces] == paint[faces[:, :1]]).all())
        place = found["place"]
        wanted = place[:, [0, 2]]*[.4, -.6]+[.3, .9]
        away = found["skin"]-wanted
        np.testing.assert_allclose(away[paint, 1], 0, atol=1e-3)
        side = found["place"][faces].mean(1)[:, 1] > 0
        self.assertTrue(np.isclose(away[faces][:, :, 0], np.where(side, .5, 0)[:, None], atol=1e-3)[paint[faces[:, 0]]].all())
        # Only the paint of a part that the car has once shows it.
        plain = shapes.unpack(shapes.block(surface, near, grey, (128, 128), copies=2)[0])
        self.assertEqual((plain["painted"], plain["records"] <= found["records"]), ((0, 0), True))

    def test_what_no_choice_of_parts_shows_is_left_out(self):
        inside, shell, small = ball(.2), ball(.5), ball(.3)
        views = [(0, 1.5, 7.8), (180, 1.5, 7.8)]
        hidden = shapes.visible({"body": [inside], "hood": [shell, small]}, views)
        self.assertFalse(hidden["body"][0].any())
        self.assertTrue(hidden["hood"][0].any() and hidden["hood"][1].any())
        shown = shapes.visible({"body": [inside], "hood": [shell, None]}, views)
        self.assertTrue(shown["body"][0].any())
        self.assertIsNone(shown["hood"][1])
        # From behind one sees the back of it, and nobody ever sees it all from two sides.
        back = shapes.visible({"body": [inside]}, views[:1])["body"][0]
        middle = inside.xyz[inside.faces].mean(1)
        self.assertLess(middle[back, 0].mean(), -.02)
        self.assertTrue(back.any() and not back.all())

    def test_a_sticker_lies_just_above_its_window(self):
        """A bent window with few points, and some places of the sticker that nearly lie in it. The guest draws two rows of points."""
        def window(steps):
            return demo_car.patch([[(.3+.2*y*y+.5*(1-z), y, z+.6) for z in np.linspace(0, .5, 3)] for y in np.linspace(-.7, .7, steps)], car_art.GLASS, (-1, 0, .5))
        glass, rng = window(6), np.random.default_rng(5)
        spots = rng.random((60, 2))
        across, high = -.6+1.2*spots[:, 0], .4-.1*spots[:, 1]
        points = np.column_stack((.3+.2*across**2+.5*(1-high), across, high+.6))+rng.normal(0, .001, (60, 3))
        pane = shapes.pane(points, spots, glass)
        self.assertEqual(pane.shape, (shapes.COLUMNS, 2, 3))
        np.testing.assert_allclose(pane[:, :, 1], np.linspace(-.6, .6, shapes.COLUMNS)[:, None]*[1, 1], atol=.01)
        np.testing.assert_allclose(pane[:, :, 2], np.ones((shapes.COLUMNS, 1))*[1., .9], atol=.02)
        for u in np.linspace(0, 1, 40):
            cell = min(int(u*(shapes.COLUMNS-1)), shapes.COLUMNS-2)
            t = u*(shapes.COLUMNS-1)-cell
            for v in 0, .5, 1:
                x, y, z = ((1-t)*pane[cell]+t*pane[cell+1])[0]*(1-v)+((1-t)*pane[cell]+t*pane[cell+1])[1]*v
                # The six flat stripes of the window follow its bend from the inside.
                there = np.interp(y, np.linspace(-.7, .7, 6), .3+.2*np.linspace(-.7, .7, 6)**2)+.5*(1-(z-.6))
                self.assertTrue(.003 < (x-there)*.894 < .03, (u, v, x-there))

    def test_a_block_has_places_for_the_stickers_of_two_windows(self):
        surface = ball()
        near, rng = np.ones(len(surface.faces), bool), np.random.default_rng(6)
        places = [np.stack(np.meshgrid(np.linspace(-.3, .3, shapes.COLUMNS), (1.5, 1.4), indexing="ij"), -1)[:, :, ::-1] for _ in range(2)]
        places = [np.dstack((np.full(place.shape[:2], x), place[:, :, 1], place[:, :, 0])) for place, x in zip(places, (.6, -.6))]
        texels = rng.integers(0x8000, 0x10000, (2, stickers.HIGH, stickers.WIDE), np.uint16)
        raw, facts = shapes.block(surface, near, grey, (512, 128), panes=list(zip(places, texels)))
        plain, found = shapes.unpack(shapes.block(surface, near, grey, (512, 128))[0]), shapes.unpack(raw)
        self.assertEqual((plain["panes"], found["panes"], found["copies"]), ([False, False], [True, True], 1))
        more = shapes.COLUMNS*2
        self.assertEqual((found["points"], found["near_points"], facts["faces"]), (plain["points"]+2*more, plain["points"]+more, len(near)+4*(shapes.COLUMNS-1)))
        # The race sees the rear one. Each is a strip with the texels of its own part of the page.
        band = found["uv"][:, 1]*128 > 128-stickers.HIGH
        for number, (first, x) in enumerate(((True, -.6), (False, .6))):
            mine = band & ((np.arange(len(band)) < found["near_records"]) == first)
            self.assertEqual(mine.sum(), more)
            np.testing.assert_allclose(found["place"][mine], places[1-number].reshape(-1, 3), atol=.001)
            left = 256*(1-number)
            np.testing.assert_allclose(found["uv"][mine]*[512, 128], [(left+.5+255*i/(shapes.COLUMNS-1), 96.5+31*j) for i in range(shapes.COLUMNS) for j in (0, 1)], atol=1e-3)
            np.testing.assert_array_equal(found["page"][-32:, left:left+256], texels[1-number])
            self.assertTrue((found["light"][mine, 0] < 16).all() and not found["paint"][mine].any())
        self.assertLess((found["uv"][~band, 1]*128).max(), 128-stickers.HIGH)
        other = shapes.glazed(found, 0, texels[1])
        np.testing.assert_array_equal(other["page"][-32:], np.hstack((texels[1], texels[1])))
        np.testing.assert_array_equal(found["page"][-32:, :256], texels[0])
        # A car can lack one of them.
        one = shapes.unpack(shapes.block(surface, near, grey, (512, 128), panes=[None, (places[1], texels[1])])[0])
        self.assertEqual((one["panes"], one["points"]), ([False, True], plain["points"]+more))
        self.assertFalse(one["page"][-32:, :256].any())

    def test_shares_of_a_texture_lie_behind_it(self):
        """Two colours of their own, each for some of the surface, as on a rim with a caliper behind it."""
        def accent(mat, points, normals, uv):
            high = np.clip(points[:, 2]-.8, -.5, .5)
            return 255*np.column_stack((np.maximum(2*high, 0), np.maximum(-2*high, 0), 0*high)), np.ones(len(points))
        surface = ball()
        near = np.ones(len(surface.faces), bool)
        raw, _ = shapes.block(surface, near, grey, (128, 128), accent=accent)
        plain, found = shapes.unpack(shapes.block(surface, near, grey, (128, 128))[0]), shapes.unpack(raw)
        self.assertEqual((plain["accents"], plain["shares"], found["accents"], len(raw)), (0, None, 1, plain["texture"]+3*128*128))
        for name in ("uv", "page", "place", "light"):
            np.testing.assert_array_equal(found[name], plain[name])
        x, y = np.floor(found["uv"]*128).astype(int).T
        share, high = found["shares"][y, x], 30*(found["place"][:, 2]-.8)
        np.testing.assert_allclose((share & 15).astype(int)-(share >> 4), high, atol=2.5)
        self.assertTrue(((share[abs(high) > 4] & 15 > 0) != (share[abs(high) > 4] >> 4 > 0)).all())

    def test_a_block_refuses_what_the_board_cannot_draw(self):
        surface = ball()
        everything = np.ones(len(surface.faces), bool)
        for change in dict(size=(100, 64)), dict(copies=3), dict(mounts=[(0, 0, 0)]*3), dict(mounts=[(9, 0, 0)]):
            with self.assertRaises(ValueError):
                shapes.block(surface, everything, grey, **{"size": (64, 64), **change})
        with self.assertRaisesRegex(ValueError, "too many pieces"):
            shapes.block(surface, everything, grey, (8, 8))
        with self.assertRaisesRegex(ValueError, "unsupported block"):
            shapes.block(surface, everything, grey, (256, 128), panes=[None, None])
        with self.assertRaisesRegex(ValueError, "another texture"):
            shapes.pack(surface, everything, np.zeros(len(surface.faces), int), np.zeros((len(surface.faces), 3, 2)), np.zeros((64, 64), np.uint16),
                        accents=np.zeros((64, 32), np.uint8))


@unittest.skipUnless(shutil.which("clang") or shutil.which("cc"), "requires a C compiler")
class Guest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.folder = Path(folder.name)
        polygons.optics(cls.folder/"optics.h")
        cc = shutil.which("clang", path=os.environ.get("BOOTHUSH_ARM_LLVM_BIN")) or shutil.which("cc")
        subprocess.run([cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Wno-unused-variable", "-Wno-unused-const-variable", "-Werror",
                        "-DNSFU_PACK", "-I", cls.folder, "-I", ROOT/"src", ROOT/"tests/shape.c", "-o", cls.folder/"shape"],
                       check=True, timeout=60)
        cls.light = np.array(list(polygons.colours()), np.uint32).reshape(-1, 64, 2)

    def draw(self, raw, turn, away, eye, tilt=0, roll=0, phase=0, everything=0, shift=(0, 0, 0), x=320, y=207, zoom=1., aside=0, far=0, before=()):
        """The list of a block as the guest writes it, and the same with floating point. before is the phase of a picture whose light stays."""
        (self.folder/"block").write_bytes(raw)
        numbers = [round(16384*np.cos(turn)), round(16384*np.sin(turn)), 16*x, 16*y, round(1024*away), round(1024*eye),
                   round(16384*tilt), round(16384*roll), round(256*zoom), phase, everything, round(1024*aside), far,
                   *(round(1024*v) for v in shift), *before]
        run = subprocess.run([self.folder/"shape", self.folder/"block", self.folder/"list", *map(str, numbers)],
                             capture_output=True, text=True, check=True, timeout=20)
        listed = np.frombuffer((self.folder/"list").read_bytes(), "<u4").reshape(-1, 8)
        block = shapes.unpack(raw)
        forward, left, up = (block["place"]+shift).T
        depth = away+np.cos(turn)*forward+np.sin(turn)*left
        side, down = aside+np.sin(turn)*forward-np.cos(turn)*left, eye-up-tilt*forward-roll*left
        wanted = np.column_stack((x+400*zoom*side/depth, y+400*zoom*down/depth, 1/depth))
        return block, listed, wanted, [tuple(map(int, line.split())) for line in run.stdout.splitlines()]

    def test_the_guest_draws_what_the_converter_packed(self):
        surface = ball()
        middle = surface.xyz[surface.faces].mean(1)
        near = middle[:, 0] < .1
        # One kind of material for each of the ways to take the light.
        kinds = np.array([car_art.PLATE, car_art.PAINT, car_art.GLASS, car_art.CHROME, car_art.LAMP, car_art.TIRE, car_art.UNDER, car_art.WHEEL_BACK])
        ways = len(polygons.MATERIALS)
        role = (np.arctan2(middle[:, 1], middle[:, 0])/np.pi*ways/2+ways/2).astype(int) % ways
        surface.mat[:] = kinds[role]
        raw, _ = shapes.block(surface, near, grey, (256, 128), mounts=[(-.5, .25, .75), (.5, 0, .9)], role=role)
        self.assertEqual(set(shapes.unpack(raw)["light"][:, 0]//16), set(range(ways)))
        for case in (dict(turn=0, away=7.8, eye=2.8), dict(turn=.2, away=7.4, eye=2.6, tilt=.02, roll=-.03, phase=5),
                     dict(turn=np.pi+.2, away=7.4, eye=2.6, tilt=-.02, roll=.03, phase=69, everything=2),  # The look back.
                     dict(turn=2.5, away=6.6, eye=1.55, phase=101, everything=1, x=450),
                     dict(turn=-1.2, away=6.6, eye=1.55, phase=127, everything=1, shift=(-1, .5, -.6)),
                     dict(turn=.7, away=7.5, eye=1.25, phase=14, everything=1, shift=(-1, .5, -.6), y=160, zoom=2.125),
                     # The camera beside a jump: close to the car, a little away from it, and far away with a longer lens.
                     dict(turn=2.8, away=6, eye=-1.5, everything=2, aside=2.5, tilt=.05),
                     dict(turn=np.pi+.3, away=11.5, eye=2.1, phase=30, everything=2, aside=-4, far=1, roll=.02, shift=(-1, .5, -.6)),
                     dict(turn=3.3, away=37, eye=-3.2, phase=77, everything=2, aside=-9, far=2, zoom=2, tilt=-.04)):
            with self.subTest(**case):
                block, listed, wanted, spots = self.draw(raw, **case)
                last = block["records"] if case.get("everything") else block["near_records"]
                np.testing.assert_array_equal(listed[:, [0, 4, 5]], np.frombuffer(raw, "<u4", 8*block["records"], block["list"])
                                              .reshape(-1, 8)[:, [0, 4, 5]])
                self.assertFalse(listed[last:, [1, 2, 3, 6, 7]].any())  # A race leaves the rest alone.
                seen = listed[:last, 1:4].copy().view("<f4")
                self.assertLess(abs(seen[:, :2]-wanted[:last, :2]).max(), .2)
                np.testing.assert_allclose(seen[:, 2], wanted[:last, 2], rtol=2e-3)
                row, turn = block["light"][:last].T
                np.testing.assert_array_equal(listed[:last, 6:], self.light[row, (turn+case.get("phase", 0)) >> 2])
                # In a picture with little time the points move, and the light stays.
                before = case.get("phase", 0)+24 & 127
                _, kept, _, _ = self.draw(raw, **case, before=[before])
                np.testing.assert_array_equal(kept[:, :6], listed[:, :6])
                np.testing.assert_array_equal(kept[:last, 6:], self.light[row, (turn+before) >> 2])
                if "shift" not in case:
                    for spot, place in zip(spots, block["mount"], strict=True):
                        depth = case["away"]+np.cos(case["turn"])*place[0]+np.sin(case["turn"])*place[1]
                        across = case.get("aside", 0)+np.sin(case["turn"])*place[0]-np.cos(case["turn"])*place[1]
                        self.assertLess(abs(spot[0]-case.get("x", 320)-400*case.get("zoom", 1)*across/depth), 1)

    def test_the_cover_of_a_magazine(self):
        """Its camera may stand anywhere and lean. The guest gets twelve small numbers, and shows each point where the converter
        does, also outside the screen and behind the last row of its lens."""
        surface = ball()
        role = np.full(len(surface.faces), polygons.MATERIALS.index("paint"))
        raw, _ = shapes.block(surface, np.ones(len(role), bool), grey, (128, 128), role=role)
        (self.folder/"block").write_bytes(raw)
        block, seen = shapes.unpack(raw), []
        lone = (250, 93, 13.4, 0, 0, 0, 30, 0, 0, 0, .6), (20, 95, 5, -.3, .2, 0, 95, 15, .8, 0, .2), (30, 95, 8, 0, 0, 0, 14, 15, .6, 0, .3)
        for pose in (*demo_covers.POSES, *lone):
            for shift in (0, 0, 0), (-1.3, .7, -.2):
                with self.subTest(pose=pose, shift=shift):
                    rows = covers.camera(pose)
                    turn = [round(v*(covers.TURN if i < 3 else covers.PLACE)) for row in rows for i, v in enumerate(row)]
                    words = struct.unpack("<6i", struct.pack("<12h", *turn))
                    light = covers.light(rows)
                    subprocess.run([self.folder/"shape", self.folder/"block", self.folder/"list",
                                    *map(str, (*words, 0, 0, 256, light, 3, 0, 0, *(round(1024*v) for v in shift)))],
                                   capture_output=True, check=True, timeout=20)
                    listed = np.frombuffer((self.folder/"list").read_bytes(), "<u4").reshape(-1, 8)
                    wanted = np.array([covers.spot(rows, *place) for place in block["place"]+shift])
                    found = listed[:, 1:4].copy().view("<f4")
                    inside = (abs(wanted[:, :2]-(320, 240)) < (320, 240)).all(1)
                    seen.append((inside.any(), inside.all(), wanted[:, 2].max()))
                    np.testing.assert_allclose(found[inside, :2], wanted[inside, :2], atol=.75)
                    # Far outside a place is less exact, but on the same side.
                    np.testing.assert_allclose(found[~inside, :2], wanted[~inside, :2], atol=3)
                    np.testing.assert_allclose(1/found[:, 2], wanted[:, 2], rtol=3e-3)
                    row, turned = block["light"].T
                    np.testing.assert_array_equal(listed[:, 6:], self.light[row, (turned+light) >> 2])
        # Some are at the edge of the screen or outside, and some behind the last row of the lens, which is 13 m away.
        self.assertTrue(any(row[0] and not row[1] for row in seen) and any(not row[0] for row in seen) and max(row[2] for row in seen) > 13.5)

    def test_the_paint_changes_its_picture(self):
        surface = ball()
        middle = surface.xyz[surface.faces].mean(1)
        surface.mat[middle[:, 2] < .6] = car_art.UNDER
        for near in (middle[:, 0] < .1, middle[:, 2] < .6, middle[:, 2] > .6, middle[:, 2] < 9):
            raw, _ = shapes.block(surface, near, grey, (128, 128))
            files = [self.folder/name for name in ("block", "once", "twice")]
            files[0].write_bytes(raw)
            before = shapes.unpack(raw)
            for source, result in zip(files, files[1:]):
                subprocess.run([self.folder/"shape", source, result], check=True, timeout=20)
                result.write_bytes(result.read_bytes()+raw[before["texture"]:])
            after = shapes.unpack(files[1].read_bytes())
            np.testing.assert_array_equal(after["uv"], np.where(before["paint"][:, None], before["skin"], before["uv"]))
            np.testing.assert_array_equal(after["skin"], np.where(before["paint"][:, None], before["uv"], 0))
            self.assertEqual(files[2].read_bytes(), raw)

    def test_a_full_circle(self):
        run = subprocess.run([self.folder/"shape", "37"], capture_output=True, text=True, check=True, timeout=20)
        found = np.array(run.stdout.split(), int)
        self.assertLess(abs(found-16384*np.sin(np.arange(0, 65536, 37)*2*np.pi/65536)).max(), 8)


class DemoCar(unittest.TestCase):
    def test_every_part_fits_its_place(self):
        """Each kind has a place of its own in the memory of the PowerVR2."""
        found = demo_car.blocks("HATCH")
        self.assertEqual(tuple(found), shapes.BLOCKS)
        for kind, raws in found.items():
            self.assertEqual(len(raws), 1+len(demo_car.OFFERS.get(kind, ())))
            for number, raw in enumerate(raws):
                wide = kind == "body" and number > 0  # It has the pipes in its rear, and the places of its wheels.
                if raw is None:
                    self.assertIn(kind, ("roof scoop", "spoiler"))
                    continue
                facts = shapes.about(raw)
                self.assertLessEqual(len(raw), shapes.ROOM[kind], kind)
                self.assertEqual(facts["copies"], 2 if kind == "exhaust" else 1)
                self.assertEqual(facts["mounts"], 2 if kind.endswith("lights") else 1 if kind == "exhaust" or wide else 0)
                self.assertEqual(bool(facts["pipes"]), kind == "rear bumper" or wide)
        race = {kind: [shapes.about(raw)["near_records"] for raw in (raws[0], raws[-1]) if raw] for kind, raws in found.items()}
        others = sum(row[-1] for kind, row in race.items() if kind != "body" and kind not in shapes.OWN)
        self.assertLess(race["body"][0]+sum(race[kind][-1] for kind in shapes.OWN)+others, 2200)
        self.assertLess(race["body"][1]+others, 2200)


if __name__ == "__main__":
    unittest.main()
