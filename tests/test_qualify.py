# SPDX-License-Identifier: Apache-2.0
"""The race and duel checks must accept the expected results and nothing else."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import line
import qualify


def state(**changes):
    return dict(dict(phase=4, place=1, lap=1, checkpoint=0, hits=3, late=0, fault=0,
                     distance=1000, elapsed=5000), **changes)


class Results(unittest.TestCase):
    def rejects(self, check, *cases):
        for case in cases:
            with self.subTest(case=case), self.assertRaises(ValueError):
                check(case)

    def test_driven_race_must_win_and_repeat(self):
        recorded = state()
        qualify.driven_win(state(), recorded)
        self.rejects(lambda s: qualify.driven_win(s, recorded),
                     state(phase=5, place=2, lap=0), state(place=2), state(lap=0),
                     state(late=1), state(elapsed=5001), state(distance=999))

    def test_throttle_alone_must_lose_after_both_splits(self):
        lost = dict(phase=5, place=4, lap=0, checkpoint=2)
        qualify.throttle_loss(state(**lost))
        self.rejects(qualify.throttle_loss, state(), state(**dict(lost, checkpoint=1)),
                     state(**dict(lost, place=1)), state(**dict(lost, late=1)), state(**dict(lost, distance=0)))

    def test_race_results(self):
        qualify.race_result("gas", state(), False, True)
        qualify.race_result("gas", state(hits=0), True, False)
        qualify.race_result("idle", state(phase=5, place=4, lap=0), False, True)
        qualify.race_result("idle", state(phase=5, place=2, lap=0), True, False)
        for args in (("gas", state(hits=0), False, True), ("gas", state(), True, False),
                     ("gas", state(place=2), False, True), ("gas", state(late=1), False, True),
                     ("idle", state(), False, True), ("idle", state(phase=5, place=2), False, True),
                     ("idle", state(phase=2, place=4), False, True)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                qualify.race_result(*args)


class Presses(unittest.TestCase):
    def test_each_edge_lands_between_its_two_reads(self):
        keys = [0, 0, 1, 1, 129, 0]
        events = line.presses(keys)
        self.assertEqual([v for _, v in events], [0, 1, 129, 0])
        # Rebuild what a read at 100 ms + n/30 s would see.
        for n, expected in enumerate(keys):
            read = 100+n*100/3
            self.assertEqual([v for t, v in events if t <= read][-1], expected)


if __name__ == "__main__":
    unittest.main()
