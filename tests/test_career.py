# SPDX-License-Identifier: Apache-2.0
"""The career's rules on the guest against the same rules in Python, with made-up events."""
import os
from itertools import permutations
from pathlib import Path
import random
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"scripts"), str(ROOT/"tests")]
import career
import convert
import demo
import pcgame
import presets
import style

COURSES = [str(row[0]) for row in demo.STREETS]
PRIZES = [[kind, number] for kind, (_, count) in career.KINDS.items() for number in range(count)]


def looks_of(draw, events):
    """What the looks of a car are worth, and the stars that some of the events ask for."""
    worth = [sorted(draw.sample(range(1, 90), style.LEVELS)) for _ in style.LOOKS]
    asked = {event["id"]: draw.randint(1, 4) for event in events["events"]
             if event["id"] and event["kind"] != career.SAFETY and draw.random() < (.6 if event["kind"] == career.TOURNAMENT else .1)}
    return worth, asked


def made_up(draw):
    """Events that wait for earlier ones in every possible way."""
    count = draw.randint(4, 40)
    cars = {f"CAR{i}": draw.randrange(1000, 9000) for i in range(draw.randint(1, 6))}
    events = []
    for number in sorted(draw.sample(range(1, career.SLOTS), count)):
        earlier = [event["id"] for event in events]
        kind = draw.choice((0, 0, 0, 1, 6, 8))
        mode = draw.choice(career.MODES)
        rivals = 0 if mode == "trial" else 3 if mode in ("knockout", "drift") else draw.randint(1, 3)
        events.append(dict(
            id=number, kind=kind, mode=mode, title=f"EVENT {number}", text="",
            stages=[[int(draw.choice(COURSES)), 3 if mode == "knockout" else draw.randint(1, 7)] for _ in range(draw.randint(3, 4) if kind == 1 else 1)],
            needs=draw.sample(earlier, min(len(earlier), draw.choice((0, 1, 1, 2, 6)))), any=draw.random() < .3,
            rivals=[dict(name=f"R{i}", skill=[draw.randrange(10) for _ in range(3)]) for i in range(rivals)],
            traffic=draw.randrange(4), band=1., limit=[60.]*3, purse=[draw.randrange(5000) for _ in range(3)], factor=[1.]*3,
            rewards=[draw.choice((["part", draw.randrange(9), draw.randint(1, 3)], ["part", draw.randrange(9), draw.randint(1, 3)],
                                  ["look", draw.randrange(3), draw.randint(1, 3)], ["coat", draw.randrange(10), draw.randint(1, 3)],
                                  ["zone", 0, draw.randint(1, 2)], ["car", draw.choice(list(cars))]))
                     for _ in range(draw.randint(0, 5))],
            prizes=draw.sample(PRIZES, draw.randint(1, 3)) if kind != career.SAFETY and draw.random() < .4 else []))
    first = dict(events[0], id=0, kind=0, needs=[], stages=events[0]["stages"][:1], purse=[20000]*3, rewards=[["car", "CAR0"]], prizes=[])
    dear = draw.choice((1, 1, 30))  # Some players can hardly pay for the looks of their car.
    return dict(events=[first, *events], final=events[-1]["id"], cars=cars,
                prices=[[draw.randrange(100, 3000) for _ in range(3)] for _ in range(9)],
                looks=[[0]*3, *([dear*draw.randrange(50, 900) for _ in range(3)] for _ in range(2))],
                coats=[[dear*draw.randrange(50, 900) for _ in range(3)] for _ in range(10)])


