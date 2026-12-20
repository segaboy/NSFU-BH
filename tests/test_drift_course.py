# SPDX-License-Identifier: Apache-2.0
"""Synthetic drift route and zone records. No installed game data required."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
try:
    import drift_course
except ModuleNotFoundError as exc:
    if exc.name not in ("PIL","numpy"):
        raise
    drift_course = None


@unittest.skipIf(drift_course is None,"requires the art converter dependencies")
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
        self.assertEqual(drift_course.zones(self.block,self.points),
                         [(2048*i,10*i,30*i) for i in range(1,5)])

    def test_invalid_or_missing_zones(self):
        for offset,fmt,value in [(0,"i",1),(24,"i",1),(56,"i",9),(60,"f",float("nan")),
                                 (148,"i",-1),(164,"i",100001)]:
            with self.subTest(offset=offset):
                raw=bytearray(self.block)
                struct.pack_into("<"+fmt,raw,8+offset,value)
                with self.assertRaises(ValueError):
                    drift_course.zones(raw,self.points)
        for raw in (self.block[:-1],self.block+self.block):
            with self.assertRaises(ValueError):
                drift_course.zones(raw,self.points)
