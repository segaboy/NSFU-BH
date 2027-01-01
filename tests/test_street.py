# SPDX-License-Identifier: Apache-2.0
"""Run the whole ST018 street pass on a synthetic road and read its packets."""
from collections import Counter
from itertools import groupby
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SIZES = {0: 1, 0x20: 4, 0x28: 5, 0x2c: 9, 0x2d: 9, 0x2e: 9, 0x02: 3, 0xe1: 1, 0xe2: 1, 0xe5: 1, 0xe6: 1}
# Packet words hold blue, green and red.
ROAD, KERB, BARRIER, SIDE_STREET, GROUND = 0x8a, 0x817977, 0xffffff, 0x615d60, 0x3c3d42
RAIL = 0x988c83

HARNESS = r"""
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
static uint32_t memory[0x80000], sink[0x4000], cmds[65536];
static unsigned words;
#define BASE ((uintptr_t)memory)
#define PS1_GPU_BASE ((uintptr_t)sink)
#define PVR2_BASE ((uintptr_t)sink)
#define PVR2_VRAM_BASE ((uintptr_t)sink)
#define ARM60_TIMER_US ((uintptr_t)sink)
#include "board.h"
#undef GP0
#define GP0 cmds[words++]
struct Route { int16_t bend,slope,width; uint16_t scenery; };
static uint8_t sectors[580*64];
#define SATURN_LOW_BASE ((uintptr_t)sectors)
#include "downtown.h"
int main(int argc,char **argv) {
#ifdef NSFU_BACK
    focal=400;
#endif
    if(argc>3) {
        // One street wall, or an upper tier, straight ahead on the right.
        inv=(const int *)(BASE+0x2000);
        for(int i=0;i<2048;i++) ((int *)inv)[i]=65536/(i?i:1);
        center=320; horizon=207;
        Panel *p=((Sector *)sectors)->panels;
        ((Sector *)sectors)->count=1;
        int base=atoi(argv[3]);
        for(int k=0;k<4;k++) p->v[k]=(Vertex){900,k<2?base+1200:base,k&1?445:-445,UV(k&1?63:0,k<2?0:63)};
        p->v[2].z=-30000; p->v[3].z=1200;
        if(argc>4 && *argv[4]=='s') { p->v[0].x=p->v[1].x=2500; p->v[2].x=p->v[3].x=2615; }  // a shop behind the pavement
        if(argc>4 && *argv[4]=='l') { for(int k=0;k<4;k++) p->v[k].x=-900; p->v[3].z=-1200; }  // on the left
        if(argc>4 && (*argv[4]=='p' || *argv[4]=='t')) {  // a plain wall, or one whose picture lies on its side
            for(int k=0;k<4;k++) p->v[k].z=k&1?400:-400;
            if(*argv[4]=='t') for(int k=0;k<4;k++) p->v[k].uv=UV(k<2?0:63,k&1?63:0);
        }
        if(argc>4 && *argv[4]=='b') {  // a board across the street
            for(int k=0;k<4;k++) { p->v[k].x=k&1?600:-600; p->v[k].z=0; }
            ((Sector *)sectors)->boards=1;
        }
        p->page=argc>5?strtoul(argv[5],0,16):0xe2000000;
        ((Sector *)sectors)->look[0]=0x7d400000|0x8c;
        GP0=OFFSET;
        urban_city(&(Ground){0,atoi(argv[1]),0,800,0,0,atoi(argv[2])},10);
        reflections();
        for(unsigned i=0;i<words;i++) printf("%08x\n",cmds[i]);
        return 0;
    }
    struct Route *path=(struct Route *)(BASE+0x1000);
    int *table=(int *)(BASE+0x2000);
    for(int i=0;i<2048;i++) table[i]=65536/(i?i:1);
    // A bend, a crest and a street that narrows by a third in one sector. Or steep hills.
    const char *steep=getenv("STEEP");
    for(int i=0;i<64;i++) path[i]=(struct Route){i>20&&i<34?90:0,steep?atoi(steep):i>40?30:-10,i%9<5?1000:660,3};
    int rise;
    if(getenv("GAP") && sscanf(getenv("GAP"),"%d:%d:%d",&JOB->gap,&JOB->gaps,&rise)==3) {
        // Four sectors up, and behind the gap the road goes on where it was.
        for(int i=0;i<4;i++) path[JOB->gap-4+i].slope+=rise;
        for(int i=0;i<JOB->gaps;i++) path[JOB->gap+i].slope-=4*rise/JOB->gaps;
        if(getenv("CLOSED")) JOB->gaps=0;
    }
    if(getenv("TURNED")) {
        // The same road the other way.
        struct Route old[64];
        for(int i=0;i<64;i++) old[i]=path[i];
        for(int i=0;i<64;i++) path[i]=(struct Route){-old[63-i].bend,-old[63-i].slope,old[(64-i)&63].width,3};
        if(JOB->gaps) JOB->gap=64-JOB->gap-JOB->gaps;
    }
    if(getenv("TILT")) JOB->tilt=atoi(getenv("TILT"));
    JOB->road=0x1000; JOB->inverse=0x2000; JOB->count=64; JOB->phase=2;
    JOB->distance=atoi(argv[1]); JOB->segment=(JOB->distance>>11)&63;
    JOB->lateral=atoi(argv[2]); JOB->camera_x=320; JOB->camera_y=steep?190:207;
    JOB->eye_distance=JOB->distance; JOB->eye_lateral=JOB->lateral; JOB->eye_segment=JOB->segment; JOB->focal=400;
    if(getenv("FOCAL")) JOB->focal=atoi(getenv("FOCAL"));
    if(getenv("VIEW")) JOB->view=atoi(getenv("VIEW"));
    if(getenv("MARK")) JOB->mark=0xe6000001;
    if(getenv("BACK")) JOB->camera_z=atoi(getenv("BACK"));
    for(int i=0;i<6;i++) JOB->scene[i].speed=-1;
    project();
    for(unsigned i=0;i<words;i++) printf("%08x\n",cmds[i]);
    return words>=65536;
}
"""


