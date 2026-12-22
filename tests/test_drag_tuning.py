"""Synthetic stock powertrain inputs. No game data needed."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from drag_tuning import compile_drag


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


class TestDragTuning(unittest.TestCase):
    def test_drive_rows_and_fallback(self):
        # With constant torque, no taller gear wins before redline.
        for split, launch in ((.1, 4000), (.2, 4800), (.8, 4800), (.9, 4400)):
            with self.subTest(split=split):
                header, data = compile_drag(car(split))
                self.assertEqual(data["launch_rpm"], launch)
                self.assertEqual(data["target_rpm"], [launch, 6900, 7000])
                self.assertIn(f"#define DRAG_LAUNCH {launch}\n", header)
                self.assertIn(f"static const int drag_target[] = {{{launch},6900,7000}};", header)

    def test_torque_crossing(self):
        # Torque falls from 1 at 4000 to 0 at 5000. At 4500 wheel torque
        # ties, so the first strictly better 50 RPM step is 4550.
        record = car(torque=0)
        struct.pack_into("<4f", record, 0x110 + 0x224, 1, 1, 1, 1)
        self.assertEqual(compile_drag(record)[1]["target_rpm"], [4800, 4550, 7000])

    def test_performance_classes(self):
        for rating, torque in enumerate((.5, .4, .3, .2)):
            with self.subTest(torque=torque):
                header, data = compile_drag(car(torque=torque))
                self.assertEqual(data["performance_class"], rating)
                self.assertIn(f"#define DRAG_CLASS {rating}\n", header)

    def test_invalid_records(self):
        with self.assertRaises(ValueError):
            compile_drag(car()[:-1])
        record = car()
        record[0xc54] = 1
        with self.assertRaises(ValueError):
            compile_drag(record)
        for offset, value in ((0x1b0, float("nan")), (0x1b0, -1), (0x1b0, 1.01),
                              (0x1d8, 0), (0x1f4, float("inf"))):
            with self.subTest(offset=offset, value=value):
                record = car()
                struct.pack_into("<f", record, 0x110 + offset, value)
                with self.assertRaises(ValueError):
                    compile_drag(record)


if __name__ == "__main__":
    unittest.main()
