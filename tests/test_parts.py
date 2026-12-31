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
from chassis import FIELDS, UNIQUE, Levels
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
        parts_of = Levels._fields
        special = sum(1 << 18+i for i, name in enumerate(parts_of) if name in UNIQUE)
        # The four tunes, mixes of levels, mixes with some unique parts, and each one alone.
        mixes = [0, 1, 2, 3, *(draw.randrange(4, 1 << 18) for _ in range(150)), *(draw.randrange(4, 1 << 27) & (special | 0x3ffff) for _ in range(300)),
                 *(1 << 18+i for i, name in enumerate(parts_of) if name in UNIQUE)]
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
                    unique = [name for i, name in enumerate(parts_of) if mix >> 18+i & 1]
                    raw = g.tune_image(compile_record(record, levels, unique)[0])
                    self.assertEqual(tuple(map(int, line.split())), struct.unpack(f"<{len(raw)//4}i", raw), (levels, unique))
                    if mix >= 4:
                        self.assertEqual(parts.fit(table, levels, unique), raw)

    def test_rows_stay_within_a_sector(self):
        for size in (parts.ENGINE_ROW, parts.CHASSIS_ROW):
            self.assertEqual(2048 % size, 0)
        self.assertEqual(parts.BYTES % 2048, 0)
        self.assertLessEqual(4*len(FIELDS), parts.CHASSIS_ROW)
        for paths in (parts.ENGINE, parts.CHASSIS):
            rows = [parts.row(paths, levels, unique) for levels, unique in parts.mixes(paths)]
            self.assertEqual(rows, list(range(parts.count(paths))))
        self.assertEqual([levels.weight for levels, _ in parts.mixes(parts.CHASSIS)][:5], [0, 1, 2, 3, 0])

    def test_a_unique_part_helps(self):
        """Each of them makes a car better in its own way, whatever level it comes on top of."""
        def better(part, name, level):
            before, after = (g.tune_image(compile_record(record, Levels(**{part: level}), unique)[0]) for unique in ((), (part,)))
            at = (list(g.PARAMS)+[name for name, size in g.TABLES for _ in range(size)]+list(FIELDS)).index(name)
            values = [struct.unpack_from("<i", raw, 4*at)[0] for raw in (before, after)]
            return values[0] < values[1]

        for car in demo.CARS:
            record = bytearray(demo.record(car))
            for level in range(4):  # Brakes that do not lock the wheels.
                struct.pack_into("<f", record, 0x110+(0x6f0+16*level if level else 0x274), .19)
            for part, name in dict(weight="force_q8", engine="force_q8", turbo="force_q8", ecu="force_q8", nitrous="nitro_q8",
                                   tyres="GRIP_FRONT", brakes="BRAKE").items():
                for level in range(4):
                    self.assertTrue(better(part, name, level), (car, part, level))
            changed = [compile_record(record, 0, unique)[0] for unique in ((), ("gearbox",))]
            self.assertNotEqual(*changed)


if __name__ == "__main__":
    unittest.main()
