# SPDX-License-Identifier: Apache-2.0
"""Per-car weight, tyres and brakes, on made-up cars only."""
from pathlib import Path
import struct
import sys
import unittest

sys.path[:0] = [str(Path(__file__).resolve().parents[1]/"scripts"), str(Path(__file__).resolve().parent)]
import chassis
from powertrain import compile_record
from test_powertrain import synthetic_car


def change(record, *fields):
    record = bytearray(record)
    for offset, value in fields:
        struct.pack_into("<f", record, 0x110+offset, value)
    return bytes(record)


class Chassis(unittest.TestCase):
    def test_synthetic_car_of_the_guest(self):
        per_step = 60/4096
        self.assertEqual(chassis.constants(1.0, 1.5, 640*per_step, 432*per_step, 2.0, 1, 12), chassis.synthetic())

    def test_values_follow_the_record(self):
        values = chassis.compile_chassis(synthetic_car())
        self.assertEqual(tuple(values), chassis.FIELDS)
        # 1.4 m of the 2.5 m wheelbase lies behind the centre of mass.
        self.assertEqual(values["SHARE_FRONT"], round(256*1.4/2.5))
        self.assertEqual(values["ARM_FRONT"], round(16384*1.1*.0174533))
        self.assertEqual(values["GRIP_FRONT"], round(.85*1.7*9.8*1.4/2.5/60*4096))
        self.assertEqual(values["GRIP_REAR"], round(.85*1.9*9.8*1.1/2.5/60*4096))
        self.assertEqual(values["DRIVE_REAR"], 128)
        self.assertEqual(values["BRAKE"], round(256*.95*.85*1.4*9.8))
        for axle in ("FRONT", "REAR"):
            self.assertEqual(values["HOLD_"+axle], round(65536/values["LEVER_"+axle]))

    def test_tyre_and_brake_limits(self):
        car = synthetic_car()
        base = chassis.compile_chassis(car)
        # A tyre that builds little side force never reaches its friction limit.
        soft = chassis.compile_chassis(change(car, (0xd8, .6), (0xf8, .6)))
        self.assertLess(soft["GRIP_FRONT"], base["GRIP_FRONT"])
        self.assertLess(soft["GRIP_REAR"], base["GRIP_REAR"])
        self.assertEqual(soft["BRAKE"], base["BRAKE"])
        # Sliding grip may pass holding grip a little. It only helps the brakes.
        sticky = chassis.compile_chassis(change(car, (0xe0, 2.0)))
        self.assertGreater(sticky["BRAKE"], base["BRAKE"])
        self.assertEqual(sticky["GRIP_FRONT"], base["GRIP_FRONT"])
        weak = chassis.compile_chassis(change(car, (0x274, .2)))
        self.assertEqual(weak["BRAKE"], round(256*.95*16*.2/.35))
        # A slower turning body has less leverage for the same push.
        heavy = chassis.compile_chassis(change(car, (0x160, 3.3)))
        self.assertLess(heavy["LEVER_REAR"], base["LEVER_REAR"])

    def test_tuning_level_selects_its_rows(self):
        car = synthetic_car()
        level = 2
        weight, tyres = (level+0x2a)*16, 0x40*level+0x570
        fields = [(weight, .9), (weight+4, .1), (weight+8, 2.0), ((level+0x6f)*16, .8),
                  (0x2a0+level*0x40+0x10, .25)]
        for axle in (tyres, tyres+0x20):
            fields.extend((axle+4*i, x) for i, x in enumerate((12, 1, 1, 2.1, 1.7)))
        tuned = chassis.compile_chassis(change(car, *fields), level)
        self.assertEqual(tuned["SHARE_FRONT"], round(256*1.5/2.5))
        self.assertEqual(tuned["GRIP_FRONT"], round(.85*2.1*9.8*1.5/2.5/60*4096))
        self.assertEqual(tuned["DRIVE_REAR"], 64)
        self.assertEqual(tuned["BRAKE"], round(256*.95*.85*1.7*9.8))

    def test_unlikely_data(self):
        car = synthetic_car()
        for offset, value in ((0x10, float("nan")), (0x10, -1.5), (0x70, 1.3), (0xdc, 0), (0xe0, 5), (0xd4, 0),
                              (0x110, 0), (0x114, 40), (0x160, -1), (0x1c0, 1.5), (0x274, 0), (0x20, 9)):
            with self.subTest(offset=hex(offset), value=value), self.assertRaises(ValueError):
                chassis.compile_chassis(change(car, (offset, value)))
        with self.assertRaises(ValueError):
            chassis.compile_chassis(car, 4)
        with self.assertRaises(ValueError):
            chassis.compile_chassis(car[:-1])

    def test_header_carries_every_constant(self):
        header, _ = compile_record(synthetic_car())
        for line in chassis.defines(chassis.compile_chassis(synthetic_car())):
            self.assertIn(line+"\n", header)


if __name__ == "__main__":
    unittest.main()
