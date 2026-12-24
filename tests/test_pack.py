# SPDX-License-Identifier: Apache-2.0
"""Run the unmodified race decision and contact code on a synthetic circuit."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class Pack(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cc = shutil.which("clang", path=os.environ.get("BOOTHUSH_ARM_LLVM_BIN")) or shutil.which("cc")
        if not cc:
            raise unittest.SkipTest("requires a host C compiler")
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.exe, cls.sprint = Path(tmp.name)/"pack.exe", Path(tmp.name)/"sprint.exe"
        for exe, ends in (cls.exe, []), (cls.sprint, ["-DCOURSE_FINISH=88", "-DCOURSE_SEAM=120"]):
            subprocess.run([cc, "-O2", "-std=c11", "-Wall", "-Wextra", "-Werror", *ends,
                            "-I", ROOT/"src", ROOT/"tests/pack.c", "-o", exe],
                           cwd=tmp.name, timeout=30, check=True)

    def check_case(self, scenario, exe=None):
        subprocess.run([exe or self.exe, scenario], cwd=self.exe.parent, timeout=10, check=True)

    def test_grid_qualifiers_and_restart(self):
        self.check_case("grid")

    def test_apex_defense_passing_and_pursuit(self):
        self.check_case("plan")

    def test_rivals_match_the_players_car(self):
        self.check_case("rivals")

    def test_pair_impulses_and_debounce(self):
        self.check_case("contact")

    def test_traffic_merges_spacing_and_sensors(self):
        self.check_case("civilians")

    def test_multiple_laps_preserve_rank_and_contact(self):
        self.check_case("lapped")

    def test_steering_counters_high_speed_pull(self):
        self.check_case("corner")

    def test_knockout_crossings_and_outcomes(self):
        self.check_case("knockout")

    def test_order_and_finish(self):
        self.check_case("ranking")

    def test_fewer_cars_other_skills_and_a_time_limit(self):
        self.check_case("fewer")

    def test_a_career_race_and_what_it_brings(self):
        self.check_case("career")

    def test_a_sprint_ends_at_its_finish_line(self):
        self.check_case("sprint", self.sprint)


if __name__ == "__main__":
    unittest.main()