class Rules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which("clang") or shutil.which("cc")
        if not compiler:
            raise unittest.SkipTest("needs a C compiler for this PC")
        cls.folder = TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.exe = Path(cls.folder.name)/"career.exe"
        subprocess.run([compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-I", ROOT/"src",
                        ROOT/"tests/career.c", "-o", cls.exe], check=True, timeout=60)

    def play(self, table, moves, worth=None, asked=()):
        """The guest's answers to moves, one row each."""
        path, points = Path(self.folder.name)/"table.bin", demo.style()
        path.write_bytes(table+style.pack(dict(points, worth=worth or points["worth"]), (), asked))
        text = "".join(f"{name} {a} {b} {d}\n" for name, a, b, d in moves)
        out = subprocess.run([self.exe, path], input=text, capture_output=True, text=True, check=True, timeout=60).stdout
        return [line.split() for line in out.splitlines()]

    def compare(self, events, steps, draw):
        """Make moves in Python, then let the guest repeat them. Returns the player."""
        cars, (worth, asked) = list(events["cars"]), looks_of(draw, events)
        me = career.Career(events, asked, worth, style.stars(worth))
        safety = [event["id"] for event in events["events"] if event["kind"] == career.SAFETY]
        chances = [event["id"] for event in events["events"] if event["prizes"]]
        codes = {None: "0", "locked": "1", "money": "2", "safety": "3", "parts": "4", "stars": "5"}
        car = draw.choice(me.by_car and [car for car, by in me.by_car.items() if by in (0, career.NEVER)])
        level = draw.randrange(3)
        me.begin(level)
        me.choose(car)
        moves, expected = [("begin", cars.index(car), level, 0)], []

        def note(answer):
            opened = me.opened()
            unique = sum(1 << part+2 for part in me.gained if part in range(16, 25))  # Behind the two bits of each level.
            expected.append([answer, *map(str, (me.cash, me.earned, cars.index(me.car),
                                                sum(level << 2*part for part, level in enumerate(me.fitted))+unique,
                                                len(me.missing()), sum(1 << safety.index(number) for number in me.used), *me.stars(),
                                                *(int(me.free(event)) for event in me.by_zone), me.owes() or 0,
                                                sum(1 << chances.index(number) for number in me.taken), sum(1 << i for i in me.gained))),
                             *(f"{number}:{codes[me.lock(number)]}" for number in opened)])
        note("0")
        def look(kind, number, level):
            note(codes[me.look(kind, number, level)])
            moves.append(("look", kind, number, level))
        for _ in range(steps):
            opened = [number for number in me.opened() if me.lock(number) is None]
            if me.owes() is not None and draw.random() < .4:
                event = me.owes()
                prize = draw.choice([None, *me.events[event]["prizes"]])
                me.take(prize, draw.randint(1, 3))
                note(str(event))
                moves.append(("take", -1 if prize is None else career.bit(prize), 0, 0))
            what = draw.random()
            if what < .05:
                # All that a tournament asks for but stars, and the free looks.
                for part, level in me.missing():
                    note(codes[me.buy(part, level)])
                    moves.append(("buy", part, level, 0))
                look(0, 3, 3)
            elif what < .35:
                part, level = draw.randrange(9), draw.randrange(4)
                note(codes[me.buy(part, level)])
                moves.append(("buy", part, level, 0))
            elif what < .5:
                kind, number = draw.randrange(3), draw.randrange(8)
                look(kind, number, number and 1+number % 3)
            elif what < .6:
                kind, number = draw.randrange(10), draw.randrange(8)
                level = number and 1+number % 3
                note(codes[me.dress(kind, number, level)])
                moves.append(("dress", kind, number, level))
            elif what < .65:
                car = draw.choice(cars)
                note(codes[me.trade(car)])
                moves.append(("trade", cars.index(car), 0, 0))
            elif opened:
                number, level, won = draw.choice(opened), draw.randrange(3), draw.random() < .75
                note(str(me.finish(number, level, won)))
                moves.append(("finish", number, level, int(won)))
        table, _ = career.pack(events, COURSES, cars)
        for move, wanted, found in zip(moves, expected, self.play(table, moves, worth, asked), strict=True):
            self.assertEqual(found, wanted, move)
        return me

    def test_random_careers(self):
        draw = random.Random(11)
        for number in range(60):
            with self.subTest(career=number):
                self.compare(made_up(draw), 120, draw)

    def test_races_and_tournaments(self):
        draw, orders = random.Random(5), list(permutations(range(4)))
        for _ in range(12):
            events = made_up(draw)
            me, moves, expected = career.Career(events), [("begin", 0, 0, 0)], [None]
            for _ in range(200):
                number = draw.choice(events["events"])["id"]
                picks = [draw.randrange(24) for _ in range(4)]
                broken = [stage for stage in range(4) if draw.random() < .05]
                won, stage, points = me.race(number, [orders[k] for k in picks], broken)
                expected.append(str(1000*(2 if won else 3)+100*stage+points))
                moves.append(("run", number, sum(k*24**i for i, k in enumerate(picks)), sum(1 << i for i in broken)))
            table, _ = career.pack(events, COURSES, list(events["cars"]))
            found = [row[0] for row in self.play(table, moves)]
            self.assertEqual(found[1:], expected[1:])

    def test_the_made_up_career_has_an_end(self):
        events = demo.career()
        career.check(events)
        me = career.Career(events)
        me.begin(1)
        me.choose("COUPE")
        self.assertEqual(me.opened(), [1, 2])
        self.assertEqual(me.buy(2, 1), "locked")
        for _ in range(40):
            me.finish(me.opened()[0], 1, True)
            for part, level in me.missing():
                me.buy(part, level)
            if me.final in me.won:
                break
        self.assertEqual(me.won, {event["id"] for event in events["events"] if event["kind"] != career.SAFETY})
        self.assertEqual(me.opened(), [])
        self.assertIsNone(me.trade("HATCH"))

    def test_paint_is_free_and_lights_are_paid_once(self):
        me = career.Career(demo.career())
        me.begin(0)
        me.choose("COUPE")
        paint, tint, neon = range(3)
        self.assertEqual([me.look(paint, 9, level) for level in (1, 2, 3)], [None, "locked", "locked"])
        self.assertEqual(me.look(neon, 1, 1), "locked")
        for number in (1, 3):
            me.finish(number, 0, True)
        self.assertEqual([me.look(paint, 9, level) for level in (1, 2, 3)], [None]*3)  # Level 3 brings 2 along.
        me.cash = 400
        self.assertEqual([(me.look(*pick), me.cash) for pick in ((neon, 1, 1), (neon, 1, 1), (neon, 0, 0), (tint, 5, 2), (neon, 2, 1),
                                                                 (neon, 3, 1))],
                         [(None, 250), (None, 250), (None, 250), (None, 160), (None, 10), ("money", 10)])

    def test_a_part_of_the_body_is_paid_once(self):
        me = career.Career(demo.career())
        me.begin(0)
        me.choose("COUPE")
        front, rims = 0, 8
        self.assertEqual(me.dress(rims, 1, 1), "locked")
        me.finish(1, 0, True)
        me.cash = 700
        self.assertEqual([(me.dress(*pick), me.cash) for pick in ((rims, 1, 1), (rims, 2, 1), (rims, 1, 1), (rims, 0, 0), (rims, 3, 2),
                                                                  (front, 4, 1), (front, 5, 1))],
                         [(None, 440), (None, 180), (None, 180), (None, 180), ("locked", 180), (None, 80), ("money", 80)])

    def test_places_for_stickers_cost_nothing(self):
        me = career.Career(demo.career())
        me.begin(0)
        me.choose("COUPE")
        found = []
        for number in (1, 2, 3, 4, 6):
            me.finish(number, 0, True)
            found.append([me.free(event) for event in me.by_zone])
        self.assertEqual(found, [[False, False]]*3+[[True, False], [True, True]])
        events = demo.career()
        for event in events["events"]:
            event["rewards"] = [reward for reward in event["rewards"] if reward[0] != "zone"]
        me = career.Career(events)
        me.begin(0)
        me.choose("COUPE")
        self.assertEqual([me.free(event) for event in me.by_zone], [True, True])  # Nothing would unlock them.

    def test_one_prize_of_each_event(self):
        """A player who was away when an event got its prizes still has the choice."""
        me = career.Career(demo.career())
        me.begin(0)
        me.choose("COUPE")
        self.assertIsNone(me.owes())
        hood, rims = 3, 8
        for number in (2, 4, 3, 6):
            me.finish(number, 0, True)
        self.assertEqual(me.owes(), 4)
        with self.assertRaisesRegex(ValueError, "another event"):
            me.take(["body", 0], 1)
        me.take(["part", 6])
        self.assertEqual((me.owes(), me.gained, me.dress(hood, 5, career.PRIZE)), (6, {22}, "locked"))
        me.take(["body", 4], 5)
        self.assertEqual((me.owes(), me.gained, me.coat[hood], me.dress(rims, 3, career.PRIZE)), (None, {22, 4}, (5, 4), "locked"))
        self.assertEqual([me.dress(hood, *pick) for pick in ((0, 0), (5, career.PRIZE))], [None, None])  # It is the player's now.
        with self.assertRaisesRegex(ValueError, "nobody owes"):
            me.take()
        me.finish(5, 0, True)
        me.take()                         # This car has none of the parts. The next one gets its own.
        self.assertEqual((me.owes(), me.gained, me.taken), (None, {22, 4, 31}, {4, 5, 6}))

    def test_a_wide_body_counts_for_three(self):
        points = demo.style()
        me = career.Career(demo.career(), (), points["worth"], [0])
        me.finish(9, 0, True)
        me.take(["body", 0], 2)
        me.steps = [sum(row[career.PRIZE-1] for row in points["worth"][:3])]
        self.assertEqual((me.body, me.stars()[0]), (2, 1))

    def test_poor_player_gets_a_safety_race(self):
        events = demo.career()
        me = career.Career(events)
        me.begin(0)
        me.choose("COUPE")
        for number in (1, 2, 3, 4, 5, 6):
            me.finish(number, 0, True)
        me.cash = 100
        self.assertEqual(me.opened(), [7, 12])
        self.assertEqual((me.lock(7), me.lock(12), me.purse(12, 2)), ("safety", None, 375))
        me.finish(12, 2, False)
        self.assertEqual(me.opened(), [7, 12])   # There is only one. It starts again.
        me.cash = 100000
        self.assertEqual((me.opened(), me.lock(7)), ([7], "parts"))
        for part, level in me.missing():
            self.assertIsNone(me.buy(part, level))
        self.assertIsNone(me.lock(7))

    def test_a_tournament_asks_for_stars(self):
        events, points = demo.career(), demo.style()
        asked = style.asked(events, points, [{0, 1, 2, 3}]*(len(career.COATS)+len(career.LOOKS)))
        self.assertEqual(asked, {7: 1})
        me = career.Career(events, asked, points["worth"], style.stars(points["worth"]))
        me.begin(0)
        me.choose("COUPE")
        for number in (1, 2, 3, 4, 5, 6):
            me.finish(number, 0, True)
        me.cash = 100000
        for part, level in me.missing():
            me.buy(part, level)
        self.assertEqual((me.stars()[0], me.lock(7), me.opened()), (0, "stars", [7]))
        me.cash = me.stars()[1]-1
        self.assertEqual((me.opened(), me.lock(12)), ([7, 12], None))  # Nothing that the player can pay for would help.
        me.cash = 100000
        best = [max([level for level in (1, 2, 3) if me.free(me.by_coat[3*kind+level-1])], default=0) for kind in range(10)]
        for kind, level in enumerate(best):
            if level:
                self.assertIsNone(me.dress(kind, 1, level))
        self.assertEqual((me.stars()[0] >= 1, me.lock(7)), (True, None))


