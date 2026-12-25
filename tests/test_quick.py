"""The options of a quick race and the statistics, compiled for this computer."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Quick(unittest.TestCase):
    def test_rules(self):
        cc = shutil.which("clang", path=os.environ.get("BOOTHUSH_ARM_LLVM_BIN")) or shutil.which("cc")
        if not cc:
            self.skipTest("requires a host C compiler")
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder)/"quick.exe"
            subprocess.run([cc, "-O2", "-std=c11", "-Wall", "-Wextra", "-Werror", "-I", ROOT/"src", ROOT/"tests/quick.c", "-o", exe],
                           cwd=folder, check=True, timeout=30)
            subprocess.run([exe], cwd=folder, timeout=10, check=True)


if __name__ == "__main__":
    unittest.main()
