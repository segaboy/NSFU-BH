# SPDX-License-Identifier: Apache-2.0
"""Execute both corner-worker pairs with synthetic packets, without retail data."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import crew
import jag_gpu
import tom
import workers


class TestCoprocessors(unittest.TestCase):
    def test_hold_masks(self):
        self.assertEqual(tom.emit(True), tom.emit(False))
        for normal, held in ((jag_gpu.assemble(False), jag_gpu.assemble(True)),
                             (self.turn(0, False), self.turn(0, True))):
            self.assertEqual(len(normal), len(held))
            self.assertEqual(sum(a != b for a, b in zip(normal, held)), 1)

    @staticmethod
    def turn(port, held):
        job = next(j for j in workers.JOBS if j.link == "ps1")
        return workers._mips(job, port, False, gte=True, hold_gte=held)

    def test_pairs(self):
        bh = Path(os.environ.get("BOOTHUSH_ROOT") or os.environ.get("NSFU_BOOTHUSH")
                  or ROOT.parent / "boothush-nsfu-bh").resolve()
        archive = next((bh / "out" / d / "libmoira.a" for d in ("guest", "arm")
                        if (bh / "out" / d / "libmoira.a").is_file()), None)
        if not archive:
            self.skipTest("set BOOTHUSH_ROOT and build moira in out/guest or out/arm")
        cxx = shutil.which("clang++", path=os.environ.get("BOOTHUSH_ARM_LLVM_BIN")) or shutil.which("c++")
        if not cxx:
            self.skipTest("set BOOTHUSH_ARM_LLVM_BIN to a host C++ compiler directory")
        lock = json.loads((bh / "boards/idea0002-full-v13.lock.json").read_bytes())
        maps = {(m["master_id"], m["target_id"]): m for m in lock["address_maps"]}
        jag = maps[tom.M68K, "board.bridge_m68k_to_jaguar"]["base"]
        ps1 = maps["ps1.cpu_r3000a", "board.bridge_m68k_to_ps1"]["base"]
        header = f"constexpr uint32_t jag_port = {jag}, ps1_port = {ps1};\n"

        def array(name, data):
            return f"constexpr uint8_t {name}[] = {{{','.join(map(str, data))}}};\n"

        header += array("pace", crew.road68("pace", jag, False, vector=True))
        for held in (False, True):
            images = []

            def emit(name, data, target, **kwargs):
                self.assertEqual((name, target), ("avoidance.bin", tom.LOCAL))
                self.assertEqual(kwargs, dict(cpu_id=tom.GPU, entry_pc=jag_gpu.RAM))
                images.append(data)

            tom.install(maps, emit, "avoidance" if held else None)
            self.assertEqual(images, [jag_gpu.assemble(held)])
            header += array(f"avoidance{int(held)}", images[0])
            header += array(f"turn{int(held)}", self.turn(ps1, held))
        maps[tom.M68K, tom.GPU]["base"] += 4
        with self.assertRaises(ValueError):
            tom.install(maps, emit, None)
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "firmware.h").write_text(header, encoding="ascii")
            exe = Path(tmp) / "pairs.exe"
            subprocess.run([cxx, "-std=c++20", "-O2", "-Wall", "-Wextra", "-Werror",
                            "-I", tmp, "-I", bh / "src", "-isystem", bh / "third_party/moira",
                            ROOT / "tests/coprocessors.cpp", archive, "-o", exe, "-static"],
                           cwd=tmp, check=True, timeout=90)
            subprocess.run([exe], cwd=tmp, check=True, timeout=20)


if __name__ == "__main__":
    unittest.main()
