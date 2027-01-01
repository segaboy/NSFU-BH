# SPDX-License-Identifier: Apache-2.0
"""Check when tyres smoke and the exhaust bangs, what the PS1 GPU and the VDP1 get for the clouds, and their pictures."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
try:
    import numpy as np
    from PIL import Image
    import visuals
except ModuleNotFoundError as e:
    if e.name not in ("numpy", "PIL"):
        raise
    visuals = None


class Smoke(unittest.TestCase):
    def test_rules_and_lists(self):
        cc = shutil.which("clang", path=os.environ.get("BOOTHUSH_ARM_LLVM_BIN")) or shutil.which("cc")
        if not cc:
            self.skipTest("requires a host C compiler")
        for driven, options in (("rear", []), ("front", ["-DFRONT_DRIVE"])):
            with self.subTest(driven=driven), tempfile.TemporaryDirectory() as temp:
                exe = Path(temp) / "smoke.exe"
                cmd = [cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-ftrapv", *options,
                       "-I", ROOT / "src", ROOT / "tests/smoke.c", "-o", exe]
                cmd += ["-lm"]*(os.name != "nt")
                flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                subprocess.run(cmd, cwd=temp, timeout=30, check=True, creationflags=flags)
                subprocess.run([exe], cwd=temp, timeout=10, check=True, creationflags=flags)

    @unittest.skipUnless(visuals, "requires NumPy and Pillow")
    def test_cloud_over_the_street(self):
        """A quarter of the page with the lamps: 32 steps of light, and dark all around, so nobody sees the edge of the picture."""
        idx = SimpleNamespace(require=lambda name: Image.new("RGB", (64, 64), (90, 90, 90)))
        pixels, table = visuals.effects(idx, [])
        page = np.frombuffer(pixels, np.uint8).reshape(256, 256)
        cloud = page[128:, 128:]
        self.assertEqual((len(table), cloud.max()), (512, 31))
        self.assertGreater(len(np.unique(cloud)), 24)
        for edge in (cloud[0], cloud[-1], cloud[:, 0], cloud[:, -1]):
            self.assertFalse(edge.any())
        middle = cloud[32:96, 32:96].mean()
        self.assertTrue(8 < middle < 26, middle)
        # The rest of the page is the same as with a car there, which only the board without the PowerVR cars has.
        body = np.zeros(4096//2+5*176*104+176*104, "<u2")
        body[4096//2+5*176*104:] = 0x8000 | 20 | 8 << 5 | 8 << 10
        other = np.frombuffer(visuals.effects(idx, [body.tobytes()]*2)[0], np.uint8).reshape(256, 256)
        self.assertEqual((page[:128] > 0).tolist(), (other[:128] > 0).tolist())
        self.assertTrue(other[160:224, 160:224].any())

    @unittest.skipUnless(visuals, "requires NumPy and Pillow")
    def test_clouds_on_the_car(self):
        """The last quarter of the VDP1's memory: two clouds of dots, each in three densities."""
        vram = visuals.saturn()
        self.assertEqual(len(vram), 1 << 19)
        pictures = np.frombuffer(vram, "<u2", count=6*64*64, offset=0x70000).reshape(6, 64, 64)
        self.assertFalse(any(vram[0x7c000:]) or any(vram[0x68000+2*128*44:0x70000]))
        for shape in range(2):
            thin, some, dense = (np.count_nonzero(picture) for picture in pictures[shape::2])
            self.assertTrue(200 < thin < some, (thin, some))
            self.assertTrue(thin < dense < some, (thin, dense, some))  # Of the first two, every other pixel only.
            self.assertGreater(2*dense, some)
            for picture in pictures[shape::2]:
                for edge in (picture[0], picture[-1], picture[:, 0], picture[:, -1]):
                    self.assertFalse(edge.any())
                # Grey dots that are lighter where the cloud is thick, with the bit that makes them count.
                dots = picture[picture > 0]
                self.assertTrue((dots >> 15).all())
                red, green, blue = (dots >> shift & 31 for shift in (0, 5, 10))
                self.assertTrue((red == green).all() and (green == blue).all() and red.min() >= 14 and red.max() <= 24)
        self.assertNotEqual(pictures[0].tobytes(), pictures[1].tobytes())


if __name__=="__main__":
    unittest.main()
