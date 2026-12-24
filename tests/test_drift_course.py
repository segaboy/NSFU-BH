# SPDX-License-Identifier: Apache-2.0
"""Synthetic drift route and zone records. No installed game data required."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import convert


class DriftCourse(unittest.TestCase):
    def setUp(self):
        self.points = [complex(i*8,0) for i in range(16)]+[complex(i*8,40) for i in reversed(range(16))]
        self.block = bytearray(struct.pack("<II",0x3414a,4*180))
        for i in (4,2,3,1):
            row=bytearray(180)
            struct.pack_into("<i20xi",row,0,6,0 if i%2 else -1)
            x=8*i
            struct.pack_into("<i8f",row,0x38,4,x-2,-2,x-2,2,x+2,2,x+2,-2)
            struct.pack_into("<i12xi",row,0x94,i*10,i*30)
            self.block.extend(row)

    def test_order_and_lap_values(self):
        self.assertEqual(convert.drift_zones(self.block,self.points),
                         [(2048*i,10*i,30*i) for i in range(1,5)])

    def test_other_zones(self):
        """Another kind of zone, and one for the other direction. The first row is the last zone of the lap."""
        for offset in (0,24):
            raw=bytearray(self.block)
            struct.pack_into("<i",raw,8+offset,1)
            self.assertEqual([row[1] for row in convert.drift_zones(raw,self.points)],[10,20,30])

    def test_a_zone_on_the_start_line(self):
        """It is the last one of the lap, also a little before the line. Behind the line it is the first one."""
        for x, distance, points in ((0,8*32*256-1,[10,20,30,40]),(-.001,8*32*256-1,[10,20,30,40]),(1,256,[40,10,20,30])):
            with self.subTest(x=x):
                raw=bytearray(self.block)
                struct.pack_into("<8f",raw,8+0x3c,x-2,-2,x-2,2,x+2,2,x+2,-2)
                rows=convert.drift_zones(raw,self.points)
                self.assertEqual([row[1] for row in rows],points)
                self.assertIn(distance,[row[0] for row in rows])

    def test_invalid_or_missing_zones(self):
        for offset,fmt,value in [(56,"i",9),(60,"f",float("nan")),(148,"i",-1),(164,"i",100001)]:
            with self.subTest(offset=offset):
                raw=bytearray(self.block)
                struct.pack_into("<"+fmt,raw,8+offset,value)
                with self.assertRaises(ValueError):
                    convert.drift_zones(raw,self.points)
        single = struct.pack("<II",0x3414a,180)+self.block[8:188]
        for raw in (self.block[:-1],self.block+self.block,single):
            with self.assertRaises(ValueError):
                convert.drift_zones(raw,self.points)
