"""No retail data required. Construct a small original circuit and a two-speed test car."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import chassis
from convert import chunks, solid_key
from markers import race_gates
from powertrain import bake, compile_record, find_record, uniform


def block(tag, payload):
    return struct.pack("<II", tag, len(payload)+8) + bytes(8) + payload


def synthetic_car():
    record = bytearray(0xc90)
    record[:4] = b"FOAM"

    def write(offset, *values):
        struct.pack_into(f"<{len(values)}f", record, 0x110+offset, *values)

    # Wheels 1.1 m ahead of and 1.4 m behind the centre of mass, with their radius.
    write(0x10, 1.1, .7, 0, 0, .35)
    write(0x70, -1.4, .7, 0, 0, .35)
    write(0xd0, 12, 1, 1, 1.7, 1.4)
    write(0xf0, 12, 1, 1, 1.9, 1.4)
    write(0x110, 1.0, 4.2, 1.7, 1.2)
    write(0x160, 2.2)
    write(0x274, .45, .5, .5)
    write(0x1b8, 3.5, 3.5, .5)
    struct.pack_into("<i", record, 0x110+0x1c8, 2)
    write(0x1d0, -3, 0, 3, 1.4)
    write(0x1f0, 500, 7000, 8000)
    write(0x200, *([.19]*9))
    write(0x224, *([.04]*9))
    write(0x260, .0003)
    write(0x270, 1)
    write(0x67c, .4)
    return bytes(record)


def gates(*rows):
    raw = block(0x34146, b"".join(
        struct.pack("<8xI4xff24x", solid_key(name), x, y) for name, x, y in rows))
    meta = {}
    origin = race_gates(raw, chunks, solid_key, [0j, 100+0j, 100+100j, 100j],
                        [0, 100, 200, 300, 400], meta)
    return origin, meta


class TestPowertrain(unittest.TestCase):
    def test_shift_scan(self):
        record = synthetic_car()
        header, shifts = compile_record(find_record(block(0x34600, record), "FOAM"))
        # Constant torque never rewards a taller gear, upshift at redline - 100.
        self.assertEqual(shifts, [round(6900 * .35 * 3.6 / (3 * 3.5 * 9.5493))])
        self.assertIn("#define NSFU_GEARS 2", header)
        self.assertIn("1766,1766", header)  # (.19+.04) * 3 * 3.5 / .35 * 256
        self.assertEqual(uniform([0, 6, 12], .75), 9)
        self.assertEqual(uniform([0, 6, 12], 1.25), 12)
        self.assertEqual(uniform([0, 6, 12], -.25), 3)

    def test_unsafe_data(self):
        record = bytearray(synthetic_car())
        for raw in (block(0x34600, record)[:-1], block(0x34600, record[:-1]),
                    block(0x34600, record*2), block(0, record)):
            with self.assertRaises(ValueError):
                find_record(raw, "FOAM")
        for offset in (0x20, 0x110, 0x1b8, 0x1f0, 0x200, 0x260, 0x270):
            bad = bytearray(record)
            struct.pack_into("<f", bad, 0x110+offset, float("nan"))
            with self.assertRaises(ValueError):
                compile_record(bad)
        with self.assertRaises(ValueError):
            compile_record(record, 4)

    def test_reader_and_rebuild(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)/"data"
            source = data/"global/globalb.bun"
            dest = Path(tmp)/"out.h"
            source.parent.mkdir(parents=True)
            source.write_bytes(block(0x34600, synthetic_car()))
            a = bake(data, dest, "FOAM")
            self.assertEqual(a["header_sha256"], hashlib.sha256(dest.read_bytes()).hexdigest())
            self.assertEqual(a, bake(data, dest, "FOAM"))
            changed = bytearray(synthetic_car())
            struct.pack_into("<f", changed, 0x110+0x260, .0007)
            source.write_bytes(block(0x34600, changed))
            b = bake(data, dest, "FOAM")
            self.assertNotEqual(a["header_sha256"], b["header_sha256"])
            with self.assertRaises(ValueError):
                bake(data, data/"forbidden.h", "FOAM")
            with self.assertRaises(ValueError):
                bake(data, Path(tmp)/"wrong.txt", "FOAM")

    def test_an_old_package_keeps_its_car(self):
        """A build from an old package converts its car again. What was not there yet has to follow the old lines."""
        try:
            import converted
        except ImportError:
            self.skipTest("needs NumPy and Pillow")
        with tempfile.TemporaryDirectory() as tmp:
            data, root, out = (Path(tmp)/name for name in ("data", "package", "out"))
            for folder in (data/"Global", root/"garage", root/"diagnostics", out):
                folder.mkdir(parents=True)
            (data/"Global/GLOBALB.BUN").write_bytes(block(0x34600, synthetic_car()))
            (root/"checksums.json").write_text("{}")
            (root/"garage/index.json").write_text(json.dumps(dict(board="idea0002-full-v16")))
            for name in ("course.h", "course.manifest.json", "radar.h", "rear_art.h", "art.json"):
                (root/"diagnostics"/name).write_text("{}")
            path = root/"diagnostics/car.h"
            (root/"diagnostics/powertrain.json").write_text(json.dumps(bake(data, path, "FOAM")))
            lines = path.read_text().splitlines(True)
            names = "|".join(("DRAG_CLASS", *chassis.FIELDS))
            new = [line for line in lines if re.match(f"#define NSFU_({names}) |static const int drive_target_rpm", line)]
            self.assertEqual(len(new), 2+len(chassis.FIELDS))
            old = [line for line in lines if line not in new]
            path.write_text("".join(old), newline="\n")
            package = converted.Previous(root)
            package.headers(out, data)
            self.assertEqual((out/"car.h").read_text(), "".join(old+new))
            path.write_text("".join(old).replace("NSFU_IDLE 500", "NSFU_IDLE 501"), newline="\n")
            with self.assertRaisesRegex(ValueError, "does not match the cache"):
                package.headers(out, data)

    def test_markers_wrap(self):
        start, meta = gates((b"ForwardStartLine", -2, 50), (b"SplitTimeBoundary1", 50, -2),
                            (b"SplitTimeBoundary2", 50, 101))
        self.assertEqual(start, 350)
        self.assertEqual(meta["split1_q24"], 1 << 22)
        self.assertEqual(meta["split2_q24"], 3 << 22)
        self.assertEqual(meta["marker_rows"], 3)
        start, meta = gates((b"UnrecognizedMarker", 0, 0))
        self.assertEqual(start, 20)
        self.assertEqual(meta["split1_q24"], 5536481)
        with self.assertRaises(ValueError):
            gates((b"SplitTimeBoundary1", 0, 20))
        with self.assertRaises(ValueError):
            gates((b"ForwardStartLine", float("inf"), 0))

    def test_native_driving(self):
        bin_dir = os.environ.get("BOOTHUSH_ARM_LLVM_BIN")
        cc = shutil.which("clang", path=bin_dir) or shutil.which("cc")
        if not cc:
            self.skipTest("set BOOTHUSH_ARM_LLVM_BIN for the driving.c harness")
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp)/"driving.exe"
            header = Path(tmp)/"fixture.h"
            header.write_text(compile_record(synthetic_car())[0], encoding="ascii")
            for options in ([], ["-include", header.name]):
                with self.subTest(baked=bool(options)):
                    subprocess.run([cc, "-O2", "-std=c11", "-Wall", "-Wextra", "-Werror",
                                    "-I", ROOT/"src", *options, ROOT/"tests/driving.c", "-o", exe],
                                   cwd=tmp, check=True, timeout=30)
                    subprocess.run([exe], cwd=tmp, check=True, timeout=10, capture_output=True)


if __name__ == "__main__":
    unittest.main()
