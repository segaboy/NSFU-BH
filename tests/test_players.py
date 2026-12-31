# SPDX-License-Identifier: Apache-2.0
"""The pages of several players: whatever they do, each of them finds their own again."""
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import hub
import saves

PLACES = int(re.search(r"PLAYERS_MOST=(\d+)", (ROOT/"src/profile.h").read_text("utf-8"))[1])


class Rules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which("clang") or shutil.which("cc")
        if not compiler:
            raise unittest.SkipTest("needs a C compiler for this PC")
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.exe = Path(folder.name)/"players.exe"
        subprocess.run([compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function", "-I", ROOT/"src", ROOT/"tests/players.c", "-o", cls.exe],
                       check=True, timeout=60)

    def ask(self, *lines):
        done = subprocess.run([self.exe], input="\n".join(lines)+"\n", capture_output=True, text=True, check=True, timeout=60)
        return done.stdout.splitlines()

    def test_everyone_keeps_what_is_theirs(self):
        """2,000 times somebody comes, goes, races or is deleted. The one who plays cannot be."""
        draw, now, pages = random.Random(6), 0, {0: [0, 0, ""]}
        lines, wanted, most = [], [], 0
        for turn in range(2000):
            what, place = draw.choice(("go", "go", "race", "race", "drop")), draw.randrange(PLACES)
            if what == "go":
                name = f"P{turn}" if place not in pages else ""
                pages.setdefault(place, [0, 0, name])
                now = place
                lines.append(f"go {place} {name}")
            elif what == "drop":
                if place != now:
                    pages.pop(place, None)
                lines.append(f"drop {place}")
            else:
                pages[now][0] += place
                pages[now][1] = place
                lines.append(f"race {place}")
            most = max(most, len(pages))
            free = next((i for i in range(PLACES) if i not in pages), PLACES)
            wanted.append(" ".join([f"{now} {free}", *(f"{i}:{wins}:{wins}:{last}:{name}" for i, (wins, last, name) in sorted(pages.items()))]))
        self.assertEqual(self.ask(*lines), wanted)
        self.assertEqual(most, PLACES)

    def test_nobody_has_the_name_of_somebody_else(self):
        told = self.ask("go 3 NOVA", "go 5 KIM", *(f"taken {but} {name}" for but, name in ((PLACES, "NOVA"), (PLACES, "KIM"), (3, "NOVA"), (5, "NOVA"),
                                                                                       (5, "KIM"), (PLACES, "NOV"), (PLACES, "NOVAX"))))
        self.assertEqual(told[2:], ["1", "1", "0", "1", "0", "0", "0"])

    def test_a_place_that_does_not_exist_is_the_first(self):
        self.assertEqual(self.ask(f"spoil {PLACES}")[0].split()[0], "0")

    def test_the_save_file_has_a_page_for_each(self):
        """All places, and behind them the page that every program knows."""
        self.assertEqual((hub.SAVE["offset"]+PLACES*saves.PAGE, hub.SAVE["length"]), (saves.PLACE["offset"], (PLACES+1)*saves.PAGE))
        self.assertIn(f"PLAYER_WORDS={saves.PAGE//4}", (ROOT/"src/players.h").read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()
