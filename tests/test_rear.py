# SPDX-License-Identifier: Apache-2.0
"""Synthetic 32X color packing and mirror composition tests."""
import os
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import mirror
import rear


class RearTests(unittest.TestCase):
    def test_direct_color_pairs(self):
        colors = np.array([[[255, 0, 0], [0, 0, 255], [0, 255, 0], [0, 0, 0]]])
        self.assertEqual(rear._words(colors).tolist(), [[0xfc00801f, 0x800183e0]])

    def test_legacy_and_city_masks(self):
        ps1 = [bytes(4096) for _ in range(28)]
        backdrop = bytes(1024 * 480 * 2)
        for top in (68, 48):
            pages = []
            frame = bytearray(640 * 480 * 3)
            for y in range(28):
                inset = mirror.CITY_INSET[y] if top == 48 else max(4-y, y-23, 0)
                width = 128 - 2 * inset
                pages.append([0] * inset + [0x801f] * width + [0] * inset)
                for row in (top + 2*y, top + 2*y + 1):
                    pos = (row * 640 + 192 + 2*inset) * 3
                    frame[pos:pos + width * 6] = b"\xff\0\0" * (2*width)
            result = mirror.pixels(frame, [pages, pages], 0, ps1, backdrop, 0, top)
            self.assertEqual(result["checked_rgb"], 12152 if top == 48 else 14176)
            self.assertEqual(result["checked_keyed"], 2184 if top == 48 else 160)
            pages[1][64] = 0
            with self.assertRaises(ValueError):
                mirror.pixels(frame, [pages, pages], 0, ps1, backdrop, 0, top)

    def test_reject_source_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                rear.bake(folder, 1001, Path(folder) / "rear_art.h")

    @unittest.skipUnless(os.getenv("NSFU_TEST_DATA"), "private media is optional")
    def test_private_header(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "rear_art.h"
            rear.bake(os.environ["NSFU_TEST_DATA"], 1001, path)
            header = path.read_text(encoding="ascii")
            self.assertIn("rear_city[12][96]", header)
            self.assertIn("rear_pavement[32][64]", header)
            self.assertEqual(header.count("0x"), 12*96 + 32*64)


if __name__ == "__main__":
    unittest.main()
