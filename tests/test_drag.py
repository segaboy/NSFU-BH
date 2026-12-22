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
        cc = shutil.which("clang", path=os.environ.get("BOOTHUSH_ARM_LLVM_BIN")) or shutil.which("cc")
        if not cc:
            raise unittest.SkipTest("requires a host C compiler")
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.exe = Path(tmp.name)/"drag.exe"
        subprocess.run([cc, "-O2", "-std=c11", "-Wall", "-Wextra", "-Werror",
                        "-I", ROOT/"src", ROOT/"tests/drag.c", "-o", cls.exe],
                       cwd=tmp.name, timeout=30, check=True)

    def check_case(self, scenario):
        subprocess.run([self.exe, scenario], cwd=self.exe.parent, timeout=10, check=True)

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

    def test_lanes_follow_the_street_between_walls(self):
        self.check_case("street")

    def test_cars_merge_where_a_lane_ends(self):
        self.check_case("merge")

    def test_closure_and_traffic_totals(self):
        self.check_case("total")

    def test_full_mile_and_records(self):
        self.check_case("race")


if __name__ == "__main__":
    unittest.main()
