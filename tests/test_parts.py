# SPDX-License-Identifier: Apache-2.0
"""Separate performance parts give the same tune as the converter does. Made-up cars only."""
from pathlib import Path
import random
import re
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import convert
import demo
import garage as g
import parts
from chassis import FIELDS, Levels
from powertrain import compile_record


def guest_macros():
    """What a race program calls the words of its tune, in the memory of a test."""
    road, _, _ = convert.fixture()
    code = g.guest_header(road, dict(course="1001", split1_q24=100, split2_q24=200))
    lines = [line for line in code.splitlines() if re.match(r"#define (NSFU_|drive_|CAR_\w*(TUNE|CHASSIS))", line)]
    return re.sub(r"\(const int \*\)(\d+)", lambda m: f"(const int *)(memory+{(int(m[1])-g.TUNE)//4})",
                  "\n".join(lines)).replace(f"CAR_TUNE {g.TUNE}", "CAR_TUNE memory")+"\n"


class Parts(unittest.TestCase):
    @unittest.skipUnless(shutil.which("clang") or shutil.which("cc"), "needs a C compiler for this PC")
    def test_every_mix_equals_the_converter(self):
        draw = random.Random(4)
        mixes = [0, 1, 2, 3, *(draw.randrange(4, 1 << 18) for _ in range(300))]
        for car in demo.CARS:
            record = demo.record(car)
            with self.subTest(car=car), TemporaryDirectory() as tmp:
                exe = Path(tmp)/"parts.exe"
                (Path(tmp)/"car.h").write_text(guest_macros(), encoding="ascii")
                table = parts.tables(record)
                (Path(tmp)/"parts.bin").write_bytes(table)
                subprocess.run([shutil.which("clang") or "cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-I", tmp,
                                "-I", ROOT/"src", ROOT/"tests/parts.c", "-o", exe], check=True, timeout=60)
                out = subprocess.run([exe, Path(tmp)/"parts.bin", *map(str, mixes)], capture_output=True, text=True,
                                     check=True, timeout=60).stdout.splitlines()
                for mix, line in zip(mixes, out, strict=True):
                    levels = mix if mix < 4 else Levels(*(mix >> 2*i & 3 for i in range(9)))
                    raw = g.tune_image(compile_record(record, levels)[0])
                    self.assertEqual(tuple(map(int, line.split())), struct.unpack(f"<{len(raw)//4}i", raw), levels)
                    if mix >= 4:
                        self.assertEqual(parts.fit(table, levels), raw)

    def test_rows_stay_within_a_sector(self):
        for size in (parts.ENGINE_ROW, parts.CHASSIS_ROW):
            self.assertEqual(2048 % size, 0)
        self.assertEqual(parts.BYTES % 2048, 0)
        self.assertLessEqual(4*len(FIELDS), parts.CHASSIS_ROW)
        self.assertEqual([levels.weight for levels in parts.mixes(parts.CHASSIS)][:5], [0, 1, 2, 3, 0])


if __name__ == "__main__":
    unittest.main()
