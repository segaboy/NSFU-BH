# SPDX-License-Identifier: Apache-2.0
"""Synthetic geometry checks for the four-car rear camera."""
from pathlib import Path
from struct import pack_into
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from mirror import rear_samples


def sample(*cars, bend=0):
    ram = bytearray(424)
    program = bytearray(32*8)
    pack_into("<II", ram, 128, 0, 32)
    pack_into("<h", program, 31*8, bend)
    for i, (gap,lane) in enumerate(cars):
        pack_into("<ii", ram, 360+16*i, -round(gap*256), round(lane*256))
    return rear_samples(ram, program)


class RearField(unittest.TestCase):
    def test_ahead_near_and_far(self):
        self.assertEqual(sample((-1,0),(.99,0),(121,0),(12,900)), (set(),{}))
        lights, roofs = sample((120,0))
        self.assertEqual(lights, {(63,11),(65,11)})
        self.assertEqual({r[0] for r in roofs.values()}, {0})

    def test_vehicle_colors_and_occlusion(self):
        lights, roofs = sample((9,-8),(9,-3),(9,3),(9,8))
        self.assertEqual(len(lights),24)
        self.assertEqual(len({c for _,c in roofs.values()}),4)
        self.assertEqual({r[0] for r in roofs.values()}, {0,1,2,3})
        self.assertEqual(sample((9,0),(10,0)), sample((9,0)))
        self.assertEqual(sample((10,0),(9,0)), sample((0,0),(9,0)))

    def test_traffic_crosses_line(self):
        ram=bytearray(488)
        program=bytearray(32*8)
        pack_into("<II",ram,128,0,32)
        for i in range(6):
            pack_into("<ii",ram,392+16*i,0,0)
        pack_into("<ii",ram,392+16*5,(256-10)*256,0)
        lights,roofs=rear_samples(ram,program)
        self.assertTrue(lights)
        self.assertEqual({owner for owner,_ in roofs.values()},{5})

    def test_heading_and_clip(self):
        lights, _ = sample((12,0))
        curved, _ = sample((12,0),bend=128)
        self.assertEqual(curved,{(x+6,y) for x,y in lights})
        self.assertEqual(len(sample((12,-13))[0]),3)
        with self.assertRaises(ValueError):
            rear_samples(bytes(424),bytes(32*8))


if __name__=="__main__":
    unittest.main()
