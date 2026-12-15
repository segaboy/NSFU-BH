# SPDX-License-Identifier: Apache-2.0
"""Check 0.7 cornering and sprung motion independently of the renderer."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import powertrain


class Handling(unittest.TestCase):
    def exercise(self, retail=False):
        bindir = os.environ.get("BOOTHUSH_ARM_LLVM_BIN")
        cc = shutil.which("clang", path=bindir) or shutil.which("cc")
        if not cc:
            self.skipTest("requires a C compiler")
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            exe = home / "handling.exe"
            args = [cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                    "-I", ROOT / "src", "-DNSFU_PACK"]
            if retail:
                data = Path(os.environ["NSFU_TEST_DATA"])
                powertrain.bake(data, home / "car.h", "RX7")
                args.extend(["-include", "car.h"])
            subprocess.run([*args, ROOT / "tests/handling.c", "-o", exe],
                           cwd=home, check=True, timeout=30)
            subprocess.run([exe], cwd=home, check=True, timeout=10)

    def test_synthetic(self):
        self.exercise()

    @unittest.skipUnless(os.environ.get("NSFU_TEST_DATA"), "requires private game data")
    def test_stock_rx7(self):
        self.exercise(retail=True)


if __name__ == "__main__":
    unittest.main()
