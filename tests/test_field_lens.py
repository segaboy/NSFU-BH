# SPDX-License-Identifier: Apache-2.0
"""Six independent TA lists, common focal length and wrapped projections."""
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
try:
    import numpy as np
    import grid
    import polygons
except ModuleNotFoundError as exc:
    if exc.name != "numpy":
        raise
    np = None


@unittest.skipUnless(np is not None, "field compiler requires NumPy")
class FieldLens(unittest.TestCase):
    def setUp(self):
        self.xyz = np.array([[-2,.75,0], [2,.75,0], [0,-.75,1.25]], float)
        self.tri = np.array([[0,1,2]])
        self.uv = np.arange(6).reshape(1,3,2)/8
        model = (self.xyz,self.tri,self.uv,np.full((1,3),0xffffffff))
        self.data,self.models = grid.pack([model]*4,bytes(grid.ATLAS))

    def test_lists(self):
        self.assertEqual(len(self.data),0x120000)
        self.assertEqual(len(self.models),6)
        colors = set()
        for i,model in zip([0,1,2,3,8,9], self.models):
            self.assertEqual(model["header"], 0x401fe0+i*0x10000)
            off = model["header"] - grid.BASE
            self.assertEqual(struct.unpack_from("<I",self.data,off)[0],0x8484000e)
            colors.add(struct.unpack_from("<I",self.data,off+32+24)[0])
        self.assertEqual(len(colors),3)
        self.assertEqual(struct.unpack_from("<I",self.data,0x470800-grid.BASE)[0],0x84840002)

    def test_same_pose(self):
        cc = shutil.which("clang",path=os.environ.get("BOOTHUSH_ARM_LLVM_BIN")) or shutil.which("cc")
        if not cc:
            self.skipTest("requires host C compiler")
        info = dict(lights=[[1,0,1],[0,1,1]],exhaust=[[0,0,0]],ground_z=0,
                    materials=["paint"],corner_normals=np.tile([-1,0,0],(1,3,1)))
        mesh,_ = polygons.pack(self.xyz,self.tri,self.uv,bytes(polygons.MODEL),info)
        with tempfile.TemporaryDirectory() as folder:
            tmp = Path(folder)
            exe = tmp/"projection.exe"
            polygons.optics(tmp/"optics.h")
            (tmp/"test.bin").write_bytes(mesh.ljust(grid.BASE-0x100000,bytes(1))+self.data)
            for back in ([],["-DNSFU_BACK"]):
                with self.subTest(back=bool(back)):
                    subprocess.run([cc,"-std=c11","-O2",*back,"-I",tmp,"-I",ROOT/"src",ROOT/"tests/field_lens.c",
                                    "-o",exe],cwd=tmp,check=True,timeout=30)
                    subprocess.run([exe],cwd=tmp,check=True,timeout=6)
