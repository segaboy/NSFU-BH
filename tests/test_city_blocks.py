# SPDX-License-Identifier: Apache-2.0
"""Public, synthetic street blocks. No disk image or converted game data."""
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import city


def wall(key=1, distance=10, base=-.8, roof=12):
    return 1, -1, key, [(distance, y, z, u, v) for y,v in ((roof,0),(base,1))
                        for z,u in ((-4.45,0),(4.45,1))]


class Blocks(unittest.TestCase):
    def test_corners_on_both_sides(self):
        blocks = [[wall(i,x), wall(i,-x)] for i,x in ((1,16),(2,12),(2,12))]
        street = city._architecture(blocks, [800]*3)
        blob = city._pack(street, {1:(1,0,0,15),2:(2,64,96,31)})
        self.assertEqual(len(blob), 3*580)
        for i,side in enumerate((1,-1)):
            start = 580 + 4 + 36*i
            page = struct.unpack_from("<I",blob,start)[0]
            a,b,c,d = struct.iter_unpack("<hhhBB",blob[start+4:start+36])
            self.assertEqual(page, 2)
            self.assertEqual(a,(side*1200,1200,-445,64,96))
            self.assertEqual(b,(side*1200,1200,445,95,96))
            self.assertEqual(c,(side*1315,-80,-29998,64,127))
            self.assertEqual(d,(side*1315,-80,side*1750,95,127))
            self.assertEqual(street[2][i][-1][3][2],side*12)
        self.assertEqual(blob[580+76:1160],bytes(504))

    def test_roof_setback_and_untouched_sign(self):
        sign = (1,-1,8,[(10,7,0,0,0)]*4)
        cards = city._architecture([[wall(1,8),wall(2,9,8,21),sign]], [840])[0]
        ground, roof = [r[-1] for r in cards[:2]]
        self.assertGreaterEqual(ground[0][0],10)
        self.assertGreaterEqual(roof[0][0],ground[0][0]+2)
        self.assertEqual(roof[0][0],roof[2][0])
        self.assertEqual(cards[2],sign)

    def test_lit_and_dark_windows_share_a_wall(self):
        # A front that changes from one picture to the other goes on without a corner.
        blocks = [[wall(1)], [wall(2)], [wall(2)]]
        for walls, corners in (({2: 1}, 0), (None, 2)):
            street = city._architecture(blocks, [800]*3, walls)
            exposed = [abs(points[3][2]) > abs(points[0][0]) for _, _, _, points in (row[0] for row in street)]
            self.assertEqual(sum(exposed), corners)

    def test_light_preserves_alpha_and_edges(self):
        tile = Image.new("RGBA",(4,4),(8,8,8,0))
        tile.paste((158,120,110,255),(1,1,3,3))
        out = np.array(city._lit_material(tile))
        np.testing.assert_array_equal(out[:,:,3], np.array(tile)[:,:,3])
        self.assertGreater(out[1,1,0],185)
        self.assertLess(out[0,0,2],20)

    def test_guest_commands(self):
        cc = shutil.which("clang",path=os.getenv("BOOTHUSH_ARM_LLVM_BIN")) or shutil.which("cc")
        if not cc:
            self.skipTest("requires a C compiler")
        blob = city._pack(city._architecture([[wall()],[]], [800,800]),{1:(0x7805000d,0,0,63,31)})
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder) / "city.c"
            exe = Path(folder) / "city.exe"
            src.write_text(HARNESS,encoding="ascii")
            for back in ([], ["-DNSFU_BACK"]):
                with self.subTest(back=bool(back)):
                    subprocess.run([cc,"-std=c11",*back,"-I",ROOT/"src",src,"-o",exe],cwd=folder,check=True,timeout=30)
                    subprocess.run([exe],cwd=folder,check=True,input=blob,timeout=10)


# Exercise the production packet generator on a single two-storey shop, once for each of the street programs.
# Count command types, corner draws and reflection requests independently.
HARNESS = r"""
#include <stdint.h>
#include <stdio.h>
#include <assert.h>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif
typedef struct { int16_t x,y,z; uint16_t uv; } Vertex;
typedef struct { unsigned page; Vertex v[4]; } Panel;
typedef struct { unsigned count; Panel panels[10]; unsigned look[10],own[10],boards,unused[33]; } Sector;
typedef struct { int x,z,h,w,dir,id,flags; } Ground;
static int center=320,horizon=190,inv[2048];
static int quads,faces,lights;
static unsigned command,wrong;
#define GP0 command
static struct { unsigned returns; } logbook;
#define JOB (&logbook)
#define EYE 260
static Sector data[2];
#define STREET data
#ifdef NSFU_BACK
enum { BACK=1 };
#else
enum { BACK=0 };
#endif
#define FACING(n) (BACK?-(n):(n))
static int bound(int x,int l,int r) {return x<l?l:x>r?r:x;}
static int mag(int x) {return x<0?-x:x;}
static int scale(int z) {return 400*25600/z;}
static int px(int cm,int s) {return cm*s/25600;}
static int row(int cm,int s) {return horizon+px(cm,s);}
#define RGB(x) (x)
#define pt(x,y) (x)
#define textured(color,page,clut,...) (wrong+=command!=0xe2000000||((page)&0xffff)!=0x0d||(clut)!=0x7805,++faces)
#define quad(...) (++quads)
static void store_light(int x,int y,int s,int style) {
    assert((BACK?x>0 && x<320:x>320 && x<640) && y>190 && s>0 && style==1);
    ++lights;
}
#include "architecture.h"
int main(void) {
#ifdef _WIN32
    _setmode(_fileno(stdin),_O_BINARY);
#endif
    for(int i=1;i<2048;++i) inv[i]=65536/i;
    assert(fread(data,sizeof(data),1,stdin)==1);
    // Whoever looks back has the shop on the other side, and its far end comes first.
    Ground g={0,3000,0,800,0,0,0};
    urban_city(&g,10);
    // The front and the glass come in two strips, for their near end is much taller than the other.
    assert(lights==1 && logbook.returns==1 && faces==5 && quads==5);
    assert(!wrong && command==0xe2000000);
    g.z=10400;
    urban_city(&g,3);
    assert(lights==1 && logbook.returns==1 && faces==6 && quads==5);
    g.z=3000; g.x=FACING(2600);
    urban_city(&g,10);
    assert(faces==6);
    return 0;
}
"""


if __name__=="__main__":
    unittest.main()
