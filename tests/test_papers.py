# SPDX-License-Identifier: Apache-2.0
"""The rankings, magazines, records, credits and the player's name: how they come from the PC game's files, and the rules of the
guest against the same rules in Python."""
from pathlib import Path
import random
import re
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"scripts"), str(ROOT/"tests")]
import career
import covers
import demo
import demo_papers
import instruments
import papers
import pcgame
import stickers

COURSES = [str(row[0]) for row in demo.STREETS]
EVENTS = career.EVENTS
MENU = (ROOT/"src/papers_menu.h").read_text("utf-8")
KEYS = re.search(r'name_key\[NAME_KEYS\+1\]="(.*)"', (ROOT/"src/name.h").read_text("utf-8"))[1]


class Rules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which("clang") or shutil.which("cc")
        if not compiler:
            raise unittest.SkipTest("needs a C compiler for this PC")
        cls.folder = TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        folder = Path(cls.folder.name)
        cls.exe = folder/"papers.exe"
        # Its headers have functions for the paint as well.
        subprocess.run([compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function", "-I", ROOT/"src", ROOT/"tests/papers.c", "-o", cls.exe],
                       check=True, timeout=60)
        cls.made, cls.career = demo_papers.read(), demo.career()
        lent = dict(car=0)
        cls.files = [folder/name for name in ("career.bin", "papers.bin", "credits.bin")]
        lines = [*papers.OWN, *cls.made["credits"]]
        cls.lines = lines
        # Every third magazine has no cover, and one more is not on the disc.
        cls.covers = [None if i % 3 == 2 else dict(turn=[(-1)**k*(1000*i+k) for k in range(12)], light=5*i) for i in range(papers.ISSUES)]
        cls.sectors = [0 if i in (1, 2) else 5000+600*i for i in range(papers.ISSUES)]
        for path, raw in zip(cls.files, (career.pack(cls.career, COURSES, list(cls.career["cars"]), [], None)[0],
                                         papers.pack(dict(cls.made, covers=cls.covers), COURSES, (900, 2), cls.sectors), papers.rolled(lines))):
            path.write_bytes(raw)

    def ask(self, *questions):
        """The answers of the guest, a line for each question."""
        text = "\n".join(" ".join(map(str, row)) for row in questions)+"\n"
        done = subprocess.run([self.exe, *self.files], input=text, capture_output=True, text=True, check=True, timeout=60)
        return done.stdout.splitlines()

    def test_places_and_magazines(self):
        """Whatever the player has won, fitted and put on, the guest shows the same place and gives the same magazines as the rules
        in Python."""
        draw, questions, wanted, seen = random.Random(4), [], [], set()
        numbers = [event["id"] for event in self.career["events"]]
        for _ in range(600):
            won = set(draw.sample(numbers, draw.randint(0, len(numbers))))
            low, least = draw.randrange(4), draw.randrange(4)
            parts = [draw.randint(least, 4) for _ in range(9)]
            level = [draw.randint(low, 4) if at < 10 else draw.randint(min(low, 3), 3) for at in range(13)]
            vinyl, decal, stars = draw.randint(low, 4), draw.randint(min(low, 3), 3), draw.randrange(1500)
            four = papers.looks(level, vinyl, decal)
            issues = papers.earned(self.made, won, parts, stars/256, four)
            seen |= issues
            # The guest keeps a unique part apart from its three levels.
            questions.append(("won", len(won), *won, *parts, stars, vinyl, decal, *level))
            wanted.append(" ".join(map(str, [*(papers.place(self.made, won, page) for page in range(papers.PAGES)),
                                             papers.last(self.career, won), sum(1 << issue for issue in issues)])))
        self.assertEqual(self.ask(*questions), wanted)
        self.assertEqual(seen, set(self.made["issues"].values()) | set(range(papers.TASKS["parts"], papers.TASKS["records"])))

    def test_records(self):
        """A lap has to be faster than the record and a drift has to bring more, each on its own kind of course."""
        rows, wanted = [], []
        for kind, course in dict(circuit="1001", knockout="1002", sprint="1102", drag="1201", drift="1302").items():
            goal, laps = self.made["records"][course], 3
            better, equal = (goal*laps+1, goal*laps) if kind == "drift" else (goal-1, goal)
            issue = papers.TASKS["records"]+papers.RECORDS.index("circuit" if kind == "knockout" else kind)
            for value, given in ((better, 1 << issue), (equal, 0), (0, 0)):
                rows.append(("record", COURSES.index(course), EVENTS[kind], value, laps))
                wanted.append(str(given))
        rows += [("record", COURSES.index("1001"), 1, 5, 1), ("record", len(COURSES), 0, 5, 1), ("record", 64, 0, 5, 1), ("record", 4000, 0, 5, 1)]
        self.assertEqual(self.ask(*rows), wanted+["0"]*4)  # A Drift Attack, and courses that nobody knows.

    def test_the_covers(self):
        """Where each one is on the disc, and its camera."""
        wanted = [[lba, cover["light"], *cover["turn"]] if cover and lba else [0]*14 for cover, lba in zip(self.covers, self.sectors)]
        self.assertEqual([[*map(int, line.split())] for line in self.ask(*(("cover", i) for i in range(papers.ISSUES)))], wanted)
        header = (ROOT/"src/papers.h").read_text("utf-8")
        behind, mask = (int(re.search(name+r"=(\d+)", header)[1]) for name in ("COVER_SECTORS", "MASK_SECTORS"))
        self.assertEqual((2048*behind, 2048*mask), (2*640*480, 2*covers.MASK**2))

    def test_the_best_place_of_a_sticker(self):
        """The hood is worth more than the sides, and these more than the windows. A plate or a name of the car is no sticker."""
        levels = {"windshield": 1, "rear window": 1, "hood": 3}
        rows = [(zone, stickers.SLOTS[zone]+i) for zone in stickers.ZONES for i in range(stickers.LAYOUTS.get(zone, ((1, 0),))[0][0])]
        self.assertEqual(len(rows), 1+1+6+6+1+1+4)
        self.assertEqual(self.ask(*(("decal", at, 1) for _, at in rows)), [str(levels.get(zone, 2)) for zone, _ in rows])
        self.assertEqual(self.ask(("decal", rows[0][1], 0)), ["0"])

    def test_the_credits(self):
        """They can be read in both directions."""
        *lines, counts = self.ask(("roll",))
        self.assertEqual(lines, [f"{1+size}{text}" for size, text in self.lines])
        high = [int(n) for n in re.search(r"roll_high\[\]=\{([\d,]+)\}", (ROOT/"src/papers.h").read_text())[1].split(",")]
        self.assertEqual(counts, f"{len(lines)} {len(lines)} {sum(high[1+size] for size, _ in self.lines)}")

    def test_the_name(self):
        erase, done = KEYS.index("<"), KEYS.index(">")
        self.assertEqual((len(KEYS), erase, done, sorted(set(KEYS))), (40, 28, 29, sorted(KEYS)))

        def typed(text):
            return [KEYS.index(c) for c in text]
        for keys, wanted in {
                tuple(typed("NOVA 7")): "63[NOVA 7][NOVA 7][NOVA 7]", tuple([erase, *typed(" A ")]): "3[A ][A][A]", (): "0[][][]",
                tuple([*typed("AB"), erase, erase, erase, done]): "60[][][]", tuple(typed("ABCDEFGHIJ")): "1020[ABCDEFGH][ABCDEFGH][ABCDEFGH]"}.items():
            with self.subTest(keys=keys):
                self.assertEqual(self.ask(("name", len(keys), *keys)), [wanted])

    def test_a_damaged_name(self):
        """It is either whole or gone."""
        def kept(raw):
            return self.ask(("bytes", *raw.ljust(12, b"\0")))[0][1:-1]
        self.assertEqual([kept(raw) for raw in (b"NOVA", b"A-B 12", b"ABCDEFGH", b"")], ["NOVA", "A-B 12", "ABCDEFGH", ""])
        for raw in (b"nova", b" NOVA", b"N\0VA", b"ABCDEFGHI", b"D\x80", b"A%", b"\0\0\0\0\0\0\0\0\0\0\0A"):
            with self.subTest(raw=raw):
                self.assertEqual(kept(raw), "")


class Files(unittest.TestCase):
    def test_from_the_game(self):
        """The made-up papers go through files like those of the PC game and come back the same."""
        made = demo_papers.read()
        with TemporaryDirectory() as folder:
            pcgame.write_papers(folder, made)
            found = papers.read(folder)
        self.assertEqual(found, made)

    def test_pages_without_an_event(self):
        """An event tells what a page ranks. The others get what is left."""
        self.assertEqual(papers.pages({}), list(papers.MODES))
        self.assertEqual(papers.pages({3: (1, 4, "circuit"), 4: (1, 2, "drag"), 5: (1, 1, "drag")}), ["circuit", "drag", "drift", "sprint"])
        self.assertEqual(papers.pages({3: (0, 4, "sprint")}), ["sprint", "drag", "drift", "circuit"])

    def test_letters(self):
        self.assertEqual(papers.plain("Jos\u00e9 M\u00fcller-\u00d8st & S\u00f6hne\u2122 100% \u201cfast\u201d"), "JOSE MULLER-OST AND SOHNE 100 FAST")
        self.assertEqual(papers.wrap("AAAA BBBB II CCCC", 90), ["AAAA BBBB", "II CCCC"])
        self.assertEqual(papers.wrap("", 90), [])

    def test_a_package_keeps_them(self):
        made = demo_papers.read()
        with TemporaryDirectory() as folder:
            self.assertIsNone(papers.load(folder, "base"))
            papers.keep(folder, "base", made)
            self.assertEqual(papers.load(folder, "base"), dict(made, covers=[None]*papers.ISSUES))
            with self.assertRaises(ValueError):
                papers.load(folder, "another")

    def test_what_the_guest_cannot_show(self):
        for name, value in dict(racers=["A"]*63, modes=["circuit"]*4, lists=[], ranks={"3": [4, 1]}, issues={"1": 0, "2": 0}, magazines=[],
                                records={"1001": 0}, credits=[[4, "X"]]).items():
            with self.subTest(name=name), self.assertRaises(ValueError):
                papers.check(dict(demo_papers.read(), **{name: value}))
        with self.assertRaises(ValueError):
            papers.rolled([(1, "A"*100)]*600)

    def test_the_table(self):
        """How the guest finds everything in it. tests/papers.c has the same structure from the header."""
        made = demo_papers.read()
        raw = papers.pack(made, COURSES, (900, 2))
        self.assertEqual((len(raw), f"sizeof(PaperTable)=={len(raw)}," in (ROOT/"src/papers.h").read_text("utf-8")), (papers.BYTES, True))
        self.assertEqual(papers.HEAD.unpack_from(raw), (b"NHN1", papers.ISSUES, 2, 900, *(EVENTS[mode] for mode in made["modes"])))
        self.assertEqual(papers.table_of(raw), dict(
            racers=made["racers"], modes=[EVENTS[mode] for mode in made["modes"]], lists=made["lists"], ranks=made["ranks"], issues=made["issues"],
            records=[made["records"].get(course, 0) for course in COURSES]+[0]*(papers.COURSES-len(COURSES)), magazines=made["magazines"], credits=(900, 2),
            covers=[None]*papers.ISSUES))


class Letters(unittest.TestCase):
    def test_the_hints_fit(self):
        """How to get each magazine, on one line of the page."""
        hints = re.findall(r'"([^"]*)"', re.search(r"how\[\]=\{(.*?)\};", MENU, re.S)[1])
        self.assertEqual(len(hints), 1+papers.ISSUES-papers.RACES)
        for text in hints:
            with self.subTest(text=text):
                self.assertEqual(career.clean(text), text)
                self.assertLessEqual(sum(map(career.advance, text)), 552)

    def test_our_own_lines(self):
        for size, text in papers.OWN:
            with self.subTest(text=text):
                self.assertEqual(papers.plain(text), text)
                self.assertLessEqual(sum(map(career.advance, text))*(2 if size == 3 else 1), papers.COLUMN)
                if size == 3:  # The large letters have no other signs.
                    self.assertRegex(text, r"^[A-Z0-9 -]+$")


if __name__ == "__main__":
    unittest.main()
