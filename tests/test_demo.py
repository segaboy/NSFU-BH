# SPDX-License-Identifier: Apache-2.0
"""The made-up city must build and run the complete four-car program."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import city
import demo
import grid
import replay
import visuals

ARM = shutil.which("clang", path=os.environ.get("BOOTHUSH_ARM_LLVM_BIN") or os.environ.get("PATH"))


class Streets(unittest.TestCase):
    def test_only_the_strip_and_the_sprint_are_open(self):
        for row in demo.STREETS:
            street = demo.Street(*row)
            with self.subTest(number=street.number, street=street.name):
                points = street.points
                steps = [abs(b-a) for a, b in zip(points, points[1:]+points[:1])]
                # The strip and the sprint go on with the way to their start line.
                gap = street.seam
                if gap:
                    self.assertGreater(steps.pop(gap-1), 100)
                self.assertTrue(all(7.5 < step < 8.1 for step in steps), (min(steps), max(steps)))
                self.assertAlmostEqual(abs(sum(bend for bend, _, _, _ in street.road)), 0 if gap else 6283,
                                       delta=len(steps))
                # Two have hills. One of them is the sprint, with a gap behind a ramp. The road on the other side is lower.
                hills = street.number in (1002, 1102)
                self.assertEqual(demo.convert.hilly(street.road, street.extras), hills)
                edge, land = street.extras.get("jumps", [[0]*3])[0][1:]
                self.assertEqual((bool(edge), street.gap), (street.number == 1102, range(edge, land)))
                if edge:
                    self.assertGreater(street.road[edge-1][1], 100)
                else:
                    self.assertEqual(sum(slope for _, slope, _, _ in street.road), 0)
                self.assertTrue(all(abs(bend) < 230 and abs(slope) < (260 if hills else 55) and 600 < width < 1200
                                    for bend, slope, width, _ in street.road))

    def test_a_reversed_street_has_the_same_bends_backwards(self):
        ahead, back = (demo.Street(*next(row for row in demo.STREETS if row[0] == number)) for number in (1001, 2001))
        self.assertEqual(ahead.points[0], back.points[0])
        for one, other in zip(ahead.road, reversed(back.road), strict=True):
            self.assertAlmostEqual(one[0], -other[0], delta=1)


class Images(unittest.TestCase):
    def test_images_fit_their_memories(self):
        banks = {"city.bin": 1 << 20, "surface.vram": 1 << 20, "night.rgb565": 0x100000, "sky.vdp2": 512 << 10,
                 "car.vram": 512 << 10, "mesh.pvr": grid.BASE-0x100000, "pictures.bin": city.STORE}
        with TemporaryDirectory() as tmp:
            source = demo.Source()
            source.headers(Path(tmp))
            images = dict(source.images(Path(tmp)))
            self.assertEqual(set(images), set(banks))
            for name, raw in images.items():
                entry = visuals.image(name, raw)
                self.assertEqual((entry["target_id"], entry["path"]), (visuals.DEST[name], name))
                # The board takes main RAM of the Dreamcast as data only without this word.
                self.assertEqual("data_only" in entry, name != "pictures.bin")
                self.assertTrue(0 < len(raw) <= banks[name], (name, len(raw)))
            self.assertTrue(json.loads((Path(tmp)/"course.manifest.json").read_text())["made_up"])


@unittest.skipUnless(os.environ.get("BOOTHUSH_ROOT") and os.environ.get("NSFU_EXE") and ARM,
                     "set BOOTHUSH_ROOT and NSFU_EXE and install Clang for ARM for the live drive")
class Drive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.root = Path(folder.name)
        subprocess.run([sys.executable, "-B", ROOT/"scripts"/"build.py", "--demo", "--skip-drives", "--v19",
                        "--crew", "--ensemble", "--records", "--boothush", os.environ["BOOTHUSH_ROOT"],
                        "--exe", os.environ["NSFU_EXE"], "--out", cls.root/"game"], check=True, capture_output=True, timeout=120)

    def test_a_film_can_begin_late(self):
        words = [os.environ["NSFU_EXE"], "--machine", "custom", "--video-from-us", "0"]
        if "supply --video-from-us" not in subprocess.run(words, capture_output=True, text=True).stdout:
            self.skipTest("this BootHush has no --video-from-us yet")
        whole, late = (replay.run(self.root/"game", self.root/f"film-{since}", 3, "drive", "paint", True, 10, since=since) for since in (0, 2))
        self.assertEqual((whole["state_sha256"], whole["video"]["captured_frames"]), (late["state_sha256"], 29))
        pictures = [sorted(path.read_bytes() for path in (self.root/f"film-{since}"/"movie"/"frames").glob("*.ppm")) for since in (0, 2)]
        self.assertEqual((len(pictures[1]), set(pictures[1]) <= set(pictures[0])), (9, True))

    def test_four_cars_race_without_game_data(self):
        self.assertFalse((self.root/"game"/"drift.json").exists())
        result = replay.run(self.root/"game", self.root/"drive", 8, "drive", "off")
        state = result["state"]
        self.assertEqual((state["phase"], result["late"], result["frames"]), (2, 0, 237))
        self.assertGreater(state["distance"], 60*256)
        # The city, its lights and every car of the field were drawn.
        for name in ("sidewalks", "wet_lights", *(f"{car}_frames" for car in replay.FIELD_NAMES)):
            self.assertGreater(state[name], 0, name)


if __name__ == "__main__":
    unittest.main()
