# SPDX-License-Identifier: Apache-2.0
"""Test the PS1 mist and water fans without a window or private data."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class TestSpray(unittest.TestCase):
    def test_spray(self):
        bh = Path(os.environ.get("BOOTHUSH_ROOT") or os.environ.get("NSFU_BOOTHUSH")
                  or ROOT.parent / "boothush-nsfu-platform").resolve()
        cc = shutil.which("clang++", path=os.environ.get("BOOTHUSH_ARM_LLVM_BIN")) or shutil.which("c++")
        if not cc or not (bh / "src/board_ps1_gpu.h").is_file():
            self.skipTest("requires a C++20 compiler and BootHush PS1 source")
        flags = ["-static"] if os.name == "nt" else []
        with tempfile.TemporaryDirectory() as temp:
            exe = Path(temp) / "spray.exe"
            subprocess.run([cc, "-std=c++20", "-O2", *flags, "-I", ROOT / "src", "-I", bh / "src",
                            ROOT / "tests/spray.cpp", "-o", exe], cwd=temp, check=True, timeout=45)
            result=subprocess.run([exe], cwd=temp, capture_output=True, timeout=10,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self.assertEqual(result.returncode,0,result.stderr)
