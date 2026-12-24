# SPDX-License-Identifier: Apache-2.0
"""Run the guest drag code on a synthetic strip with no retail data."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class Drag(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cc = shutil.which("clang", path=os.environ.get("BOOTHUSH_ARM_LLVM_BIN")) or shutil.which("cc")
        if not cls.cc:
            raise unittest.SkipTest("requires a host C compiler")
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)
        cls.exe = cls.build("drag.exe")

    @classmethod
    def build(cls, name, *options):
        subprocess.run([cls.cc, "-O2", "-std=c11", "-Wall", "-Wextra", "-Werror", *options,
                        "-I", ROOT/"src", ROOT/"tests/drag.c", "-o", cls.folder/name],
                       cwd=cls.folder, timeout=30, check=True)
        return cls.folder/name

    def check_case(self, scenario, exe=None):
        subprocess.run([exe or self.exe, scenario], cwd=self.folder, timeout=10, check=True)

    def test_shift_windows_and_input_edges(self):
        self.check_case("shifts")

    def test_heat_cooling_and_engine_failure(self):
        self.check_case("heat")

    def test_nitrous_improves_perfect_launch(self):
        self.check_case("nitro")

    def test_one_way_traffic_sensors(self):
        self.check_case("sensors")

    def test_lane_tap_repeat_and_reverse(self):
        self.check_case("lanes")

    def test_a_gamepad_goes_part_of_the_way(self):
        self.check_case("trigger")
        self.check_case("stick")

    def test_lanes_follow_the_street_between_walls(self):
        self.check_case("street")

    def test_cars_merge_where_a_lane_ends(self):
        self.check_case("merge")

    def test_slow_cars_leave_a_way_past(self):
        self.check_case("traffic")
        self.check_case("push")
        for start in range(450, 1101, 50):
            with self.subTest(narrow_from=start):
                exe = self.build("narrows.exe", f"-DNARROWS={start}")
                self.check_case("traffic", exe)
                self.check_case("push", exe)

    def test_closure_and_traffic_totals(self):
        self.check_case("total")

    def test_full_mile_and_records(self):
        self.check_case("race")


if __name__ == "__main__":
    unittest.main()
