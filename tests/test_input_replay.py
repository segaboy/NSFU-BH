# SPDX-License-Identifier: Apache-2.0
"""Short taps against a live guest. Runs on the synthetic fixture or a private package."""
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import check_input


class Scoring(unittest.TestCase):
    """The checker itself must reject lost and repeated actions."""
    def sample(self, **changes):
        good = dict(taps={2: dict(moved_q8=9, picture_ms=50)}, holds={2: 50}, paused=True, resumed=True,
                    lane_tap=1, lane_held=3, shift_tap=1, shift_held=1)
        return {**good, **changes}

    def test_accepts_one_action_per_tap(self):
        self.assertEqual(check_input.check(self.sample()), [])

    def test_rejects_lost_and_repeated_actions(self):
        for change in (dict(taps={2: dict(moved_q8=0, picture_ms=None)}), dict(holds={2: None}),
                       dict(paused=False), dict(resumed=False), dict(lane_tap=0), dict(lane_tap=2),
                       dict(lane_held=2), dict(shift_tap=0), dict(shift_held=2)):
            with self.subTest(change=change):
                self.assertEqual(len(check_input.check(self.sample(**change))), 1)

    def test_taps_fit_between_old_reads(self):
        for start in check_input.TAP_PHASES:
            self.assertGreater(start, 0)
            self.assertLess(start+check_input.TAP_MS, check_input.OLD_GAP_MS)


@unittest.skipUnless(os.getenv("NSFU_TEST_FIXTURE") or os.getenv("NSFU_TEST_PACK"),
                     "requires a built training fixture or private package")
class LiveInput(unittest.TestCase):
    def test_short_taps_reach_the_race(self):
        for name in ("NSFU_TEST_FIXTURE", "NSFU_TEST_PACK"):
            if os.getenv(name):
                with self.subTest(package=name):
                    result = check_input.measure(Path(os.environ[name]))
                    self.assertEqual(check_input.check(result), [], result)
                    # One 33.3 ms read interval plus the 30 ms publication phase.
                    self.assertLess(max(result["holds"].values()), 67)


if __name__ == "__main__":
    unittest.main()
