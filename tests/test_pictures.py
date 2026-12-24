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

HARNESS = r"""
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
static uint32_t memory[0x3c000], cmds[0x20000];
static unsigned words;
#define BASE 0
#define PS1_GPU_BASE 0
#define ARM60_TIMER_US 0
#include "board.h"
#undef GP0
#define GP0 cmds[words++]
#define PICTURES_BASE ((uintptr_t)memory)
#include "pictures.h"
int main(int argc,char **argv) {
    // The store, the length of the road and the packets. The car's sectors come one by one.
    FILE *file=fopen(argv[1],"rb"), *out=fopen(argv[3],"wb");
    if(argc!=4 || !file || !out || !fread(memory,1,sizeof memory,file)) return 2;
    for(int car;scanf("%d",&car)==1;) {
        words=0;
        pictures(car,atoi(argv[2]));
        fwrite(&words,4,1,out); fwrite(cmds,4,words,out);
    }
    return 0;
}
"""
COUNT = 120
DRAWN = [10] * 6 + [6] * 4 + [3] * 6  # panels of each sector from the car on, as city() in src/downtown.h has it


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
        subprocess.run([cc, "-std=gnu11", "-O1", "-Wall", "-Werror", "-Wno-unused-function", "-I", ROOT/"src",
                        cls.folder/"pictures.c", "-o", cls.folder/"pictures.exe"], check=True, timeout=60)
        cls.pages, _, _, cls.store = street()
        plan = city.HEADER.unpack_from(cls.store)[0]
        cls.cells = np.frombuffer(cls.store[:plan], np.uint8).reshape(-1, 32, 32)
        cls.plan = [[[((word >> 10 & 255) + 16 * y + x, (word & 1023) + y * (word >> 18 & 7) + x)
                      for y in range(word >> 21) for x in range(word >> 18 & 7)] for word in map(int, row)]
                    for row in np.frombuffer(cls.store[plan:], "<u4").reshape(COUNT, 10)]

    def drive(self, way, store=None):
        """For every frame the number of cells that arrive, and the sectors ahead with a wrong picture."""
        (self.folder/"store.bin").write_bytes(store or self.store)
        subprocess.run([self.folder/"pictures.exe", self.folder/"store.bin", str(COUNT), self.folder/"packets.bin"],
                       input=" ".join(map(str, way)), text=True, check=True, timeout=60)
        stream = np.fromfile(self.folder/"packets.bin", "<u4")
        memory = np.zeros((512, 2048), np.uint8)
        for page, (x, y) in zip(self.pages, ((768, 0), (896, 0), (768, 256))):
            memory[y:y+256, 2*x:2*x+256] = np.frombuffer(page, np.uint8).reshape(256, 256)
        at = 0
        for car in way:
            size = int(stream[at])
            packets = stream[at+1:at+1+size]
            at += 1+size
            self.assertEqual(size % 259, 0)
            for packet in packets.reshape(-1, 259):
                x, y = int(packet[1]) & 0xffff, int(packet[1]) >> 16
                self.assertEqual((packet[0], packet[2]), (0xa0000000, 32 << 16 | 16))
                # Only the three pages of the walls. The road, the lights and the instruments have the others.
                self.assertTrue(x % 16 == y % 32 == 0 and (768 <= x < 1024 and y < 256 or 768 <= x < 896 and y < 512))
                memory[y:y+32, 2*x:2*x+32] = packet[3:].astype("<u4").view(np.uint8).reshape(32, 32)
            wrong = []
            for i, panels in enumerate(DRAWN):
                for spot, cell in (pair for row in self.plan[(car+i) % COUNT][:panels] for pair in row):
                    x, y = 1536 + spot % 16 * 32, spot // 16 * 32
                    if not np.array_equal(memory[y:y+32, x:x+32], self.cells[cell]):
                        wrong.append(i)
            yield size // 259, wrong
        self.assertEqual(at, len(stream))

    def test_two_laps_at_top_speed(self):
        # 96 m/s are 3.2 m in a frame.
        seen = list(self.drive([int(.4*frame) % COUNT for frame in range(5*COUNT)]))
        self.assertEqual([wrong for _, wrong in seen if wrong], [])
        # A frame starts no picture after eight cells, and no picture has more than 16.
        self.assertLess(max(cells for cells, _ in seen), 8+16)
        self.assertGreater(sum(cells for cells, _ in seen), 1000)

    def test_back_and_forth(self):
        way = [frame // 12 for frame in range(400)]
        seen = list(self.drive(way+way[::-1]+way))
        self.assertEqual([wrong for _, wrong in seen if wrong], [])

    def test_a_jump(self):
        for goal in (0, 47, 81, COUNT-1):
            seen = list(self.drive([20]*20+[goal]*20))[20:]
            # Four sectors are ready at once, and all of them in half a second.
            self.assertTrue(all(i >= city.CLOSE for _, wrong in seen for i in wrong))
            self.assertFalse(any(wrong for _, wrong in seen[15:]))
            self.assertTrue(all(cells < 8+16 for cells, _ in seen[1:]))
            # It does nothing once all is there.
            self.assertEqual(seen[-1][0], 0)

    def test_a_board_without_a_store(self):
        for empty in (bytes(4), bytes(len(self.store))):
            self.assertEqual({cells for cells, _ in self.drive(range(COUNT), empty)}, {0})


if __name__ == "__main__":
    unittest.main()
