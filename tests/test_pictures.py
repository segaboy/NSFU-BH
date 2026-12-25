# SPDX-License-Identifier: Apache-2.0
"""Drive along a made-up street and watch src/pictures.h load its walls into the pages of the PS1 GPU."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import city

COUNT = 120
HARNESS = r"""
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
typedef struct { unsigned look[10],own[10]; } Sector;
static struct { uint32_t store[0x3c000]; Sector street[COUNT]; } memory;
static uint32_t cmds[0x20000];
static unsigned words;
#define BASE 0
#define PS1_GPU_BASE 0
#define ARM60_TIMER_US 0
#include "board.h"
#undef GP0
#define GP0 cmds[words++]
#define PICTURES_BASE ((uintptr_t)memory.store)
#define STREET memory.street
#include "pictures.h"
int main(int argc,char **argv) {
    // The memory that both street programs share, and the packets with what the panels show after each frame. The car's
    // sectors come one by one.
    FILE *file=argc==3?fopen(argv[1],"r+b"):0, *out=file?fopen(argv[2],"wb"):0;
    if(!out || !fread(&memory,sizeof memory,1,file)) return 2;
    for(int car;scanf("%d",&car)==1;) {
        words=0;
        pictures(car,COUNT);
        fwrite(&words,4,1,out); fwrite(cmds,4,words,out); fwrite(memory.street,sizeof memory.street,1,out);
    }
    rewind(file);
    return !fwrite(&memory,sizeof memory,1,file);
}
"""
DRAWN = [10] * 6 + [6] * 4 + [3] * 6  # panels of each sector from the car on, as city() in src/downtown.h has it
DARK = 510 << 22 | 18 << 16 | 12  # The palette without light, and the first page of the walls.


def street():
    """Many small walls, some that go on for a while, and one all around."""
    random = np.random.default_rng(7)

    def picture(key):
        values = np.random.default_rng(key).integers(0, 256, (128, 128, 4), dtype=np.uint8)
        values[:, :, 3] = 255
        return Image.fromarray(values)
    names = {key: SimpleNamespace(name="ARC_WALL", image=lambda key=key: picture(key)) for key in range(150)}
    sectors = []
    for i in range(COUNT):
        keys = [0, 1 + i // 6, *(int(key) for key in random.integers(21, 150, 6))]
        sectors.append([(1, -1, key, [(x, h, z, u, v) for h, v in ((8., 0.), (0., 1.)) for z, u in ((-4, 0.), (4, 1.))])
                        for x, key in zip((9., -9., 12., -12., 15., -15., 18., -18.), dict.fromkeys(keys))])
    return city._loaded(sectors, names)


class Pictures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cc = shutil.which("clang", path=os.getenv("BOOTHUSH_ARM_LLVM_BIN")) or shutil.which("cc")
        if not cc:
            raise unittest.SkipTest("requires a C compiler")
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.folder = Path(folder.name)
        (cls.folder/"pictures.c").write_text(HARNESS, encoding="ascii")
        for name, option in (("ahead", "-UNSFU_BACK"), ("back", "-DNSFU_BACK")):
            subprocess.run([cc, "-std=gnu11", "-O1", "-Wall", "-Werror", "-Wno-unused-function", "-I", ROOT/"src", option,
                            f"-DCOUNT={COUNT}", cls.folder/"pictures.c", "-o", cls.folder/f"{name}.exe"], check=True, timeout=60)
        cls.pages, _, _, cls.store = street()
        plan = city.HEADER.unpack_from(cls.store)[0]
        cls.cells = np.frombuffer(cls.store[:plan], np.uint8).reshape(-1, 32, 32)
        cls.plan = [[[((word >> 10 & 255) + 16 * y + x, (word & 1023) + y * (word >> 18 & 7) + x)
                      for y in range(word >> 21) for x in range(word >> 18 & 7)] for word in map(int, row)]
                    for row in np.frombuffer(cls.store[plan:], "<u4").reshape(COUNT, 10)]

    def start(self, store=None):
        """What is in memory when a race begins. Each panel has a word of its own instead of its page and palette."""
        self.own = np.arange(1, 10*COUNT+1, dtype="<u4").reshape(COUNT, 10)
        state = (store or self.store).ljust(0xf0000, b"\0")+np.hstack((self.own, self.own)).tobytes()
        (self.folder/"state.bin").write_bytes(state)
        self.memory = np.zeros((512, 2048), np.uint8)
        for page, (x, y) in zip(self.pages, ((768, 0), (896, 0), (768, 256))):
            self.memory[y:y+256, 2*x:2*x+256] = np.frombuffer(page, np.uint8).reshape(256, 256)

    def drive(self, way, back=False):
        """For every frame the number of cells that arrive, and the panels in view that are dark: how many sectors away, and
        which one of its sector. None of the others may show a wrong picture."""
        subprocess.run([self.folder/("back.exe" if back else "ahead.exe"), self.folder/"state.bin", self.folder/"packets.bin"],
                       input=" ".join(map(str, way)), text=True, check=True, timeout=60)
        stream, at, frames = np.fromfile(self.folder/"packets.bin", "<u4"), 0, []
        for car in way:
            size = int(stream[at])
            packets, looks = stream[at+1:at+1+size], stream[at+1+size:at+1+size+20*COUNT].reshape(COUNT, 20)
            at += 1+size+20*COUNT
            self.assertEqual(size % 259, 0)
            for packet in packets.reshape(-1, 259):
                x, y = int(packet[1]) & 0xffff, int(packet[1]) >> 16
                self.assertEqual((packet[0], packet[2]), (0xa0000000, 32 << 16 | 16))
                # Only the three pages of the walls. The road, the lights and the instruments have the others.
                self.assertTrue(x % 16 == y % 32 == 0 and (768 <= x < 1024 and y < 256 or 768 <= x < 896 and y < 512))
                self.memory[y:y+32, 2*x:2*x+32] = packet[3:].astype("<u4").view(np.uint8).reshape(32, 32)
            np.testing.assert_array_equal(looks[:, 10:], self.own)
            dark = []
            for i, panels in enumerate(DRAWN):
                sector = (car-i if back else car+i) % COUNT
                for k, pairs in enumerate(self.plan[sector][:panels]):
                    if looks[sector, k] == DARK:
                        dark.append((i, k))
                        continue
                    self.assertEqual(looks[sector, k], self.own[sector, k])
                    for spot, cell in pairs:
                        x, y = 1536 + spot % 16 * 32, spot // 16 * 32
                        self.assertTrue(np.array_equal(self.memory[y:y+32, x:x+32], self.cells[cell]), (car, i, k))
            frames.append((size // 259, dark))
        self.assertEqual(at, len(stream))
        return frames

    def test_two_laps_at_top_speed(self):
        # 96 m/s are 3.2 m in a frame.
        self.start()
        seen = self.drive([int(.4*frame) % COUNT for frame in range(5*COUNT)])
        self.assertEqual([dark for _, dark in seen if dark], [])
        # A frame starts no picture after eight cells, and no picture has more than 16.
        self.assertLess(max(cells for cells, _ in seen), 8+16)
        self.assertGreater(sum(cells for cells, _ in seen), 1000)

    def test_back_and_forth(self):
        self.start()
        way = [frame // 12 for frame in range(400)]
        self.assertEqual([dark for _, dark in self.drive(way+way[::-1]+way) if dark], [])

    def test_a_jump(self):
        for goal in (0, 47, 81, COUNT-1):
            self.start()
            seen = self.drive([20]*20+[goal]*20)[20:]
            # Four sectors are ready at once, and all of them in half a second.
            self.assertTrue(all(i >= city.CLOSE for _, dark in seen for i, _ in dark))
            self.assertFalse(any(dark for _, dark in seen[15:]))
            self.assertTrue(all(cells < 8+16 for cells, _ in seen[1:]))
            # It does nothing once all is there.
            self.assertEqual(seen[-1][0], 0)

    def test_the_look_back(self):
        """The pictures behind the car take the places of those ahead, and those come back."""
        for car in (3, 47, 81, COUNT-1):
            self.start()
            self.drive([(car+step) % COUNT for step in range(-20, 0) for _ in range(3)])
            seen = self.drive([car]*20, True)
            self.assertTrue(all(cells <= 40 for cells, _ in seen))
            self.assertGreater(seen[0][0], 0)
            self.assertTrue(all(i >= city.CLOSE for _, dark in seen for i, _ in dark), seen)
            self.assertEqual({cells for cells, _ in seen[10:]}, {0})
            # What is dark at the end lost its place to a panel that is nearer, or before it in the same sector.
            taken = {}
            for i, panels in enumerate(DRAWN):
                for k, pairs in enumerate(self.plan[(car-i) % COUNT][:panels]):
                    other = any(taken.setdefault(spot, cell) != cell for spot, cell in pairs)
                    self.assertEqual((i, k) in seen[-1][1], other, (car, i, k))
            ahead = self.drive([car]*20)
            self.assertTrue(all(i >= city.CLOSE for _, dark in ahead for i, _ in dark), ahead)
            self.assertFalse(any(dark for _, dark in ahead[5:]))
            self.assertTrue(all(cells < 48+16 for cells, _ in ahead))

    def test_look_back_at_top_speed(self):
        self.start()
        for lap in range(6):
            way = [int(.4*frame) % COUNT for frame in range(lap*50, lap*50+50)]
            for i, (cells, dark) in enumerate(self.drive(way, lap % 2 > 0)):
                self.assertLess(cells, 48+16)
                self.assertTrue(all(near >= city.CLOSE for near, _ in dark), (lap, i, dark))
                if not lap % 2 and i > 5:
                    self.assertEqual(dark, [])

    def test_a_board_without_a_store(self):
        for empty in (bytes(4), bytes(len(self.store))):
            for name in ("ahead", "back"):
                self.start(empty)
                subprocess.run([self.folder/f"{name}.exe", self.folder/"state.bin", self.folder/"packets.bin"],
                               input=" ".join(map(str, range(COUNT))), text=True, check=True, timeout=60)
                stream = np.fromfile(self.folder/"packets.bin", "<u4").reshape(COUNT, 1+20*COUNT)
                self.assertFalse(stream[:, 0].any())
                self.assertFalse((stream == DARK).any())


if __name__ == "__main__":
    unittest.main()
