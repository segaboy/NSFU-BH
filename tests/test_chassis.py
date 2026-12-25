# SPDX-License-Identifier: Apache-2.0
"""Per-car weight, tyres and brakes, on made-up cars only."""
from pathlib import Path
import struct
import sys
import unittest

sys.path[:0] = [str(Path(__file__).resolve().parents[1]/"scripts"), str(Path(__file__).resolve().parent)]
import chassis
import demo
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
        self.assertEqual(values["SLIDE_REAR"], round(.85*1.4*9.8*1.1/2.5/60*4096))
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

    def test_suspension(self):
        # A tyre that carries less than twice as much when its load doubles.
        plain = change(synthetic_car(), *((tyre+i, x) for tyre in (0xd0, 0xf0) for i, x in ((4, .5), (8, .4))))
        level = 2
        springs, row = ((0x170, 0x190), 0x6e0+0x50*level)
        fields = [(0x18, -.15), (0x78, -.15), (row+0x40, .02), (row+0x44, .01), (row+0x48, .01)]
        for i, spring in enumerate(springs):
            fields.extend(((spring+4, 22), (spring+16, 5), (row+0x20*i+4, 34), (row+0x20*i+16, 9)))
        car, fitted = change(plain, *fields), chassis.Levels(suspension=level)
        # The springs of a car as delivered are part of its tyre values.
        stock = chassis.compile_chassis(car)
        self.assertEqual(stock, chassis.compile_chassis(plain))
        self.assertEqual(stock["LEAN"], 256)
        tuned = chassis.compile_chassis(car, fitted)
        # Roll stiffness 0.5*track²*(spring + 2*bar) and the height of the centre of mass.
        self.assertEqual(tuned["LEAN"], round(256*(.47/.5)*(22+2*5)/(34+2*9)))
        for axle in ("GRIP_FRONT", "GRIP_REAR"):
            self.assertGreater(tuned[axle], stock[axle])
            self.assertLess(tuned[axle], 1.1*stock[axle])
        self.assertEqual({k for k in stock if stock[k] != tuned[k]}, {"GRIP_FRONT", "GRIP_REAR", "LEAN"})
        # A stiff bar at one axle takes grip from it and gives some to the other one.
        front = chassis.compile_chassis(change(car, (row+16, 40)), fitted)
        self.assertLess(front["GRIP_FRONT"], tuned["GRIP_FRONT"])
        self.assertGreater(front["GRIP_REAR"], tuned["GRIP_REAR"])
        # Without springs in its record a car keeps its grip and its roll.
        self.assertEqual(chassis.compile_chassis(plain, fitted), stock)
        with self.assertRaises(ValueError):
            chassis.compile_chassis(change(car, (row+0x40, 1.5)), fitted)

    def test_every_part_changes_its_own_constants(self):
        car = demo.record("COUPE")
        stock = chassis.compile_chassis(car)
        tyres = {"GRIP_FRONT", "GRIP_REAR"}
        expected = dict(suspension=tyres|{"LEAN"}, tyres=tyres|{"BRAKE", "SLIDE_REAR"}, brakes=set(), engine=set(), turbo=set(),
                        nitrous=set(), ecu=set(), gearbox=set())
        for part, changed in expected.items():
            with self.subTest(part=part):
                tuned = chassis.compile_chassis(car, chassis.Levels(**{part: 3}))
                self.assertEqual({k for k in stock if stock[k] != tuned[k]}, changed)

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
