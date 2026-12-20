# SPDX-License-Identifier: Apache-2.0
"""Exercise the ARM60 scorer against the pinned drift reference cases."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DriftScoring(unittest.TestCase):
    def test_source_scorer(self):
        cc = shutil.which("clang", path=os.environ.get("BOOTHUSH_ARM_LLVM_BIN")) or shutil.which("cc")
        if not cc:
            self.skipTest("requires a C compiler")
        with tempfile.TemporaryDirectory() as temp:
            exe = Path(temp) / "drift_score.exe"
            cmd = [cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-ftrapv",
                   "-I", ROOT / "src", ROOT / "tests/drift_score.c", "-o", exe]
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            subprocess.run(cmd, cwd=temp, check=True, timeout=30, creationflags=flags)
            subprocess.run([exe], cwd=temp, check=True, timeout=10, creationflags=flags)


if __name__ == "__main__":
    unittest.main()
