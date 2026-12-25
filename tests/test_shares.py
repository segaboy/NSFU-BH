# SPDX-License-Identifier: Apache-2.0
"""The paint on rims and brake calipers: the guest's mixer on the PC against the one of shapes.py."""
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import shapes

WHITE, RED = (255,)*3, (230, 20, 16)


def tinted(texel, share, **paints):
    return int(shapes.tinted(np.array([texel]), np.array([share], np.uint8), **paints)[0])


class Mixer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which("clang") or shutil.which("cc")
        if not compiler:
            raise unittest.SkipTest("needs a C compiler for this PC")
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.tmp = Path(folder.name)
        cls.exe = cls.tmp/"shares.exe"
        subprocess.run([compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-I", ROOT/"src", ROOT/"tests/shares.c", "-o", cls.exe],
                       check=True, timeout=60)

    def mix(self, texels, shares, rims, brakes):
        (self.tmp/"in.bin").write_bytes(shares.tobytes()+texels.astype("<u2").tobytes())
        subprocess.run([self.exe, self.tmp/"in.bin", self.tmp/"out.bin"], input=" ".join(map(str, (*rims, *brakes))), text=True,
                       check=True, timeout=60)
        return np.fromfile(self.tmp/"out.bin", "<u2")

    def test_the_guest_mixes_like_the_model(self):
        """Every share of either paint, in every mixture, on every level of each colour."""
        chance = np.random.default_rng(7)
        texels, shares = 0x8000 | chance.integers(0, 0x8000, 16384), np.arange(16384, dtype=np.uint8)
        shares[(shares & 15)+(shares >> 4) > 15] = 0
        shares[8192:12288] = 0  # Whole words that nothing touches.
        for rims, brakes in ((WHITE, RED), ((28, 28, 28), WHITE), ((0, 128, 255), (0, 0, 0)), ((127, 1, 200), (40, 250, 129))):
            with self.subTest(rims=rims, brakes=brakes):
                found, wanted = self.mix(texels, shares, rims, brakes), shapes.tinted(texels, shares, rims, brakes)
                # The mixer passes over two texels without a share, and what is there stays.
                idle = ~(shares.reshape(-1, 2) > 0).any(1).repeat(2)
                self.assertTrue((found[~idle] == wanted[~idle]).all())
                self.assertTrue((found[idle] == np.tile([0xabcd, 0x1234], 8192)[idle]).all())
                self.assertGreater(np.count_nonzero(idle), 4096)

    def test_what_a_paint_does(self):
        grey = 0x8000 | 20*(1024+32+1)
        # White leaves a rim as it is, and black takes all that a full share has.
        self.assertEqual([tinted(grey, share, rims=WHITE, brakes=RED) for share in range(16)], [grey]*16)
        self.assertEqual((tinted(grey, 15, rims=(0, 0, 0)), tinted(grey, 0, rims=(0, 0, 0))), (0x8000, grey))
        # The paint of a caliper does not ask what is there.
        self.assertEqual({tinted(texel, 0xf0, brakes=RED) for texel in (0x8000, grey, 0xffff)}, {0x8000 | 28 << 10 | 2 << 5 | 2})
        self.assertEqual(tinted(grey, 0xf0, rims=(0, 0, 0)), grey)
        half = tinted(grey, 7, rims=(0, 0, 0)) & 31
        self.assertTrue(9 <= half <= 12, half)

    def test_no_texel_takes_more_than_all(self):
        rims, brakes = np.linspace(-.1, 1.2, 40), np.linspace(1.1, 0, 40)
        found = shapes.shares(rims, brakes)
        self.assertTrue(((found & 15)+(found >> 4) <= 15).all())
        self.assertEqual((int(found[-1]), int(found[0])), (15, 0xf0))


if __name__ == "__main__":
    unittest.main()
