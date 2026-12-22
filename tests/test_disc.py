# SPDX-License-Identifier: Apache-2.0
"""Course disc layout, and the guest menu that loads from it. Synthetic roads only."""
from argparse import Namespace
import os
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import build
import disc
import nsfu_machine as machine

UP, DOWN, LEFT, RIGHT, PAUSE, RESTART, CONFIRM, GAS = 1, 2, 4, 8, 64, 256, 512, 1


def taps(*keys):
    """Press and release each key once. One unit lasts two rendered frames."""
    return [step for key in keys for step in ((key, 1), (0, 1))]


class Layout(unittest.TestCase):
    def test_index_and_roads(self):
        courses = disc.fixtures()
        courses[1].loads = [(3, 4096, b"x"*3000, 1 << 20), (3, 8192, b"y", 1 << 20)]
        raw = disc.build(courses)
        self.assertFalse(len(raw) % 2048)
        magic, count = struct.unpack_from("<4sI", raw)
        self.assertEqual((magic, count), (b"NBD1", 3))
        used = 1
        for i, course in enumerate(courses):
            lba, sectors, name = struct.unpack_from("<II24s", raw, 32 + 32*i)
            self.assertEqual((lba, name.rstrip(b"\0").decode()), (used, course.name))
            block = raw[lba*2048:(lba+sectors)*2048]
            head = struct.unpack_from("<4s5I24s", block)
            self.assertEqual(head[:6], (b"NBC1", len(course.road), *course.splits, 1, len(course.loads)))
            self.assertEqual(list(struct.iter_unpack("<hhhH", block[2048:2048+8*len(course.road)])), course.road)
            used += sectors
            for j, (target, offset, data, _) in enumerate(course.loads):
                at, n, *where = struct.unpack_from("<4I", block, 48 + 16*j)
                self.assertEqual((at, where), (used, [target, offset]))
                self.assertEqual(raw[at*2048:(at+n)*2048], data.ljust(n*2048, b"\0"))
                used += n
        self.assertEqual(used*2048, len(raw))

    def test_invalid_courses(self):
        def rejected(**changes):
            course = disc.fixtures()[0]
            for key, value in changes.items():
                setattr(course, key, value)
            with self.assertRaises(ValueError):
                disc.build([course])

        rejected(name="lower")
        rejected(name="SEVENTEEN LETTERS")
        rejected(road=[(0, 0, 860, 0)]*31)
        rejected(road=[(0, 0, 860, 0)]*4097)
        rejected(splits=(5, 5))
        rejected(loads=[(0, 0, b"", 2048)])
        # Whole sectors land, so even one byte needs 2048 free.
        rejected(loads=[(0, 1, b"x", 2048)])
        rejected(loads=[(0, 0, b"x", 9000), (0, 2047, b"x", 9000)])
        rejected(loads=[(0, 2048*i, b"x", 1 << 20) for i in range(17)])
        with self.assertRaises(ValueError):
            disc.build([])
        with self.assertRaises(ValueError):
            disc.build(disc.fixtures()[:1]*2)


@unittest.skipUnless(os.environ.get("BOOTHUSH_ROOT") and os.environ.get("NSFU_EXE"),
                     "set BOOTHUSH_ROOT and NSFU_EXE for the live menu test")
class Menu(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(os.environ["BOOTHUSH_ROOT"]).resolve()
        if not (cls.root/"boards"/(machine.BOARD20+".lock.json")).is_file():
            raise unittest.SkipTest("this BootHush has no v20 board")
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.package = Path(temp.name)/"game"
        build.build(Namespace(v20=True, v10=False, boothush=cls.root, exe=Path(os.environ["NSFU_EXE"]),
                              out=cls.package, data=None, reuse=None, track=1001, car="RX7", tune=0, records=False,
                              hold=None, short_wait=False, no_poll_wait=False, ensemble=True, crew=True,
                              music=False, basic=False, shortcut=None))
        cls.api = machine.sdk(cls.root, cls.package/machine.CLI)

    def play(self, keys, seconds):
        replay = self.package/f"{self.id()}.json"
        build.dump(replay, build.schedule(keys))
        report = self.api.run(self.package/machine.MACHINE, self.package/"nsfu.images.json", ticks=2**40,
                              until_us=round(seconds*1e6), timeout_ms=60000, strict_full=True, replay=replay,
                              inspect=[("3do.dram_2m", 0x180000, 74*4), ("3do.dram_2m", 0x1b0800, 48)])
        state = struct.unpack("<74i", bytes.fromhex(report["inspections"][0]["bytes"]))
        header = struct.unpack("<4s5I24s", bytes.fromhex(report["inspections"][1]["bytes"]))
        self.assertEqual((state[22], state[23]), (0, 0), "late frame or fault")
        return dict(phase=state[1], distance=state[5], laps=state[37], selection=state[42], count=state[33],
                    course=header[6].rstrip(b"\0").decode(), segments=header[1],
                    drive=report["devices"]["board.media_drive"])

    def test_waits_in_the_menu(self):
        run = self.play([(0, 1)], 1)
        self.assertEqual((run["phase"], run["distance"], run["course"]), (0, 0, "TRAINING"))

    def test_picked_course_loads_and_drives(self):
        run = self.play([(0, 1), *taps(RIGHT, DOWN, RIGHT, CONFIRM), (GAS, 300)], 8)
        self.assertEqual((run["phase"], run["course"], run["segments"], run["count"], run["laps"]),
                         (2, "HARBOR", 192, 192, 2))
        self.assertGreater(run["distance"], 20*256)
        self.assertEqual((run["drive"]["reads"], run["drive"]["failures"]), (3, 0))

    def test_quit_from_pause_and_pick_again(self):
        run = self.play([(0, 1), *taps(CONFIRM), (GAS, 8), *taps(PAUSE, UP, CONFIRM, LEFT, CONFIRM), (GAS, 60)], 5)
        self.assertEqual((run["phase"], run["course"], run["count"]), (2, "RIDGE", 96))

    def test_pause_resumes_the_same_race(self):
        run = self.play([(0, 1), *taps(CONFIRM), (GAS, 75), *taps(PAUSE, CONFIRM), (GAS, 60)], 8)
        self.assertEqual((run["phase"], run["course"]), (2, "TRAINING"))
        self.assertGreater(run["distance"], 20*256)
        self.assertEqual(run["drive"]["reads"], 2)


if __name__ == "__main__":
    unittest.main()