class Table(unittest.TestCase):
    def test_layout(self):
        source = (ROOT/"src/career.h").read_text("utf-8")
        self.assertIn(f"sizeof(CareerEvent)=={career.EVENT.size} && sizeof(CareerLoan)=={career.LOAN.size} && "
                      f"sizeof(CareerTable)=={career.HEAD.size}+", source)
        table, texts = career.pack(demo.career(), COURSES, list(demo.CARS))
        self.assertEqual(len(table), career.HEAD.size+career.SLOTS*career.EVENT.size+career.LOAN.size)
        self.assertEqual(struct.unpack_from("<4s2I", table), (b"NHC1", 10, 9))
        text = texts[4*career.TEXT:].split(b"\0")[0].decode("ascii")
        self.assertEqual(text, "IT LEAVES IN %. NOBODY WAITS FOR YOU.")
        self.assertEqual(len(texts) % career.SECTOR, 0)

    def test_rivals_have_their_own_cars(self):
        """The table has their places in the list of the disc. One whose car is not there drives any."""
        cars, events = [convert.solid_key(name) for name in (b"COMET", b"DRUM", b"ANVIL")], demo.career()
        table, _ = career.pack(events, COURSES, list(demo.CARS), cars)
        rows, counts = [list(row[22:34]) for row in career.EVENT.iter_unpack(table[career.HEAD.size:-career.LOAN.size])], set()
        self.assertEqual(list(table[career.HEAD.size-2:career.HEAD.size]), [4, 6])  # The events with places for stickers.
        for event in events["events"]:
            *skill, first, second, third = rows[event["id"]]
            self.assertEqual([first, second, third], [2, career.NEVER, 0][:len(event["rivals"])]+[career.NEVER]*(3-len(event["rivals"])))
            self.assertEqual([skill[i::3] for i in range(len(event["rivals"]))], [rival["skill"] for rival in event["rivals"]])
            counts.add(len(event["rivals"]))
        self.assertEqual(counts, {0, 1, 3})

    def test_disc_without_the_courses_has_no_career(self):
        self.assertIsNone(career.pack(demo.career(), COURSES[1:], list(demo.CARS)))
        self.assertIsNone(career.pack(demo.career(), COURSES, ["COUPE"]))

    def test_text(self):
        self.assertEqual(career.clean("It\u2019s 5% off, isn't it?"), "IT'S 5 OFF, ISN'T IT?")
        lines = career.wrap("word "*40)
        self.assertGreater(len(lines), 2)
        for line in lines:
            self.assertLessEqual(sum(map(career.advance, line)), career.LINE)

    def test_widths_are_those_of_the_guest(self):
        source = (ROOT/"src/instruments.h").read_text("utf-8")
        self.assertIn("return c==' ' || c==',' || c=='\\''?5:"
                      "c=='!' || c=='.' || c=='(' || c==')'?6:c=='I'?8:10;", source)
        self.assertEqual([career.advance(c) for c in " ,'!.()IA5"], [5, 5, 5, 6, 6, 6, 6, 8, 10, 10])

    def test_the_result_waits_until_it_is_settled(self):
        """The frame in which a race ends still counts as racing. It must not show a defeat."""
        source = (ROOT/"src/career_menu.h").read_text("utf-8")
        body = source[source.index("static void career_draw_result(void) {"):]
        self.assertLess(body.index("if(RUN->state==RUN_RACING) return;"), body.index("h_line("))

    def test_a_long_title_ends_behind_a_word(self):
        self.assertEqual(career.headline("PIZZA RUN"), "PIZZA RUN")
        title = career.headline("ONCE AROUND THE HARBOR AND BACK BEFORE DAWN")
        self.assertEqual(title, "ONCE AROUND THE HARBOR AND BACK BEFORE...")
        self.assertLessEqual(sum(map(career.advance, title)), career.COLUMN)

    def test_bad_tables_are_refused(self):
        for change in (dict(needs=[50]), dict(stages=[]), dict(rivals=[]), dict(title="X"*60), dict(traffic=9), dict(prizes=[["part", 9]]),
                       dict(prizes=[["body", kind] for kind in range(4)])):
            events = demo.career()
            events["events"][1].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                career.check(events)
        events = demo.career()
        events["events"][0]["prizes"] = [["body", 0]]  # The first race is in somebody else's car.
        with self.assertRaisesRegex(ValueError, "prizes"):
            career.check(events)
        for name in ("prices", "looks", "coats"):
            events = demo.career()
            events[name].pop()
            with self.subTest(short=name), self.assertRaises(ValueError):
                career.check(events)


