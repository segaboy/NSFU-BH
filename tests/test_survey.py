# SPDX-License-Identifier: Apache-2.0
"""The sheets of scripts/survey.py: which pictures of a race they show, and where."""
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import survey


class Sheets(unittest.TestCase):
    def setUp(self):
        # Every picture has its second since power-on as its shade. The first one comes at the end of the first second.
        self.film = np.repeat(np.arange(1, 41, dtype=np.uint8), survey.HIGH*survey.WIDE*3).reshape(-1, survey.HIGH, survey.WIDE, 3)

    def shades(self, page):
        (wide, high), page = survey.SIZE, np.asarray(page)
        return [int(page[y*high+high//2, x*wide+wide//2, 0]) for y in range(len(page)//high) for x in range(survey.ROW)]

    def test_a_sheet_has_the_race_and_nothing_else(self):
        first = int(np.ceil(survey.GO))
        self.assertEqual(self.shades(survey.sheet(self.film, 20, 3)), [first, first+3, first+6, first+9, first+12, first+15, first+18, 0, 0, 0])

    def test_a_film_that_ends_early_still_counts(self):
        self.assertEqual(self.shades(survey.sheet(self.film[:9], 20, 2)), [3, 5, 7, 9, 0])
        with self.assertRaisesRegex(ValueError, "no picture of the race"):
            survey.sheet(self.film[:2], 20, 2)


if __name__ == "__main__":
    unittest.main()
