# SPDX-License-Identifier: Apache-2.0
"""Check nitrous trail clipping, command budget and release after boost."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class BoostFX(unittest.TestCase):
    def test_light_trails(self):
        cc = shutil.which("clang", path=os.environ.get("BOOTHUSH_ARM_LLVM_BIN")) or shutil.which("cc")
        if not cc:
            self.skipTest("requires a host C compiler")
        with tempfile.TemporaryDirectory() as temp:
            exe = Path(temp) / "boost_fx.exe"
            cmd = [cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-ftrapv",
                   "-I", ROOT / "src", ROOT / "tests/boost_fx.c", "-o", exe]
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            subprocess.run(cmd, cwd=temp, timeout=30, check=True, creationflags=flags)
            subprocess.run([exe], cwd=temp, timeout=10, check=True, creationflags=flags)


if __name__=="__main__":
    unittest.main()