def chunk(tag, payload):
    return struct.pack("<II", tag, len(payload))+payload


def stored(event, cars):
    """An event as the PC game has it."""
    raw = bytearray(0x14c)

    def put(offset, form, *values):
        struct.pack_into("<"+form, raw, offset, *values)

    put(0, "3I", event["id"], event["kind"], career.MODES.index(event["mode"]))
    put(0x18, "I", event["stars"])
    for name, offset in (("limit", 0x1c), ("purse", 0x28), ("factor", 0x13c)):
        put(offset, "3f", *event[name])
    kinds = dict(part=career.CATEGORIES, look=career.LOOKS, coat=career.COATS, body=(career.WIDE, *career.COATS), vinyls=(career.VINYLS,))
    rows = [(0, kinds[what][value], *level) if what in kinds else (0, career.ZONES, level[0]+1) if what == "zone" else (2, cars[value], 0)
            for what, value, *level in event["rewards"]]+[(0, kinds[what][value], career.PRIZE) for what, value in event["prizes"]]
    if len(rows) < 5:
        rows.append((0, career.CATEGORIES[1], career.PRIZE))  # A unique suspension changes nothing about any car.
    for i, row in enumerate(rows):
        put(0x38+12*i, "3I", *row)
    for i, (track, laps) in enumerate(event["stages"]):
        put(0x78+4*i, "hBB", track%convert.BACKWARD+1000, laps, track >= 2000)
    put(0x74, "I", len(rows))
    put(0x98, "I", len(event["stages"]))
    put(0x9c, f"{len(event['needs'])}h", *event["needs"])
    put(0xa8, "HH", event["any"], len(event["needs"]))
    for i, rival in enumerate(event["rivals"]):
        put(0xd4+0x1c*i, "8s4xI3h", rival["name"].encode(), rival["car"], *rival["skill"])
    put(0x128, "IfxxxxI", len(event["rivals"]), event["band"], event["traffic"])
    if event["id"] == 0:
        put(career.LENT, "I", presets.named("a_friends_car"))
    return bytes(raw)


