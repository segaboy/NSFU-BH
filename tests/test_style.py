# SPDX-License-Identifier: Apache-2.0
"""The style points on the guest against the same rules in floating point, with made-up tables and drives."""
import json
import math
import os
from pathlib import Path
import random
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import career
import demo
import skins
import style

FIELDS = ("live", "purge", "speed", "slip", "time", "place", "racers", "gate", "lap", "hit", "car_hit", "traffic_hit",
          "back", "valid", "gaining", "chain", "air")
CARS = 6
AWAY = (1 << 20, 0, 0, 0)


def made_up(draw):
    """A table with rows of every kind."""
    items = []
    for i in range(style.ITEMS):
        lasting = i in (style.SLIDE, style.AIR, style.DRAFT) or (i == style.PURGE and draw.random() < .5)
        rate = draw.uniform(20, 400)
        if i in (style.WALL, style.TRAFFIC):
            rate = -rate/(10 if i == style.WALL else 1)
        if i == style.TIME:
            rate /= 5
        items.append(dict(
            lasting=lasting, kinds=draw.choice((15, 15, 15, 15, 1, 2, 4, 8, 9, 0)), rate=rate,
            least=300*3**(i-style.LONG) if style.LONG <= i <= style.LONGEST else draw.uniform(0, 1.2) if lasting else 0.,
            pause=draw.uniform(.05, .8), limit=draw.uniform(0, .3)*rate, cap=draw.choice((0, 0, 0, 3))*rate,
            top=draw.randint(1, 5), climb=draw.randint(0, 2), most=draw.choice((-1, -1, -1, 1, 4))))
    return dict(items=items, worth=[sorted(draw.randrange(1, 200) for _ in range(style.LEVELS)) for _ in style.LOOKS])


