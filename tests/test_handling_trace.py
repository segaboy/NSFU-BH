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
        rows, limits = handling_trace.measure(ROOT/"src")
        lines = rows.splitlines()
        steps = sum(part[0] for *_, parts in handling_trace.MOVES.values() for part in parts)
        self.assertEqual(len(lines), steps+1)
        self.assertEqual({line.split(",")[0] for line in lines[1:]}, set(handling_trace.MOVES))
        found = handling_trace.summary(rows, limits)
        # v²/2a with the synthetic brakes and air: the trace agrees with the constants.
        self.assertAlmostEqual(found["Braking from 100 km/h, m"], (100/3.6)**2/2/12.35, delta=1)
        # The tyres give the same push round any bend, and less of it on power.
        corners = [v for k, v in found.items() if k.startswith("Cornering, ")]
        self.assertTrue(14 < min(corners) <= max(corners) < 15.5, corners)
        self.assertLess(found["Cornering on full power, 100 m bend, m/s²"], min(corners))
        self.assertGreater(found["Key held into the rail for 1 s on power, km/h lost"], 30)
        self.assertAlmostEqual(found["Club rival, 100 m bend, m/s²"], 6.75, delta=.1)
        self.assertLess(found["Pro rival, 100 m bend, m/s²"], min(corners))


if __name__ == "__main__":
    unittest.main()