class Files(unittest.TestCase):
    def test_the_tables_lie_in_containers(self):
        """The made-up career goes through files like those of the PC game and comes back the same. The game has no words for
        its first event."""
        made = demo.career()
        made["events"][0].update(title=career.FIRST[0], text=career.FIRST[1])
        # The last event of the PC game has a number of its own.
        for event in made["events"]:
            event["id"] = {made["final"]: career.FINAL}.get(event["id"], event["id"])
        made["events"].sort(key=lambda event: event["id"])
        keys = {car: convert.solid_key(car.encode()) for car in made["cars"]}
        texts = {f"EVENT_{event['id']}_{name}": event[key].replace("\n", "^") for event in made["events"][1:]
                 for name, key in (("TITLE", "title"), ("DESCRIPTION", "text"))}
        words, offsets = b"", []
        for text in texts.values():
            offsets.append(len(words))
            words += text.encode("cp1252")+b"\0"
        table = b"".join(struct.pack("<II", convert.solid_key(name.encode()), at) for name, at in zip(texts, offsets))
        cars = b""
        for car, worth in made["cars"].items():
            row = bytearray(0xc90)
            row[:len(car)] = car.encode()
            struct.pack_into("<i", row, 0xc7c, worth)
            cars += row
        # Paint has a price in the files, but the game never asks for it.
        prices = b"".join(struct.pack("<4i16x", category, *row) for category, row in
                          zip(career.CATEGORIES+career.LOOKS+career.COATS, [*made["prices"], [9, 9, 9], *made["looks"][1:], *made["coats"]]))
        events = b"".join(stored(event, keys) for event in reversed(made["events"]))
        lent = pcgame.presets([("SOMEBODY", "HATCH", []), ("A_Friends_Car", made["loan"]["car"], [*made["loan"]["parts"], (presets.HOOD_DECAL, 5)])])
        with TemporaryDirectory() as folder:
            for name, raw in {"FrontEnd/FrontB.lzc": chunk(0x1234, bytes(8))+chunk(0x80034a00, chunk(0x34a01, prices)+chunk(0x34a02, events))+lent,
                              "Global/GLOBALB.BUN": chunk(0x34600, bytes(8)+cars),
                              "Languages/English.bin": chunk(0x39000, struct.pack("<IIII", 16, len(texts), 16, 16+len(table))+table+words)}.items():
                path = Path(folder)/name
                path.parent.mkdir()
                path.write_bytes(raw)
            found = career.read(folder, made["cars"])
        self.assertEqual(found, dict(made, final=career.FINAL))


@unittest.skipUnless(os.getenv("NSFU_TEST_DATA"), "private media is optional")
class Private(unittest.TestCase):
    def test_the_whole_career(self):
        events = career.read(os.environ["NSFU_TEST_DATA"], convert.CARS)
        self.assertLessEqual({track for event in events["events"] for track, _ in event["stages"]}, set(convert.COURSES))
        for level in range(3):
            me = career.Career(events)
            me.begin(level)
            me.choose(min(me.offered(), key=me.worth.get))
            for _ in range(300):
                opened = [number for number in me.opened() if me.lock(number) is None]
                if me.final in me.won or not opened:
                    break
                me.finish(opened[0], level, True)
                for part, step in me.missing():
                    me.buy(part, step)
            self.assertIn(me.final, me.won)


if __name__ == "__main__":
    unittest.main()