def drive(draw, steps, countdown=162):
    """A made-up race: how the player drives, and the cars that go by."""
    speed, gate, chain, valid, now = 0., 0, 0, False, []
    careful = draw.random() < .3
    wave, swing = draw.uniform(.01, .05), draw.uniform(4, 24)
    flight = steps  # When the car leaves the ground, and it is there again after .5 to 2 s.
    cars = [[draw.uniform(-40, 80), draw.uniform(-5, 5), draw.uniform(10, 50), draw.uniform(-2, 2)] for _ in range(CARS)]
    for step in range(steps):
        live = step >= countdown
        f = dict.fromkeys(FIELDS, 0)
        f.update(live=int(live), racers=4, place=1+(step//700+steps) % 4, time=max(0, step-countdown), side=0, car=[])
        if live:
            speed = min(75, max(0, speed+draw.uniform(-.5, .55)))
            slip = swing*math.sin(step*wave)*(1 if step//400 % 3 else .1)
            if draw.random() < .003:
                gate += 1
            f.update(speed=round(256*speed), slip=round(256*slip), side=round(256*draw.uniform(-2, 2)), gate=gate, lap=gate//3,
                     back=int(draw.random() < .001))
            if draw.random() < .006:
                hit = round(256*(1 if careful else min(60, draw.expovariate(.2))))
                f["hit"] = hit
                f["car_hit"] = hit if draw.random() < .6 else 0
                f["traffic_hit"] = f["car_hit"] if draw.random() < .6 else 0
            valid = draw.random() > .002 if valid else draw.random() < .01
            chain = chain+draw.randrange(60) if valid else 0
            f.update(valid=int(valid), gaining=int(valid and draw.random() < .9), chain=chain)
            if step > flight+120 or flight == steps:
                flight, long = step+draw.randrange(400), draw.randrange(30, 120)
            if 0 <= step-flight < long:
                f["air"] = round(900*(step-flight)*(long-(step-flight))/3600)
        else:
            f["purge"] = int(draw.random() < .3)
        for car in cars:
            car[0] += (car[2]-speed)/60
            car[1] += car[3]/60
            if not -60 < car[0] < 90 or abs(car[1]) > 9:
                car[:] = [draw.choice((-50, 80)), draw.uniform(-5, 5), draw.uniform(10, 50), draw.uniform(-2, 2)]
            f["car"].append(tuple(round(256*v) for v in car) if draw.random() < .9995 else AWAY)
        now.append(f)
    return now


def packed(f):
    cars = [*f["car"], *[AWAY]*(CARS-len(f["car"]))]
    return struct.pack("<43i", *(f[name] for name in FIELDS[:-1]), CARS, *(n for car in cars for n in car), f["side"], f["air"])


def gaps(f):
    """The distance to the outline of each other car in metres, and how fast it goes by."""
    return [(math.hypot(max(0, abs(ahead)/256-4.25), max(0, abs(across)/256-1.75)),
             math.hypot(f["speed"]-speed, f["side"]-side)/256) for ahead, across, speed, side in f["car"]]


class Rules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which("clang") or shutil.which("cc")
        if not compiler:
            raise unittest.SkipTest("needs a C compiler for this PC")
        cls.folder = TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.exe = Path(cls.folder.name)/"style.exe"
        subprocess.run([compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-ftrapv", "-I", ROOT/"src",
                        ROOT/"tests/style.c", "-o", cls.exe], check=True, timeout=60)

    def guest(self, table, *what, data=b"", **more):
        path = Path(self.folder.name)/"table.bin"
        path.write_bytes(style.pack(table, **more))
        out = subprocess.run([self.exe, path, *map(str, what)], input=data, capture_output=True, check=True, timeout=60).stdout
        return [list(map(int, line.split())) for line in out.decode().splitlines()]

    def race(self, table, steps, kind, laps=3, limit=0, lost=0):
        """Drive on the guest and in Python. Returns both sums, both messages for each step, and what each item paid."""
        *rows, totals = self.guest(table, "race", kind, laps, limit, lost, data=b"".join(map(packed, steps)))
        me, found = style.Points(table["items"], kind), []
        for i, (f, row) in enumerate(zip(steps, rows, strict=True)):
            f = dict(f, gaps=gaps(f), draft=row[1]/256)
            if i+1 < len(steps):
                me.update(f)
            else:
                me.finish(f, laps, limit, lost)
            if i & 1:
                me.read()
            found.append((me.sum, (me.shown() or [-1, 0, 0])[:3]))
        return rows, found, totals, [int(t["total"]) for t in me.tally]

    def test_random_races(self):
        draw = random.Random(7)
        paid, apart = set(), 0
        for number in range(48):
            kind = (style.CIRCUIT, style.DRAG, style.DRIFT, style.SPRINT)[number % 4]
            table, steps = made_up(draw), drive(draw, 3000)
            lost = draw.choice((0, 0, style.WRECK, style.ENGINE)) if kind == style.DRAG else 0
            limit = steps[-1]["time"]+draw.choice((-100, 900))
            if draw.random() < .3:
                steps = [dict(f, racers=1) for f in steps]
            rows, found, totals, wanted = self.race(table, steps, kind, steps[-1]["lap"]+draw.randint(0, 1), limit, lost)
            with self.subTest(race=number, kind=kind):
                for i, (mine, other) in enumerate(zip(totals, wanted, strict=True)):
                    self.assertAlmostEqual(mine, other, delta=max(2, .02*abs(other)), msg=f"item {i}")
                paid |= {i for i, points in enumerate(totals) if points}
                for row, (total, (item, points, level)) in zip(rows, found):
                    apart += abs(row[0]-total) > max(4, .02*sum(map(abs, wanted))) or [row[2], row[4]] != [item, level] or \
                        abs(row[3]-points) > max(2, .02*abs(points))
        self.assertLess(apart, 48*3000/200)
        self.assertEqual(paid, {style.WALL, style.CHAIN, *range(style.LONG, style.LONG+5), style.SLIDE, style.AIR, style.VICTORY, style.PURGE,
                                style.TRAFFIC, style.LEAD, style.SECTION, style.LAP, style.RACE, style.MISS, style.DRAFT,
                                style.TIME, style.START, style.WRECK, style.ENGINE})

    def test_the_slipstream_of_one_car(self):
        draw, steps = random.Random(11), []
        for _ in range(500):
            f = dict.fromkeys(FIELDS, 0)
            ahead = [draw.choice((draw.uniform(-70, 0), *[draw.uniform(4.25, 70)]*4)) for _ in range(CARS)]
            steps.append(dict(f, side=0, car=[tuple(round(256*v) for v in (far, draw.gauss(0, .15)*far, draw.uniform(0, 80), draw.gauss(0, 2)))
                                              for far in ahead]))
        rows = self.guest(demo.style(), "draft", data=b"".join(map(packed, steps)))
        pairs = [(got/256, style.draft(*(v/256 for v in car))) for f, row in zip(steps, rows, strict=True) for got, car in zip(row, f["car"])]
        apart = [abs(got-wanted) for got, wanted in pairs if got or wanted]
        self.assertGreater(sum(wanted > .3 for _, wanted in pairs), 200)
        # Close to the car, the edge of its shelter is not quite where it was.
        self.assertLess(sum(far > .06 for far in apart), len(apart)/50)
        self.assertLess(max(apart), .3)

    def pass_by(self, across, theirs=20., mine=50., hit=0, steps=150):
        """How often it was close when the player went past one car. across is the way between the middles of both."""
        table, rows = demo.style(), []
        for step in range(steps):
            ahead = 35+(theirs-mine)*step/60
            f = dict.fromkeys(FIELDS, 0)
            f.update(live=1, racers=2, place=2, time=step, speed=round(256*mine), side=0)
            f["car"] = [tuple(round(256*v) for v in (ahead, across, theirs, 0))]
            if step == hit and hit:
                f["hit"] = f["car_hit"] = 256*9
            rows.append(f)
        totals = self.race(table, rows, style.CIRCUIT)[2]
        return totals[style.MISS]/table["items"][style.MISS]["rate"]

    def test_a_close_pass_counts_once(self):
        self.assertEqual(self.pass_by(1.75+1.2), 1)
        self.assertEqual(self.pass_by(-1.75-1.2), 1)
        for name, more in dict(far=dict(across=1.75+1.6), touching=dict(across=1.7), slow=dict(across=2.9, theirs=32),
                               after_a_hit=dict(across=2.9, hit=65), not_past_yet=dict(across=2.9, steps=70)).items():
            with self.subTest(name):
                self.assertEqual(self.pass_by(**more), 0)

    def test_time_in_the_air(self):
        """It counts from .5 s and .75 m on, until the car is down again, and not for one that ends in the gap."""
        table = demo.style()
        item = table["items"][style.AIR]

        def jump(long, high, **more):
            steps = [dict.fromkeys(FIELDS, 0) | dict(live=1, racers=2, place=2, time=i, speed=256*40, side=0, car=[]) for i in range(200)]
            for i in range(long):
                steps[50+i]["air"] = high
            for i, name in more.values():
                steps[i][name] = 256*9 if name == "hit" else 1
            return self.race(table, steps, style.SPRINT)[2][style.AIR]

        pays = item["rate"]/style.STEPS
        self.assertAlmostEqual(jump(90, 200), 90*pays, delta=2*pays)
        self.assertEqual([jump(15, 200), jump(90, 75), jump(90, 200, lost=(139, "back"))], [0, 0, 0])
        # Who was just hit has to wait for half a second. Then a hit in the air changes nothing any more.
        self.assertAlmostEqual(jump(90, 200, hit=(45, "hit")), 65*pays, delta=2*pays)
        self.assertAlmostEqual(jump(90, 200, hit=(100, "hit")), 90*pays, delta=2*pays)

    def test_the_stars_of_a_car(self):
        draw = random.Random(3)
        for table in (demo.style(), made_up(draw), made_up(draw)):
            levels = [[draw.choice((0, 0, 1, 2, 3, 4)) for _ in style.LOOKS] for _ in range(200)]+[[level]*len(style.LOOKS) for level in range(5)]
            rows = self.guest(table, "stars", data=" ".join(str(level) for row in levels for level in row).encode())
            for row, (stars, paid) in zip(levels, rows, strict=True):
                wanted = style.reputation(table, row)
                self.assertAlmostEqual(stars/256, wanted, delta=.01)
                self.assertEqual(paid, 100*max(1, stars >> 8))
            self.assertEqual([rows[i][0] for i in (-5, -2, -1)], [0, 5*256, 5*256])

    def test_the_prizes_come_one_after_the_other(self):
        vinyls = [dict(points=points, group=group, level=level, name=name) for points, group, level, name in
                  ((900, 0, 1, "TEAR 1"), (0, 0, 2, "FREE"), (None, 15, 0, "NEVER"), (4000, 15, 0, "MOON"), (900, 1, 1, "TEAR HOOD 1"))]
        found = style.prizes(dict(ONE=dict(vinyls=vinyls), TWO=dict(vinyls=vinyls[:2]+[dict(vinyls[3], points=2500)])))
        self.assertEqual(found, [(900, "TEAR 1"), (900, "TEAR HOOD 1"), (2500, "MOON"), (4000, "MOON")])
        self.assertEqual([style.prize(found, row["points"]) for row in vinyls], [1, 0, 255, 4, 1])
        counts = self.guest(demo.style(), "prizes", data=b"0 899 900 2499 2500 3999 4000 99999999", found=found)
        self.assertEqual([count for count, in counts], [0, 0, 2, 2, 3, 3, 4, 4])
        with self.assertRaisesRegex(ValueError, "too many prizes"):
            style.prizes(dict(ONE=dict(vinyls=[dict(row, points=1+i) for i, row in enumerate(vinyls*30)])))


def chunk(tag, payload):
    return struct.pack("<II", tag, len(payload))+payload


def stored(table, before=0):
    """The items in a chunk as the PC game has them. before is the number of bytes in front of it in its file."""
    rows = b"".join(struct.pack("<6xBB5f3bx", item["lasting"], item["kinds"], *(item[name] for name in ("least", "pause", "limit", "cap", "rate")),
                                item["top"], item["climb"], item["most"]) for item in table["items"])
    return chunk(0x34a07, bytes(-(before+8) % 16)+rows)


def rewards(rows):
    """Points, a kind and the key of what they unlock."""
    return chunk(0x34a08, b"\x11"*8+b"".join(struct.pack("<iH2xI20x", *row) for row in rows))


class Files(unittest.TestCase):
    def read(self, worth, more=b""):
        """What style.py makes of files like those of the PC game, with these points for looks."""
        rows = b"".join(struct.pack("<8i", category, 1, 2, 3, *row) for (category, _), row in zip(style.LOOKS, worth))
        first = chunk(0x34600, bytes(20))
        with TemporaryDirectory() as folder:
            for name, raw in {"FrontEnd/FrontB.lzc": chunk(0x1234, bytes(8))+chunk(0x80034a00, chunk(0x34a01, rows)),
                              "Global/GLOBALB.BUN": first+more, "game/checksums.json": b""}.items():
                (Path(folder)/name).parent.mkdir()
                (Path(folder)/name).write_bytes(raw)
            return style.write(Path(folder)/"game", folder), json.loads((Path(folder)/"game"/style.FILE).read_text("utf-8"))

    def test_the_tables_lie_in_containers(self):
        made = demo.style()
        items = stored(made, 28)
        facts, found = self.read(made["worth"], items)
        self.assertEqual(facts, dict(items=sum(item["kinds"] > 0 for item in made["items"]), stars=style.stars(made["worth"])))
        self.assertEqual(found["worth"], made["worth"])
        for item, wanted in zip(found["items"], made["items"], strict=True):
            self.assertEqual({name: round(value, 4) for name, value in item.items()}, wanted)
        with self.assertRaisesRegex(ValueError, "no points for looks"):
            self.read(made["worth"][:-1], items)
        with self.assertRaisesRegex(ValueError, "no style points"):
            self.read(made["worth"])

    def test_what_the_points_unlock(self):
        rows = [(900, 0, style.key("TEAR1")), (300, 0, style.key("TEAR1")), (700, 2, style.key("ALLCARS_BODY_2")), (800, 2, style.key("MOON")),
                (50, 3, style.key("MOON")), (20, 0, style.key("MOON"))]
        found = style.thresholds(chunk(0x34600, bytes(12))+rewards(rows))
        group = skins.GROUPS.index
        wanted = {("COUPE", group("TEAR"), 1, 5): 300, ("COUPE", group("TEAR"), 2, 5): None, ("COUPE", group("TEAR HOOD"), 1, 5): None,
                  ("COUPE", group("BODY"), 0, style.key("COUPE_BODY_2")): 700, ("HATCH", group("BODY"), 0, style.key("COUPE_BODY_2")): None,
                  ("COUPE", group("BODY"), 0, style.key("COUPE_BODY_3")): None, ("COUPE", group("UNIQUE"), 0, style.key("MOON")): 800,
                  ("COUPE", group("MAKERS"), 0, style.key("SUN")): None}
        self.assertEqual({what: style.unlocked(found, *what) for what in wanted}, wanted)
        self.assertEqual([style.prize([(300, "A"), (700, "B")], *vinyl) for vinyl in ((0,), (300,), (700, group("UNIQUE")), (None,), (None, group("UNIQUE")))],
                         [0, 1, 2, 255, 254])
        self.assertEqual(style.thresholds(b""), {})
        self.assertEqual(len(style.GROUPS), group("UNIQUE"))

    def test_a_table_that_the_guest_cannot_hold(self):
        style.check(demo.style())
        for i, change in ((style.SLIDE, dict(rate=math.nan)), (style.SLIDE, dict(rate=5e5)), (style.TIME, dict(rate=2000.)),
                          (style.LEAD, dict(top=0)), (style.LEAD, dict(rate=9e4, top=4, climb=3)), (style.PURGE, dict(pause=-1.)),
                          (style.PURGE, dict(most=-2))):
            table = demo.style()
            table["items"][i].update(change)
            with self.subTest(item=i, change=change), self.assertRaises(ValueError):
                style.check(table)
        for change in (dict(items=demo.style()["items"][1:]), dict(worth=demo.style()["worth"][1:]), dict(worth=[[0]*4]*len(style.LOOKS)),
                       dict(worth=[[1, 2, 9000, 9000]]*len(style.LOOKS)), dict(worth=[[9, 5, 1, 1]]*len(style.LOOKS)),
                       dict(worth=[[1, 2, 3]]*len(style.LOOKS))):
            with self.subTest(change=list(change)), self.assertRaises(ValueError):
                style.check(dict(demo.style(), **change))

    def test_the_disc_keeps_the_table(self):
        table, prizes = demo.style(), [(900, "TEAR 1"), (2500, "MOON")]
        raw = style.pack(table, prizes, {7: 1, 9: 3, 12: 0})
        self.assertEqual(len(raw), style.BYTES)
        self.assertEqual(style.unpack(raw), dict(prizes=prizes, stars=style.stars(table["worth"]), worth=table["worth"], asked={7: 1, 9: 3}))
        with self.assertRaises(ValueError):
            style.unpack(bytes(len(raw)))


class Stars(unittest.TestCase):
    def test_nobody_waits_for_looks_out_of_reach(self):
        """An event asks for no more stars than the looks bring that all earlier events have unlocked."""
        def event(number, needs, *rewards, stars=0, any=False):
            return dict(id=number, needs=needs, rewards=rewards, stars=stars, any=any, kind=0)

        kinds, table = len(style.LOOKS), demo.style()
        looks = [("coat" if i < len(career.COATS) else "look", i % len(career.COATS), level) for i in range(kinds) for level in (1, 2, 3)]
        low, high = ([row for row in looks if row[2] == level] for level in (1, 3))
        events = [event(1, []), event(2, [1], *low), event(3, [1], *(row for row in looks if row[2] == 2)), event(4, [2], *high),
                  event(5, [1], stars=5), event(6, [2], stars=5), event(7, [4], stars=5), event(8, [4], stars=1), event(9, [2, 3], stars=5),
                  event(10, [2, 3], stars=5, any=True), event(11, [12], stars=5), event(12, [11])]
        found = style.asked(dict(events=events, cars={}), table, [{0, 1, 2, 3}]*kinds)
        # The second one opens the first level of all looks, the third one the second level, and the fourth one the third.
        self.assertEqual(found, {5: 0, 6: 2, 7: 5, 8: 1, 9: 4, 10: 0, 11: 0})
        self.assertEqual(style.asked(dict(events=events, cars={}), table, [{0, 1}]*kinds)[7], 2)
        self.assertEqual(style.asked(dict(events=events, cars={}), table, [set()]*kinds)[8], 0)

    def test_what_each_star_takes(self):
        """The first two count the kinds with a first level, the next two those with a second one, and the last one all third levels."""
        worth = [[1, 10, 100, 1000] for _ in style.LOOKS]
        first, second = (sum(bits >> i & 1 for _, bits in style.LOOKS) for i in (0, 1))
        self.assertEqual(style.stars(worth), [(first+1)//2, first, first+(10*second-first+1)//2, 10*second, 100*len(style.LOOKS)])


if __name__ == "__main__":
    unittest.main()
