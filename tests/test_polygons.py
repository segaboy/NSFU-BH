# SPDX-License-Identifier: Apache-2.0
"""Synthetic TA model. No game data or running emulator required."""
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
try:
    import numpy as np
    import polygons
except ModuleNotFoundError as error:
    if error.name != "numpy":
        raise
    np = None


@unittest.skipUnless(np is not None, "mesh compiler requires NumPy")
class ModelLayout(unittest.TestCase):
    def setUp(self):
        self.xyz = np.array([[-1,0,0],[1,0,0],[0,-1,1],[0,1,1]],float)
        self.tri = np.array([[0,1,2],[1,0,3]])
        self.uv = np.arange(12).reshape(2,3,2)/16
        self.info = dict(lights=[[1,0,1],[0,1,1]],exhaust=[[0,0,0]],ground_z=0,
                         materials=["paint","lamp"],corner_normals=np.tile([-1,0,0],(2,3,1)))
        self.atlas = bytes(polygons.MODEL)

    def pack(self):
        return polygons.pack(self.xyz,self.tri,self.uv,self.atlas,self.info)

    def test_seams_and_empty_dynamic_fields(self):
        data,info = self.pack()
        self.assertEqual(struct.unpack_from("<4I",data,polygons.MODEL),(7,2,1,0))
        self.assertEqual(len(data),polygons.STREAM+7*32)
        self.assertEqual(data[-32:],bytes(32))
        self.assertEqual(info["list_bytes"],224)
        at = polygons.MODEL+16+3*16
        for slots in ([0,4],[1,3],[2],[5]):
            size, = struct.unpack_from("<I",data,at+12)
            at += 16
            refs = struct.unpack_from(f"<{size}I",data,at)
            self.assertEqual([r & 65535 for r in refs],slots)
            self.assertTrue(all((r>>16)+31 < 96*64 for r in refs))
            at += size*4
        self.assertEqual(at,polygons.MODEL + info["model_bytes"])
        for k in range(6):
            cmd,x,y,z,u,v,base,offset = struct.unpack_from("<4I2f2I",data,polygons.STREAM+32*k)
            self.assertEqual(cmd,0xf0000000 if k%3==2 else 0xe0000000)
            self.assertEqual((x,y,z,base,offset),(0,)*5)
            self.assertEqual((u,v),tuple(self.uv.reshape(-1,2)[k]))

    def test_invalid_geometry(self):
        for array, bad in ((self.xyz,np.inf),(self.tri,4),(self.tri,-1),
                           (self.uv,np.nan),(self.uv,2.)):
            old = array.flat[0]
            array.flat[0] = bad
            with self.assertRaises(ValueError):
                self.pack()
            array.flat[0] = old
        self.info["exhaust"] = []
        with self.assertRaises(ValueError):
            self.pack()

    def test_the_dark_between_the_spokes_stays_dark(self):
        """The light brightens the picture of a rim, but what it adds to a black texel is little and nearly grey."""
        table = np.array(list(polygons.colours()), np.uint32).reshape(len(polygons.MATERIALS), 16, 64, 2)
        base, more = ((table[polygons.MATERIALS.index("metal"), :, :, k][..., None] >> [16, 8, 0] & 255).astype(int) for k in (0, 1))
        self.assertLess(more.max(), 50)
        self.assertLess(np.ptp(more, axis=-1).max(), 12)
        # A bright spoke still shows the lamps pass.
        self.assertGreater(np.ptp(200*base/255+more, axis=1).min(), 60)

    def test_lighting_stride(self):
        table = np.array([list(polygons.colours(paint)) for paint in polygons.PAINTS]).reshape(4,16*len(polygons.MATERIALS),64,2)
        self.assertTrue(np.array_equal(table[:,:,:32],table[:,:,32:]))
        self.assertTrue(np.all(table[:,:,:,0]>>24 == 255))
        self.assertGreaterEqual((table[:,:,:,1]>>8 & 255).min(), 4)  # Black would be see-through.
        self.assertEqual(len(set(table[:,21,0,0])),4)
