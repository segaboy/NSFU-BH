# SPDX-License-Identifier: Apache-2.0
"""The parts of the car's body: what the guest keeps of them, and how a package and the menu disc hold them."""
from pathlib import Path
import random
import re
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import bodywork
import career
import demo_car
import shapes

KINDS = range(bodywork.KINDS)
PRIZE = bodywork.SPECIAL


def grey(mat, points, normals, uv):
    return np.full((len(points), 3), 90.), np.ones(len(points))


def made_up(draw):
    """The levels of all parts of a car. The first one of each kind is the stock part, and the last ones can be prizes."""
    return [[0]+[PRIZE]*draw.randrange(4)]+[
        [0, *(draw.randint(1, 3) for _ in range(draw.choice((0, 1, 5, 12, most-4)))), *[PRIZE]*draw.randrange(4)]
        for most in (40, 40, 40, 40, 40, 90, 20, 20, 120, 30)]


class Coat(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which("clang") or shutil.which("cc")
        if not compiler:
            raise unittest.SkipTest("needs a C compiler for this PC")
        cls.folder = TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.exe = Path(cls.folder.name)/"bodywork.exe"
        subprocess.run([compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-I", ROOT/"src",
                        ROOT/"tests/bodywork.c", "-o", cls.exe], check=True, timeout=60)

    def play(self, moves):
        out = subprocess.run([self.exe], input="\n".join(moves)+"\n", capture_output=True, text=True, check=True, timeout=60)
        return [line.split() for line in out.stdout.splitlines()]

    @staticmethod
    def listed(name, levels, gained=0):
        return " ".join([name, str(gained), *(str(len(row)) for row in levels), *(str(level) for row in levels for level in row)])

    def test_every_kind_keeps_its_own_number(self):
        draw = random.Random(3)
        for _ in range(20):
            levels = made_up(draw)
            worn, owned = {kind: (0, 0) for kind in KINDS}, set()
            moves, expected = [self.listed("list", levels)], [self.row(worn, owned)]
            for _ in range(60):
                kind = draw.choice(KINDS)
                number = draw.randrange(len(levels[kind]))
                worn[kind] = number, levels[kind][number]
                if levels[kind][number]:
                    owned.add(bodywork.place(levels, kind, number))
                moves.append(f"wear {kind} {number} {levels[kind][number]}")
                expected.append(self.row(worn, owned))
            self.assertEqual(self.play(moves), expected)

    @staticmethod
    def row(worn, owned):
        numbers, levels = zip(*(worn[kind] for kind in KINDS))
        return [*(f"{number}:{level}" for number, level in zip(numbers, levels)), *(f"+{at}" for at in sorted(owned)),
                *map(str, bodywork.words(numbers, levels))]

    def test_another_car_gets_parts_of_the_same_level(self):
        draw = random.Random(4)
        for _ in range(40):
            old, new = made_up(draw), made_up(draw)
            picks, gained = {kind: draw.randrange(len(old[kind])) for kind in KINDS}, draw.randrange(1 << bodywork.KINDS)
            found = self.play([self.listed("list", old), *(f"wear {kind} {number} {old[kind][number]}" for kind, number in picks.items()),
                               self.listed("move", new, gained)])[-1]
            worn, owned = {}, set()
            for kind in KINDS:
                most = max([level for level in new[kind] if level <= old[kind][picks[kind]]])
                worn[kind] = new[kind].index(most), most
                if most:
                    owned.add(bodywork.place(new, kind, worn[kind][0]))
                if gained >> kind & 1 and PRIZE in new[kind]:
                    owned.add(bodywork.place(new, kind, new[kind].index(PRIZE)))
            self.assertEqual(found, self.row(worn, owned))

    def test_the_sizes_agree(self):
        source, hub = ((ROOT/f"src/{name}.h").read_text("utf-8") for name in ("bodywork", "hub"))
        rows = [tuple(map(int, row)) for row in re.findall(r"\{(\d+),(\d+),(\d+)\}", source)]
        self.assertEqual([1 << bits for _, _, bits in rows], list(bodywork.CHOICES))
        self.assertEqual([(word, shift, (1 << bits)-1) for word, shift, bits in rows], bodywork.fields())
        self.assertIn(f"COAT_OWNED={bodywork.OWNED}, COAT_PRIZE={bodywork.SPECIAL}", source)
        self.assertIn(f"HUB_KINDS={bodywork.KINDS}, HUB_BRANDS={bodywork.BRANDS}, HUB_SHAPES_MOST={bodywork.MOST}", hub)
        self.assertEqual(bodywork.HEAD.size+bodywork.MOST*bodywork.SHAPE.size, 4096)
        self.assertEqual(len(career.COATS), bodywork.KINDS-1)


class Package(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        surface = demo_car.box((-1, -1, 0), (1, 1, 1), demo_car.DARK)
        cls.raw = [shapes.block(surface, np.ones(len(surface.faces), bool), grey, size)[0] for size in ((64, 64), (128, 64))]

    def kinds(self):
        """A car with a body, two rear bumpers and a spoiler that it can go without."""
        a, b = self.raw
        kinds = [[dict(raw=a)] for _ in shapes.BLOCKS]
        kinds[2].append(dict(raw=b, level=2, brand="KITE"))
        kinds[6] = [dict(raw=None), dict(raw=b, level=1, brand="NOVA"), dict(raw=a, level=3, brand="KITE")]
        return kinds

    def test_a_package_keeps_each_block_once(self):
        with TemporaryDirectory() as folder:
            bodywork.keep(folder, "base", {"COUPE": self.kinds(), "HATCH": self.kinds()})
            self.assertEqual(len(list((Path(folder)/bodywork.FOLDER).glob("*.bin"))), 2)
            found = bodywork.load(folder, "base")
            self.assertEqual(list(found), ["COUPE", "HATCH"])
            kinds, brands = found["COUPE"]
            self.assertEqual(brands, ["", "KITE", "NOVA"])
            self.assertEqual([(part["level"], part["brand"]) for part in kinds[6]], [(0, ""), (1, "NOVA"), (3, "KITE")])
            with self.assertRaises(ValueError):
                bodywork.load(folder, "another base")
            places = {kinds[2][0]["sha256"]: (300, 5), kinds[2][1]["sha256"]: (400, 7)}
            table = bodywork.listed(kinds, brands, places, 9)
        self.assertEqual(len(table), 4096)
        magic, target, *first = struct.unpack_from(f"<4sI{bodywork.KINDS+1}H", table)
        self.assertEqual((magic, target, first), (b"NHS1", 9, [0, 1, 2, 4, 5, 6, 7, 10, 11, 12, 13, 14]))
        rows = [bodywork.SHAPE.unpack_from(table, bodywork.HEAD.size+8*i) for i in range(first[-1])]
        self.assertEqual(rows[first[2]:first[3]], [(300, 5, 0, 0), (400, 7, 2, 1)])
        self.assertEqual(rows[first[6]:first[7]], [(0, 0, 0, 0), (400, 7, 1, 2), (300, 5, 3, 1)])

    def test_an_older_save_still_fits_a_list_with_prizes(self):
        """Before 0.28.0 a list had no prizes, and the bit of a part was its row."""
        draw = random.Random(5)
        levels = made_up(draw)
        older = [[level for level in row if level != PRIZE] for row in levels]
        rows = [(kind, number) for kind, row in enumerate(older) for number in range(len(row))]
        self.assertEqual([bodywork.place(levels, kind, number) for kind, number in rows], list(range(len(rows))))

    def test_nothing_is_left_out_silently(self):
        for name, spoil in dict(body=lambda kinds: kinds.__setitem__(0, [dict(raw=None)]),
                                parts=lambda kinds: kinds.__setitem__(9, [dict(raw=self.raw[0])]*257),
                                wide=lambda kinds: kinds[0].append(dict(raw=self.raw[0], level=3)),
                                none=lambda kinds: kinds.__setitem__(4, []), kind=lambda kinds: kinds.pop()).items():
            kinds = self.kinds()
            spoil(kinds)
            with self.subTest(fault=name), TemporaryDirectory() as folder, self.assertRaises(ValueError):
                bodywork.keep(folder, "base", {"COUPE": kinds})


if __name__ == "__main__":
    unittest.main()
