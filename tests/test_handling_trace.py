# SPDX-License-Identifier: Apache-2.0
"""The before and after comparison, on the synthetic car of this checkout."""
from pathlib import Path
import shutil
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import handling_trace


@unittest.skipUnless(shutil.which("clang") or shutil.which("cc"), "requires a C compiler")
class Trace(unittest.TestCase):
    def test_measures_this_checkout(self):
        rows, *limits = handling_trace.measure(ROOT/"src")
        lines = rows.splitlines()
        steps = sum(part[0] for *_, parts in handling_trace.MOVES.values() for part in parts)
        self.assertEqual(len(lines), steps+1)
        self.assertEqual({line.split(",")[0] for line in lines[1:]}, set(handling_trace.MOVES))
        found = handling_trace.summary(rows, *limits)
        # v²/2a with the synthetic brakes and air: the trace agrees with the constants.
        self.assertAlmostEqual(found["Braking from 100 km/h, m"], (100/3.6)**2/2/12.35, delta=1)
        corners = [v for k, v in found.items() if k.startswith("Cornering")]
        self.assertEqual(corners, sorted(corners, reverse=True))
        self.assertTrue(12 < corners[-1] < corners[0] < 17)
        self.assertAlmostEqual(found["Club rival, 100 m bend, m/s²"], 9, delta=.1)
        self.assertLess(found["Pro rival, 100 m bend, m/s²"], corners[3])


if __name__ == "__main__":
    unittest.main()
