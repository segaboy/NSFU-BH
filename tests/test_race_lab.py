# SPDX-License-Identifier: Apache-2.0
"""Balance of whole races on synthetic roads, with the guest's own code."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import race_lab

ROADS = 6


@unittest.skipUnless(shutil.which("clang") or shutil.which("cc"), "requires a C compiler")
class Balance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with ThreadPoolExecutor(3) as pool:
            cls.races = list(pool.map(lambda seed: race_lab.race(race_lab.course_header(race_lab.road(seed))),
                                      range(1, ROADS+1)))

    def rows(self, driver, pro):
        return [row for races in self.races for row in races if row["driver"] == driver and row["pro"] == pro]

    def wins(self, driver, pro):
        return sum(row["place"] == 1 for row in self.rows(driver, pro))

    def test_club_is_easy_and_pro_takes_skill(self):
        self.assertGreaterEqual(self.wins("Average", 0), ROADS-1)
        self.assertGreaterEqual(self.wins("Good", 0), ROADS-1)
        self.assertEqual(self.wins("Throttle alone", 1), 0)
        self.assertEqual(self.wins("Careful", 1), 0)
        self.assertGreaterEqual(self.wins("Strong", 1), 2)
        self.assertGreaterEqual(self.wins("Test driver", 1), 2)

    def test_a_good_driver_stays_with_the_field(self):
        for pro in range(2):
            for row in self.rows("Good", pro):
                self.assertLess(abs(row["time"]-min(row["rival1"], row["rival2"], row["rival3"])), 10)
                self.assertLess(row["rails"], 4)


if __name__ == "__main__":
    unittest.main()
