"""Launch, upshifts and class for the drag strip, from synthetic cars. No game data needed."""
from pathlib import Path
import re
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from powertrain import compile_record


def car(split=.5, torque=.25):
    """A synthetic two-speed car with a flat torque curve."""
    record = bytearray(0xc90)

    def write(offset, *values):
        struct.pack_into(f"<{len(values)}f", record, 0x110 + offset, *values)

    write(0x10, 1.2, .7, 0, 0, .35)
    write(0x70, -1.3, .7, 0, 0, .35)
    write(0xd0, 12, 1, 1, 1.8, 1.4)
    write(0xf0, 12, 1, 1, 1.8, 1.4)
    write(0x110, 1, 4.2, 1.7, 1.2)
    write(0x160, 2)
    write(0x274, .4)
    write(0x1b0, .5, 0, 3.5, 3.5, split)
    struct.pack_into("<i", record, 0x110 + 0x1c8, 2)
    write(0x1d8, 3, 1.5)
    write(0x1f0, 1000, 7000, 9000)
    write(0x200, *([torque] * 9))
    write(0x260, .0003)
    write(0x270, 1)
    return record


def targets(record, tune=0):
    header, _ = compile_record(record, tune)
    row, = re.findall(r"^static const int drive_target_rpm\[\] = \{([\d,]+)\};$", header, re.M)
    rating, = re.findall(r"^#define NSFU_DRAG_CLASS (\d)$", header, re.M)
    return list(map(int, row.split(","))), int(rating)


class TestDragTuning(unittest.TestCase):
    def test_drive_rows_and_fallback(self):
        # With constant torque, no taller gear wins before redline.
        for split, launch in ((.1, 4000), (.2, 4800), (.8, 4800), (.9, 4400)):
            with self.subTest(split=split):
                self.assertEqual(targets(car(split))[0], [launch, 6900, 7000])

    def test_torque_crossing(self):
        # Torque falls from 1 at 4000 to 0 at 5000. At 4500 wheel torque
        # ties, so the first strictly better 50 RPM step is 4550.
        record = car(torque=0)
        struct.pack_into("<4f", record, 0x110 + 0x224, 1, 1, 1, 1)
        self.assertEqual(targets(record)[0], [4800, 4550, 7000])

    def test_performance_classes(self):
        for rating, torque in enumerate((.5, .4, .3, .2)):
            with self.subTest(torque=torque):
                self.assertEqual(targets(car(torque=torque))[1], rating)

    def test_upgraded_car(self):
        # Level 1 brings its own gearbox, more revs and a third more torque.
        record = car()

        def write(offset, *values):
            struct.pack_into(f"<{len(values)}f", record, 0x110 + offset, *values)

        write(0x2b0, .9, 0, 2)
        write(0x2e0, .4, 0, 3.5, 3.5, .5)
        write(0x308, 3, 2, 1.5)
        write(0x3a0, 0, 300, 300, 0, *([.05] * 9))
        write(0x460, 0, 200, 200)
        write(0x520, *([.03] * 9))
        write(0x5b0, 12, 1, 1, 1.8, 1.4)
        write(0x5d0, 12, 1, 1, 1.8, 1.4)
        write(0x700, .4)
        rpm, rating = targets(record, 1)
        self.assertEqual(rpm, [round((1000+.4*6500)*1.2), 7400, 7400, 7500])
        self.assertLess(rating, targets(record)[1])

    def test_invalid_records(self):
        with self.assertRaises(ValueError):
            compile_record(car()[:-1])
        record = car()
        record[0xc54] = 1
        with self.assertRaises(ValueError):
            compile_record(record)
        for offset, value in ((0x1b0, float("nan")), (0x1b0, -1), (0x1b0, 1.01),
                              (0x1d8, 0), (0x1f4, float("inf"))):
            with self.subTest(offset=offset, value=value):
                record = car()
                struct.pack_into("<f", record, 0x110 + offset, value)
                with self.assertRaises(ValueError):
                    compile_record(record)


if __name__ == "__main__":
    unittest.main()
