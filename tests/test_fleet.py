# SPDX-License-Identifier: Apache-2.0
"""Synthetic coverage for distant vehicle charts and the private stock fleet."""
import json
import os
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import fleet
from fleet import art


LIMITS = (-2.21,2.12,.86,1.37)


def mounts():
    return np.array([(x,y,.13,0,.32,.22) for x in (-1.32,1.25) for y in (-.74,.74)])


class FleetTests(unittest.TestCase):
    def verify(self, model, tile):
        points,faces,uv,colors = model
        self.assertTrue(65<=len(points)<=88)
        self.assertTrue(110<=len(faces)<=145)
        self.assertEqual(points[:,2].min(),0)
        np.testing.assert_array_equal(np.unique(faces),np.arange(len(points)))
        cm = np.rint(points*100).astype(int)
        self.assertEqual(len(cm),len(np.unique(cm,axis=0)))
        self.assertTrue(np.all(np.any(fleet.mesh._cross(cm[faces]),axis=1)))
        self.assertEqual(uv.shape,(len(faces),3,2))
        local = uv*512-tile
        self.assertTrue(np.all((local>1)&(local<255)))
        self.assertEqual(colors.shape,(len(faces),3))
        self.assertTrue(np.all(colors>>24 == 255))

    def test_body_layout(self):
        wing = np.array([[-2.,-.64,.94],[-1.74,.64,1.21]])
        for i,car in enumerate(fleet.CARS):
            tile = np.array([i%2,i//2])*256
            self.verify(fleet._body(car,LIMITS,wing if i<3 else None,mounts(),tile),tile)

    def test_bad_mount(self):
        wheels = mounts()
        wheels[0,4] = .00001
        with self.assertRaisesRegex(ValueError,"degenerate"):
            fleet._body("GOLF",LIMITS,None,wheels,np.zeros(2))
        wheels[0,0] = -20
        with self.assertRaisesRegex(ValueError,"outside"):
            fleet._body("GOLF",LIMITS,None,wheels,np.zeros(2))

    def test_material_ownership(self):
        # Duplicate the same fascia patch in depth. The nearer license plate
        # material should win for either order of the two coplanar charts.
        vertices = np.zeros(6,dtype=art.VERTEX)
        vertices["p"] = [(x,y,z) for x in (-2.,-1.) for y,z in
                         ((-.81,.21),(.81,.21),(.0,1.04))]
        vertices["n"] = [-1,0,0]
        faces = np.array([[0,1,2,art.PLATE,0],[3,4,5,art.PAINT,0]])
        images = {art.PLATE:np.full((2,2,4),[251,14,170,255],np.uint8),
                  art.PAINT:np.zeros((2,2,4),np.uint8)}
        m = art.Model(vertices,faces,None,None,images,[])
        def project(f):
            return fleet._texture(m,"GOLF",0,LIMITS,f,0)
        first = project(faces)
        np.testing.assert_array_equal(first,project(faces[::-1]))
        np.testing.assert_array_equal(first[48,72],[251,14,170])
        self.assertFalse(np.array_equal(project(faces[1:]),first))

    @unittest.skipUnless(os.getenv("NSFU_TEST_DATA"),"requires private game data")
    def test_private_fleet(self):
        models,atlas,info = fleet.bake(Path(os.environ["NSFU_TEST_DATA"]))
        self.assertEqual(len(atlas),524288)
        self.assertEqual(len(models),4)
        self.assertEqual(json.loads(json.dumps(info,allow_nan=False)),info)
        self.assertEqual(tuple(c["car"] for c in info["cars"]),fleet.CARS)
        packed = np.frombuffer(atlas,"<u2").reshape(512,512)
        self.assertTrue(np.all(packed>=32768))
        charts = set()
        for i,(model,meta) in enumerate(zip(models,info["cars"],strict=True)):
            x,y = i%2*256,i//2*256
            self.verify(model,np.array([x,y]))
            self.assertGreater(meta["source_faces"],meta["faces"])
            self.assertEqual(meta["vertices"],len(model[0]))
            self.assertEqual(meta["faces"],len(model[1]))
            fascia = packed[y+1:y+95,x+1:x+153]
            lamp = ((fascia>>10)&31)>26
            dark = ((fascia>>5)&31)<17
            self.assertGreater(np.count_nonzero(lamp&dark),48)
            self.assertGreater(len(np.unique(fascia)),85)
            charts.add(fascia.tobytes())
        self.assertEqual(len(charts),4)


if __name__=="__main__":
    unittest.main()