def packets(stream):
    """The commands with the corners where they are on the screen. The GPU adds its offset to each of them."""
    i, move = 0, (0, 0)
    while i < len(stream):
        code = stream[i] >> 24
        packet = stream[i:i+SIZES[code]]
        i += SIZES[code]
        if code == 0xe5:
            move = [(packet[0] >> bits & 2047 ^ 1024)-1024 for bits in (0, 11)]
            continue
        if code >> 5 == 1:  # Every other word of a textured shape is a place in its picture.
            for k in range(1, len(packet), 2 if code & 4 else 1):
                x, y = (at+by & 0xffff for at, by in zip(xy(packet[k]), move))
                packet[k] = x | y << 16
        yield packet
    assert i == len(stream)


def xy_word(x, y):
    return x | y << 16


def xy(word):
    return tuple((v & 0xffff ^ 0x8000)-0x8000 for v in (word, word >> 16))


class Street(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cc = shutil.which("clang", path=os.getenv("BOOTHUSH_ARM_LLVM_BIN")) or shutil.which("cc")
        if not cc:
            raise unittest.SkipTest("requires a C compiler")
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        source, cls.exe = (Path(cls.folder.name)/n for n in ("street.c", "street.exe"))
        source.write_text(HARNESS, encoding="ascii")
        cls.back = cls.exe.with_name("back.exe")  # The program for the look back.
        for exe, option in ((cls.exe, "-UNSFU_BACK"), (cls.back, "-DNSFU_BACK")):
            subprocess.run([cc, "-std=gnu11", "-O1", "-DNSFU_PACK", "-DNSFU_AUX19", "-DNSFU_TA", "-DNSFU_CITY",
                            "-DNATIVE_480", option, "-I", ROOT/"src", source, "-o", exe], check=True, timeout=60)
        cls.scenes = [cls.scene(step*2048+step*331, (step % 5-2)*400) for step in range(48)]

    @classmethod
    def words(cls, distance, lateral, program=None, **setting):
        out = subprocess.run([program or cls.exe, str(distance), str(lateral)], check=True, capture_output=True, text=True,
                             timeout=10, env={**os.environ, **{name: str(value) for name, value in setting.items()}}).stdout
        return [int(word, 16) for word in out.split()]

    @classmethod
    def scene(cls, distance, lateral, program=None, **setting):
        return list(packets(cls.words(distance, lateral, program, **setting)))

    def test_no_corner_needs_a_sign(self):
        """The offset of the GPU makes the clamps short. The ARM60 draws its instruments without it."""
        for step in range(0, 48, 5):
            stream = self.words(step*2048+step*331, (step % 5-2)*400)
            offsets = [word for word in stream if word >> 24 == 0xe5]
            self.assertEqual(offsets, [0xe5000000 | -185 & 2047 | (-12 & 2047) << 11, 0xe5000000])
            self.assertEqual(stream[-1], offsets[-1])
        corners = [xy(p[k]) for scene in self.scenes for p in scene if p[0] >> 29 == 1
                   for k in range(1, len(p), 2 if p[0] >> 24 & 4 else 1)]
        self.assertTrue(all(-185 <= x <= 830 and -12 <= y <= 498 for x, y in corners))
        self.assertGreater(sum(x < 0 or y < 0 for x, y in corners), 100)

    def test_mark_for_the_blur(self):
        """The word that the ARM60 leaves for the chip goes to it behind the empty picture, and so behind what the walls send before."""
        for program in (self.exe, self.back):
            plain, marked = (self.words(5*2048, 100, program, **setting) for setting in ({}, dict(MARK=1)))
            at = plain.index(0x02000000)
            self.assertEqual(marked[at:at+5], [0x02000000, 0, xy_word(640, 480), 0xe1000200, 0xe6000001])
            self.assertEqual([i for i, pair in enumerate(zip(plain, marked, strict=True)) if pair[0] != pair[1]], [at+4])

    def test_lane_dash_always_lies_on_an_edge(self):
        checked = 0
        for scene in self.scenes:
            for p in scene:
                if p[0] >> 24 != 0x2c or p[4] >> 16 != ROAD or p[0] & 0xffffff in (BARRIER, SIDE_STREET):
                    continue
                u = [p[k] & 255 for k in (2, 6)]
                if min(u) or max(u) < 255:  # part of a split lane
                    checked += 1
                    self.assertFalse(min(u) < 120 and max(u) > 136, u)
                elif abs(xy(p[5])[0]-xy(p[1])[0]) > 41:
                    self.fail("a wide lane bends its dash across two triangles")
        self.assertGreater(checked, 1000)

    def test_barriers_stand_on_the_kerb(self):
        seen = 0
        for scene in self.scenes:
            for i, p in enumerate(scene):
                if p[0] & 0xffffff != BARRIER:
                    continue
                kerb = next(q for q in reversed(scene[:i]) if q[0] & 0xffffff == KERB)
                self.assertEqual((p[5], p[7]), (kerb[1], kerb[3]))
                self.assertLessEqual(xy(p[1])[1], xy(p[5])[1])
                seen += 1
        self.assertGreater(seen, 40)

    def test_barrier_runs_on_past_the_camera(self):
        """The sector behind the lens must carry on the barrier it belongs to."""
        checked = 0
        for step in range(128):
            # Drive close to one kerb, just past the start of a sector.
            scene, sector = self.scene((step >> 1)*2048+300, 1700 if step & 1 else -1700), ((step >> 1)-1) & 63
            if sector & ~1 in (8, 40):  # a side street has none
                continue
            kerbs = [i for i, p in enumerate(scene) if p[0] & 0xffffff == KERB]
            for i in kerbs[-2:]:
                if xy(scene[i][1])[1] < 455:  # this side has left the picture
                    continue
                side = 1 if xy(scene[i][5])[0] > xy(scene[i][1])[0] else -1
                end = next((k for k in kerbs if k > i), len(scene))
                found = any(p[0] & 0xffffff == BARRIER for p in scene[i:min(end, i+8)])
                self.assertEqual(found, ((sector >> 2)*5+(3 if side > 0 else 0)) & 7 < 2, (step, sector, side))
                checked += 1
        self.assertGreater(checked, 50)

    def test_barriers_slope_down_at_both_ends(self):
        """They used to begin and end in a blunt block beside the car."""
        ends = 0
        for step in range(58):  # up to the crest, which hides pieces
            scene = self.scene(step*777, 0)
            for side in (-1, 1):
                last = None
                for p in scene:
                    if p[0] & 0xffffff == KERB:
                        kerb = 1 if xy(p[5])[0] > xy(p[1])[0] else -1
                    if p[0] & 0xffffff != BARRIER or kerb != side:
                        continue
                    near, far = (p[1], p[5]), (p[3], p[7])
                    if last and last != far and xy(far[1])[1] > xy(last[1])[1]:
                        for top, base in (last, far):
                            if 0 <= xy(base)[0] < 640:
                                # A piece less than a row high is not drawn.
                                self.assertLessEqual(xy(base)[1]-xy(top)[1], 2)
                                ends += 1
                    last = near
        self.assertGreater(ends, 20)

    def test_rails_rise_and_fall_to_the_pavement(self):
        """A rail used to stop dead at full height where the street widens."""
        ends = 0
        for scene in self.scenes:
            for side in (-1, 1):
                last = None
                for p in scene:
                    if p[0] & 0xffffff == KERB:
                        kerb = 1 if xy(p[5])[0] > xy(p[1])[0] else -1
                    if p[0] & 0xffffff != RAIL or kerb != side:
                        continue
                    near, far = (p[1], p[5]), (p[3], p[7])
                    # A crest hides the pieces between two others.
                    if last and last != far and xy(far[1])[1] > xy(last[1])[1]:
                        for top, base in (last, far):
                            if 0 <= xy(base)[0] < 640:
                                self.assertEqual(top, base)
                                ends += 1
                    last = near
        self.assertGreater(ends, 40)

    def test_ground_stays_below_the_distant_skyline(self):
        for scene in self.scenes:
            ground = [p for p in scene if p[0] & 0xffffff == GROUND]
            self.assertTrue(0 < len(ground) <= 12)
            self.assertTrue(all(xy(v)[1] > 207 for p in ground for v in p[1::2]))

    def test_ground_fills_the_bottom_corners(self):
        """A clamped corner used to leave a black strip beside the pavement."""
        for scene in self.scenes:
            ground = [p for p in scene if p[0] & 0xffffff == GROUND]
            near = [max(xy(v)[1] for v in p[1::2]) for p in ground]
            self.assertEqual(max(near), 480)
            for p, bottom in zip(ground, near):
                if bottom == 480:
                    self.assertEqual((xy(p[1])[1], xy(p[5])[1]), (480, 480))

    def rows(self, distance, **setting):
        """The rows where strips of the road begin, on hills with the horizon as high as it gets."""
        return {xy(p[k])[1] for p in self.scene(distance, 0, **setting) for k in (1, 3) if p[0] >> 24 == 0x2c
                and p[4] >> 16 == ROAD and p[0] & 0xffffff not in (BARRIER, SIDE_STREET)}

    def test_road_reaches_the_lower_edge(self):
        for view in (0, 1, 3):
            for steep in (-55, 0, 55):
                for back in (0, 1100)[:1 if view == 3 else 2]:  # The camera at the bumper never moves back.
                    for step in range(0, 2048, 97):
                        rows = self.rows(10*2048+step, VIEW=view, STEEP=steep, BACK=back)
                        self.assertEqual(max(rows), 480, (view, steep, back, step))

    def test_no_road_in_a_gap(self):
        """Everything else stays as it was."""
        for program, first, here in ((self.exe, 15, 11), (self.back, 7, 11)):
            for step in range(0, 2048, 211):
                closed, gone = (Counter(map(tuple, self.scene(here*2048+step, 0, program, STEEP=0, GAP=f"{first}:3:0", **more)))
                                for more in (dict(CLOSED=1), {}))
                self.assertFalse(gone-closed)
                # Its two ends in cm from the lens, which is 6.7 m behind the middle of the car and 2.6 m above the road.
                ends = [670+(1 if program == self.exe else -1)*(edge*2048-here*2048-step)*100/256 for edge in (first, first+3)]
                top, bottom = sorted(190+400*260/z for z in ends)
                # Barriers and rails stand with their last two corners on the kerb, which is 16 cm high.
                lost = [[xy(p[k])[1] for k in range(5 if p[0] & 0xffffff in (BARRIER, RAIL) else 1, len(p), 2)]
                        for p in (closed-gone) if p[0] >> 24 == 0x2c and p[4] >> 16 == ROAD]
                self.assertGreater(len(lost), 3)
                for rows in lost:
                    self.assertTrue(top-4 <= min(rows) and max(rows) <= bottom+1.5, (rows, top, bottom))
                kept = [rows for p in gone if p[0] >> 24 == 0x2c and p[4] >> 16 == ROAD and p[0] & 0xffffff not in (BARRIER, SIDE_STREET)
                        for rows in [(xy(p[1])[1], xy(p[5])[1])]]
                self.assertFalse([rows for rows in kept if top+1.5 < sum(rows)/2 < bottom-1.5])

    def test_a_crest_hides_the_lights_behind_it(self):
        """The wet road below is out of sight, and what shone there would lie on the way up. It is the same whether the road goes on
        behind the crest or has a gap there."""
        hidden = [0, 0]
        for step, back in ((step, back) for step in range(0, 3*2048, 173) for back in (0, 1)):
            away = 670+(15*2048-10*2048-step)*100/256
            # The car drives on level ground up to the ramp, which is 32 m long and 2.4 m high.
            up = 60*max(0, (step/2048+10-11))
            lip = 190+400*(260+up-240)/away
            # Who looks back sees all of that when it goes the other way.
            place, program, turned = ((10*2048+step, self.exe, {}), (54*2048-step, self.back, dict(TURNED=1)))[back]
            level, crest, gap = (self.scene(place, 0, program, STEEP=0, **turned, **more)
                                 for more in ({}, dict(GAP="15:3:60", CLOSED=1), dict(GAP="15:3:60")))
            lights = [[(xy(p[1])[1]+(xy(p[3])[0]-xy(p[1])[0])/4, 4*40000/max(1, xy(p[3])[0]-xy(p[1])[0])) for p in scene
                       if p[0] >> 24 == 0x2e and p[4] >> 16 == 0xba and p[2] & 255 == 128 and xy(p[7])[0]-xy(p[5])[0] > xy(p[3])[0]-xy(p[1])[0] > 0]
                      for scene in (level, crest, gap)]
            level, *behind = ([row for row in rows if row[1] > away*1.1] for rows in lights)
            for rows in behind:
                hidden[back] += len(level)-len(rows)
                self.assertTrue(all(y <= lip+2.5 for y, _ in rows), (step, lip, rows))
            self.assertEqual(*([row for row in rows if row[1] < away*.9] for rows in lights[1:]))
        self.assertGreater(min(hidden), 300)

    def test_the_camera_takes_a_slope_along(self):
        """When it tips with the road, a hill looks like a road that is less steep by as much."""
        for step in range(0, 20*2048, 2731):
            for steep, tilt in ((-240, -240), (-240, -100), (-60, -120), (120, 64), (0, -75)):
                for program, way in (self.exe, 1), (self.back, -1):
                    tipped, less = (self.scene(10*2048+step, 300, program, **more)
                                    for more in (dict(STEEP=steep, TILT=way*tilt), dict(STEEP=steep-tilt)))
                    self.assertEqual(tipped, less, (step, steep, tilt, way))

    def test_a_longer_lens(self):
        """The camera beside a jump sees what is twice as far away as large as the others, all around the same point."""
        for step in range(0, 2048, 97):
            plain, long = (self.rows(20*2048+step, program=self.back, STEEP=0, FOCAL=focal) for focal in (400, 800))
            wanted = [190+2*(row-190) for row in plain if 200 < row < 330]
            self.assertGreater(len(wanted), 6)
            self.assertTrue(all(min(abs(row-other) for other in long) <= 2 for row in wanted), (step, wanted, sorted(long)))

    def test_close_camera(self):
        """It stands 1.3 m nearer and half a metre lower, so the car's own row does not move."""
        for step in range(0, 2048, 97):
            far, close = ([eye*400/(row-190) for row in self.rows(5*2048+step, VIEW=view, STEEP=0) if 230 < row < 480]
                          for view, eye in ((0, 260), (1, 210)))
            far = [z for z in far if 500 < z < 2000]  # What both of them see from near enough.
            self.assertGreater(len(far), 6)
            for z in far:
                self.assertLess(min(abs(z-130-other) for other in close), .02*z)
        self.assertEqual(260*400//670, 210*400//540)

    def test_road_is_exact_right_in_front_of_the_bumper(self):
        """There a strip is a metre long, and half the road takes eight tiles, or the road's middle would bend."""
        for step in range(0, 2048, 97):
            tiles = [p for p in self.scene(5*2048+step, 0, VIEW=3, STEEP=0) if p[0] >> 24 == 0x2c and p[4] >> 16 == ROAD
                     and p[0] & 0xffffff not in (BARRIER, SIDE_STREET)]
            rows = sorted({xy(p[k])[1] for p in tiles for k in (1, 3)})
            depth = [100*400/(row-190) for row in rows if row > 230]
            self.assertGreater(len(depth), 6)
            for far, near in zip(depth, depth[1:]):
                if far < 600:  # One row more or less is this much of the road.
                    self.assertLess(far-near, 100+far*far/30000)
            for p in tiles:
                # The nearest strip ends at the lower edge. Tiles at the sides of the picture lose their outer corner.
                if xy(p[1])[1] == 480 and -185 < min(xy(p[1])[0], xy(p[5])[0]) and max(xy(p[1])[0], xy(p[5])[0]) < 830:
                    self.assertLessEqual(abs(xy(p[1])[0]-xy(p[5])[0]), 480)

    def test_lamps_fade_beside_the_bumper(self):
        """The GPU takes no corner far outside the picture. Drawn like the others, a lamp that goes by lit up all of the road."""
        pools = {}
        for view in (1, 3):
            pools[view] = [p for step in range(0, 6*2048, 171) for p in self.scene(step, 700, VIEW=view)
                           if p[0] >> 24 == 0x2e and p[4] >> 16 == 0xba and p[2] & 0xff == 0
                           and 207 <= sum(xy(p[k])[1] for k in (1, 5))/2 < 480+12]
        self.assertGreater(len(pools[3]), 100)
        bright = [max((p[0] & 0xffffff).to_bytes(3, "little")) for p in pools[3]]
        for p, light in zip(pools[3], bright):
            wide = xy(p[3])[0]-xy(p[1])[0]
            self.assertGreaterEqual(xy(p[1])[1], 190)  # No light above the horizon.
            if wide > 900:
                self.assertLess(light, 100)
        self.assertGreater(max(bright), 120)

    def wall(self, z, flags, base):
        out = subprocess.run([self.exe, *map(str, (z, flags, base))], check=True, capture_output=True,
                             text=True, timeout=10).stdout
        found = list(packets([int(w, 16) for w in out.split()]))
        return [p for p in found if p[0] >> 24 == 0x2c and p[4] >> 16 == 0x8c and p[0] & 0xffffff != 0x60483e]

    def test_street_light_falls_off_with_height(self):
        brightness = lambda p: sum(p[0].to_bytes(4, "little")[:3])
        dark, lit, tier = (self.wall(6000, f, b) for f, b in ((0, 0), (2, 0), (0, 1200)))
        for wall in (dark, lit):
            self.assertEqual(len(wall), 4)
            self.assertEqual([brightness(p) for p in wall], sorted(map(brightness, wall)))
            self.assertGreater(brightness(wall[3]), 2*brightness(wall[0]))
            for a, b in zip(wall, wall[1:]):  # no gap in place or texture
                self.assertEqual((a[5], a[7], a[6] & 0xffff, a[8] & 0xffff),
                                 (b[1], b[3], b[2] & 0xffff, b[4] & 0xffff))
        self.assertTrue(all(brightness(a) > brightness(b) for a, b in zip(lit, dark)))
        self.assertEqual({brightness(p) for p in tier}, {brightness(dark[0])})
        self.assertEqual(len(self.wall(9000, 0, 0)), 1)

    def test_side_walls_read_like_the_street_wall(self):
        """Their picture used to fold back at the corner, so the name of a shop read backwards there."""
        def rightward(p):
            return (xy(p[1])[0] < xy(p[3])[0]) == (p[2] & 255 < p[4] & 255)
        for place in ("right", "left"):
            out = subprocess.run([self.exe, "6000", "0", "0", place], check=True, capture_output=True,
                                 text=True, timeout=10).stdout
            walls = [p for p in packets([int(w, 16) for w in out.split()])
                     if p[0] >> 24 == 0x2c and p[4] >> 16 == 0x8c]
            sides = [p for p in walls if p[0] & 0xffffff == 0x60483e]
            self.assertEqual((len(sides), len(walls)), (1, 5))
            self.assertEqual(len(set(map(rightward, walls))), 1, place)
            # The upper and the lower edge show the same part of the picture.
            self.assertEqual([sides[0][k] & 255 for k in (2, 4)], [sides[0][k] & 255 for k in (6, 8)])

    def one_wall(self, z, window, place="right", program=None):
        out = subprocess.run([program or self.exe, str(z), "0", "0", place, f"{window:x}"], check=True, capture_output=True,
                             text=True, timeout=10).stdout
        return list(packets([int(w, 16) for w in out.split()]))

    def test_texture_window_belongs_to_one_wall(self):
        for window in (0xe2000000, 0xe2020318):
            found = self.one_wall(6000, window)
            self.assertEqual(found[0], [window])
            # Cars, signs and the road use the whole pages.
            self.assertEqual([p for p in found if p[0] >> 24 == 0xe2][1:], [[0xe2000000]])
            faces = [p for p in found if p[0] >> 24 == 0x2c]
            self.assertEqual(len(faces), 5)
            self.assertEqual({(p[4] >> 16, p[2] >> 16) for p in faces}, {(0x8c, 0x7d40)})

    def test_near_wall_has_corners_in_perspective(self):
        """The GPU bends a picture along a wall that comes close, so it has to know places in between."""
        for place, side in (("left", -900), ("right", 900)):
            # First the far half, then half of the rest. What is left lies beyond the edge of the screen.
            for z, corners in ((1200, [15, 31, 63]), (1700, [0, 31, 63]), (6000, [0, 63])):
                columns = {}
                for p in self.one_wall(z, 0xe2000000, place):
                    if p[0] >> 24 == 0x2c and p[0] & 0xffffff != 0x60483e:
                        for k in (1, 3, 5, 7):
                            columns.setdefault(p[k+1] & 255, set()).add(xy(p[k])[0])
                self.assertEqual(sorted(columns), corners, (place, z))
                for u, found in columns.items():
                    self.assertEqual(len(found), 1, "a gap between two pieces")
                    self.assertAlmostEqual(found.pop(), 320+side*400/(z-445+890*u/63), delta=5)

    def test_near_wall_is_cut_into_strips(self):
        """The GPU draws a panel as two triangles. The lines of a tall wall used to bend where they meet."""
        for place, down in (("plain", 8), ("turned", 0)):
            # At 12 m there are two halves, and the uppermost strip of the near one is above the screen.
            for z, pieces, bend in ((1200, 7, 14), (2000, 6, 6), (3000, 2, 6), (9000, 1, 2)):
                faces = [p for p in self.one_wall(z, 0xe2000000, place) if p[0] >> 24 == 0x2c]
                self.assertEqual((len(faces), len({p[0] for p in faces})), (pieces, 1), z)
                for p in faces:
                    left, right = (xy(p[k+4])[1]-xy(p[k])[1] for k in (1, 3))
                    self.assertLessEqual(abs(left-right), 4*bend, z)
                for _, half in groupby(faces, lambda p: xy(p[1])[0]):
                    half = list(half)
                    self.assertEqual(half[-1][6] >> down & 255, 63)
                    if z > 2000:  # Closer up the wall begins above the screen.
                        self.assertEqual(half[0][2] >> down & 255, 0)
                    for a, b in zip(half, half[1:]):  # no gap in place or texture
                        self.assertEqual((a[5], a[7], a[6] & 0xffff, a[8] & 0xffff),
                                         (b[1], b[3], b[2] & 0xffff, b[4] & 0xffff))

    def test_the_view_back_shows_the_same_road(self):
        """Behind a car the road looks like the one ahead of a car that goes the other way."""
        def edges(scene):
            """For every row where a strip begins, the outer corners of the road's left and right half."""
            found = {}
            for p in scene:
                if p[0] >> 24 == 0x2c and p[4] >> 16 == ROAD and p[0] & 0xffffff not in (BARRIER, SIDE_STREET):
                    for inner, outer in ((1, 5), (3, 7)):
                        (x, y), (end, _) = xy(p[inner]), xy(p[outer])
                        if y < 480 and x != end:
                            sides = found.setdefault(y, {})
                            sides[end > x] = (min, max)[end > x](end, sides.get(end > x, end))
            return found
        checked = 0
        for step in range(40):
            distance, lateral = step*3271+77, (step % 5-2)*300
            back = edges(self.scene(distance, lateral, self.back))
            turned = edges(self.scene(64*2048-distance, -lateral, TURNED=1))
            self.assertGreater(len(back), 10)
            for y, sides in back.items():
                near = [row for row in turned if abs(row-y) <= 1]
                self.assertTrue(near, (step, y))
                for right, x in sides.items():
                    if -185 < x < 830:
                        self.assertLessEqual(min(abs(turned[row].get(right, 9999)-x) for row in near), 12 if y > 300 else 6,
                                             (step, y))
                        checked += 1
        self.assertGreater(checked, 800)

    def test_barriers_stand_where_they_stood(self):
        """Seen from the front and from behind, a barrier is the same one."""
        def places(scene, sign, distance):
            """Side and sector of all barriers up to 30 m away."""
            found = set()
            for i, p in enumerate(scene):
                if p[0] & 0xffffff != BARRIER:
                    continue
                kerb = next(q for q in reversed(scene[:i]) if q[0] & 0xffffff == KERB)
                side = 1 if xy(kerb[5])[0] > xy(kerb[1])[0] else -1
                rows = [xy(p[k])[1] for k in (5, 7)]
                if min(rows) > 222 and max(rows) < 470:
                    # The lens is 2.6 m above the road and the kerb 16 cm. The lens stands 6.7 m behind the car.
                    ahead = sum((260-16)*400/(row-190) for row in rows)/2-670
                    found.add((sign*side, int(distance/2048+sign*ahead/800)))
            return found
        front, behind = set(), set()
        for sector in range(12, 40):
            front |= places(self.scene(sector*2048+700, 0, STEEP=0), 1, sector*2048+700)
            behind |= places(self.scene(sector*2048+700, 0, self.back, STEEP=0), -1, sector*2048+700)
        both = {(side, at) for side in (-1, 1) for at in range(16, 36)}
        self.assertGreater(len(front & both), 5)
        self.assertEqual(front & both, behind & both)

    def test_pictures_read_the_same_from_behind(self):
        def rightward(scene):
            faces = [p for p in scene if p[0] >> 24 == 0x2c and p[4] >> 16 == 0x8c and xy(p[1])[0] != xy(p[3])[0]]
            self.assertTrue(faces)
            return {(xy(p[1])[0] < xy(p[3])[0]) == (p[2] & 255 < p[4] & 255) for p in faces}
        for place in ("right", "left", "shop", "plain", "board"):
            for z in (3400, 5000):
                ahead, back = (rightward(self.one_wall(z, 0xe2000000, place, program)) for program in (self.exe, self.back))
                self.assertEqual(ahead, {place in ("left", "board")}, place)
                self.assertEqual(back, ahead, place)
        # What is on the right lies on the left then.
        for place, side in (("left", 1), ("right", -1)):
            for p in self.one_wall(5000, 0xe2000000, place, self.back):
                if p[0] >> 24 == 0x2c:
                    self.assertGreater(side*(xy(p[1])[0]-320), 0)

    def lights(self, scene):
        """Added light: streak or pool, colour, then the middle, top and half width."""
        for p in scene:
            if p[0] >> 24 == 0x2e:
                a, b = xy(p[1]), xy(p[3])
                yield p[2] & 255 == 128, p[0] & 0xffffff, (a[0]+b[0])/2, a[1], (b[0]-a[0])/2

    def test_signs_shine_on_the_road(self):
        """Their light used to hang in front of the rail behind the pavement."""
        for z in (3400, 3800, 4600, 5600):
            out = subprocess.run([self.exe, str(z), "0", "0", "shop"], check=True, capture_output=True,
                                 text=True, timeout=10).stdout
            streaks = [s for s in self.lights(packets([int(w, 16) for w in out.split()])) if s[0]]
            self.assertEqual(len(streaks), 1)
            _, _, x, top, half = streaks[0]
            self.assertAlmostEqual(x, 320+1000*400/z, delta=4)
            # Even its outer edge starts below the foot of the rail.
            self.assertGreater(top, 207+(x+half-320)*260/(800+220))

    def test_warm_lamps_shine_warm(self):
        """A warm lamp was read as a sign: a blue streak and no pool of light."""
        pools, streaks = set(), set()
        for scene in self.scenes:
            for streak, colour, _, _, _ in self.lights(scene):
                if streak:
                    streaks.add(colour)
                elif colour in (0x305880, 0x7c6756):
                    pools.add(colour)
        self.assertEqual(streaks, {0x305880, 0x7c6756})
        self.assertEqual(pools, streaks)

    def test_packet_budget(self):
        self.assertLess(max(sum(map(len, scene)) for scene in self.scenes), 6000)


if __name__ == "__main__":
    unittest.main()
