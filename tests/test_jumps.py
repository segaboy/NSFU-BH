# SPDX-License-Identifier: Apache-2.0
"""Hills and jumps on made-up roads: how cars fly over them on the guest, and what its camera sees."""
import cmath
from itertools import groupby
import json
import math
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/folder) for folder in ("scripts", "tests")]
import check_hub
import convert
import line as driver

CLEAR, AIR, LANDED, LOST = range(4)  # What fly_step() says.
JUMP = 4  # The view of the camera at the roadside.


def harness(case, name):
    """Compile a program that runs code of the guest on this PC."""
    compiler = shutil.which("clang", path=os.environ.get("BOOTHUSH_ARM_LLVM_BIN")) or shutil.which("cc")
    if not compiler:
        raise unittest.SkipTest("needs a C compiler for this PC")
    folder = tempfile.TemporaryDirectory()
    case.addClassCleanup(folder.cleanup)
    exe = Path(folder.name)/f"{name}.exe"
    subprocess.run([compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-ftrapv", "-I", ROOT/"src", ROOT/f"tests/{name}.c",
                    "-o", exe], check=True, timeout=60)
    return exe


def run(exe, *rows):
    """Give it lines of numbers. What it prints for each step ends with a semicolon."""
    text = "\n".join(" ".join(map(str, row)) for row in rows)
    out = subprocess.run([exe], input=text, capture_output=True, text=True, check=True, timeout=30).stdout
    return [[tuple(map(int, part.split())) for part in row.split(";") if part] for row in out.splitlines()]


class Converter(unittest.TestCase):
    """What it says about gaps. tests/test_hills.py has how it finds them."""
    def test_hills_are_steep_on_the_board(self):
        road = [(0, slope, 500, 0) for slope in (10, 90, -90, 160, 160, -100, -100, 0, 700, -90)]
        gap = dict(jumps=[[3, 5, 7]])
        self.assertEqual([row[1] for row in convert.paved(road, gap)], [10, 90, -90, 160, 160, -100, -100, 0, 400, -90])
        self.assertEqual(convert.extras(gap, road), ["#define COURSE_HILLS 1", "#define COURSE_JUMPS 1",
                                                     "static const short course_jumps[][3]={{3,5,7},};"])
        # Without any the race program stays the same. So it does on a drag strip, whose road is less steep then.
        flat = [(0, slope, 500, 0) for slope in (10, 55, -55)]
        self.assertEqual((convert.extras({}, flat), convert.paved(flat, {})), ([], flat))
        strip = dict(lanes=[[0]*4]*10, closures=[], walls=[])
        self.assertFalse(any("HILLS" in line for line in convert.extras(strip, road)))
        self.assertEqual([row[1] for row in convert.paved(road, strip)], [10, 55, -55, 55, 55, -55, -55, 0, 55, -55])

    def test_a_build_writes_them_down(self):
        """The checks look there for a race with a jump."""
        with tempfile.TemporaryDirectory() as folder:
            told = driver.tell(folder, {1102: dict(jumps=[[5, 10, 13], [30, 35, 38]], no_jumps=[dict(reason="at the line", sector=3)]), 1001: {}})
            self.assertEqual(told, dict(jumps=2, left={"at the line": 1}))
            driver.tell(folder, {2102: dict(jumps=[[7, 9, 12]], hill=[24, 31])})
            rows = json.loads((Path(folder)/driver.JUMPS).read_bytes())
            self.assertEqual((sorted(rows), rows["1102"]["left"]), (["1001", "1102", "2102"], [dict(reason="at the line", sector=3)]))
            game = SimpleNamespace(original=Path(folder), courses=[dict(name=name, event=5) for name in ("1001", "1102", "1103", "2102")])
            self.assertEqual((check_hub.leaps(game), check_hub.climbs(game)), ([(72, 2102), (80, 1102)], [(24, 248, 2102)]))
            game.original = Path(folder)/"older"
            self.assertEqual((check_hub.leaps(game), check_hub.climbs(game)), ([], []))

    def test_the_steepest_hill(self):
        """What lies behind the finish line and the way across a gap do not count."""
        heights = [0, 0, 1, 2.3, 3.9, 3.9, 9, 9, 6, 6]
        self.assertEqual(convert.hill(heights, {}), [64, 5])
        self.assertEqual(convert.hill(heights, dict(jumps=[[3, 5, 7]])), [38, 7])
        self.assertEqual(convert.hill(heights, dict(jumps=[[3, 5, 7]], finish=7)), [20, 2])


class Guest(unittest.TestCase):
    """A ramp of 8 m with a gap behind it, the same ramp with road behind it, and a round hill."""
    JUMPS = [5, 10, 13],
    SLOPES = [0]*5+[160]*5+[-100]*3+[0]*27+[160]*5+[-160]*5+[0]*30+[40, 80, 40, 0, -40, -80, -40]+[0]*40
    HILL = 80

    @classmethod
    def setUpClass(cls):
        cls.exe = harness(cls, "flight")

    def drive(self, *cars):
        """Each car has its speed in m/s, the metre where it starts, and its steps."""
        head = [len(self.SLOPES), len(self.JUMPS), *self.SLOPES, *(n for row in self.JUMPS for n in row)]
        cars = [(round(256*speed), round(256*metre), steps) for speed, metre, steps in cars]
        return [(first, steps) for first, *steps in run(self.exe, head, *cars)]

    def slope(self, metre):
        """From the middle of a sector to that of the next one the road bends evenly. Where it falls away by more than 20 percent at
        once, it has an edge."""
        sector, rest = divmod((metre+4)/8, 1)
        a, b = self.SLOPES[int(sector)-1]/800, self.SLOPES[int(sector)]/800
        return (a if rest < .5 else b) if a-b > .2 else a+(b-a)*rest

    def fly(self, edge, speed):
        """Where a car comes down that leaves the road there, how high it is above the road at most, and how fast the road stops it."""
        x, over, v, high, step = 8.*edge, 0., speed*self.slope(8*edge-.01), 0, 1/6000
        while True:
            x, v = x+speed*step, v-9.81*step
            over += (v-speed*self.slope(x))*step
            high = max(high, over)
            if over <= 0 and x > 8*edge+.5:
                return x, high, speed*self.slope(x)-v

    def test_cars_fly_as_they_would(self):
        speeds = 25, 33, 45, 60
        for edge in 10, 45:
            # Some of these are right on the edge after one of their steps.
            for speed, (_, steps) in zip(speeds, self.drive(*((speed, 8*edge-30, 240) for speed in speeds)), strict=True):
                with self.subTest(edge=edge, speed=speed):
                    states = [state for _, state, _, _ in steps]
                    off, down = states.index(AIR), states.index(LANDED)
                    # The wheels hang down by 10 cm, so they touch the road a little before it carries the car.
                    touch = next(i for i in range(off, down+1) if steps[i][2] <= 10*4096)
                    self.assertLess(down-touch, 3)
                    self.assertEqual(states, [CLEAR]*off+[AIR]*(touch-off)+[CLEAR]*(down-touch)+[LANDED]+[CLEAR]*(len(states)-down-1))
                    self.assertAlmostEqual(steps[off][0]/2048, edge, delta=.6)
                    place, high, hard = self.fly(edge, speed)
                    self.assertAlmostEqual(steps[down][0]/256, place, delta=1.5*speed/60)
                    self.assertAlmostEqual(max(air for _, _, air, _ in steps)/409600, high, delta=.2)
                    self.assertAlmostEqual(steps[down][3]/256, hard, delta=.4)
                    self.assertEqual(steps[down][2], 0)

    def test_only_the_fast_ones_fly_over_a_round_hill(self):
        """It bends by 5 percent in 8 m. At 9.81 m/s2 a car follows that up to 39.6 m/s."""
        for speed, (_, steps) in zip((20, 30, 38, 46, 60), self.drive(*((speed, 8*self.HILL-20, 200) for speed in (20, 30, 38, 46, 60)))):
            flown = [at/2048 for at, state, _, _ in steps if state == AIR]
            self.assertEqual(bool(flown), speed > 40, speed)
            if flown:
                self.assertTrue(self.HILL+2 < flown[0] < self.HILL+6, flown[0])

    def test_who_is_too_slow_is_lost(self):
        (_, far), (_, slow), (_, crest) = self.drive((16, 50, 300), (6, 60, 500), (6, 340, 500))
        for steps in (far, slow):
            lost = [at//2048 for at, state, _, _ in steps if state == LOST]
            self.assertTrue(lost and 10 <= lost[0] <= 13, lost)
        self.assertTrue(all(state != LOST for _, state, _, _ in crest))  # There is road behind a crest.

    def test_on_a_level_road_nobody_flies(self):
        (_, steps), = self.drive((60, 130, 170))  # From behind the gap to before the second ramp.
        self.assertLess(steps[-1][0], 40*2048)
        self.assertEqual({(state, air, hit) for _, state, air, hit in steps}, {(CLEAR, 0, 0)})

    def test_the_traffic_keeps_away(self):
        """It sees the next ramp with a gap, and it never comes back on the road near one. A crest is no reason."""
        gap = 5*8*256
        for metre, ahead, clear in ((0, gap, 0), (30, gap-30*256, 19*2048+30*256), (80, 1 << 17, 19*2048), (160, 1 << 17, None),
                                    (350, 1 << 17, None)):
            (first, _), = self.drive((20, metre, 0))
            self.assertEqual(first[0], ahead, metre)
            if clear is None:
                self.assertEqual(first[1], metre*256)
            else:
                self.assertGreaterEqual(first[1]//2048, 19)

    def test_where_the_road_goes_on(self):
        """Behind the gap, if there is one in the way. If not, where the sector begins."""
        for metre, beyond in ((20, 13), (84, 13), (103, 13), (104, 13), (110, 13), (330, 41)):
            (first, _), = self.drive((20, metre, 0))
            self.assertEqual(first[2], 2048*beyond, metre)


class Camera(unittest.TestCase):
    """A straight road with the long jump of the other cars twice, 240 m apart, and a low one behind them."""
    JUMPS = [5, 10, 13], [35, 40, 43]
    SLOPES = ([0]*5+[160]*5+[-266]*3+[0]*17)*2+[0]*15+[20, 40, 60]+[-120]+[0]*50
    WIDE = 800

    @classmethod
    def setUpClass(cls):
        cls.exe = harness(cls, "watch")

    def watch(self, *drives, slopes=SLOPES, jumps=JUMPS, bends=[0]*200):
        """Each has a speed in m/s, a place beside the middle of the road, the metre where it starts, a choice, its pictures, and a pedal
        if it does not keep its speed."""
        head = [len(slopes), len(jumps), *(n for row in zip(bends, slopes) for n in (*row, self.WIDE)), *(n for row in jumps for n in row)]
        names = "steps view back at air place left focal x y lift tilt climb speed sky towers roofs ground pitch lean further"
        return [[dict(zip(names.split(), row, strict=True)) for row in found] for found in run(self.exe, head, *(
            (round(256*speed), round(256*aside), round(256*metre), choice, pictures, *(pedal or (2,)))
            for speed, aside, metre, choice, pictures, *pedal in drives))]

    def level(self, place):
        """The height of the line of the road, in metres."""
        sector, rest = divmod(place/256, 8)
        return (sum(self.SLOPES[:int(sector)])+self.SLOPES[int(sector)]*rest/8)/100

    def test_which_jumps_it_shows(self):
        """Those that are faster, higher and longer than a limit. The PC game moves its limits with a slider of 256 steps."""
        drives = [(speed, 0, 8*edge-20, choice, 200) for speed in (18, 24, 30, 36, 42, 48, 56, 66) for edge in (10, 78) for choice in range(4)]
        taken = [0]*4
        for (speed, _, metre, choice, _), pictures in zip(drives, self.watch(*drives), strict=True):
            edge = round((metre+20)/8)
            slow, high, short = ((a+(b-a)*choice*64/255) for a, b in ((50, 5), (2.5, .5), (2.5, .5)))
            flight = next(i for i, p in enumerate(pictures) if p["air"] > 0)
            steps = [p for p in pictures[flight:] if p["air"] > 0 and p["at"] < 2048*(edge+28)]
            time = (steps[-1]["at"]-steps[0]["at"])/256/speed
            top = max(p["air"] for p in steps)/100
            if min(abs(speed-slow), 20*abs(top-high), 20*abs(time-short)) < 1:
                continue  # Too close to tell.
            shown = any(p["view"] == JUMP for p in steps)
            self.assertEqual(shown, choice > 0 and speed > slow and top > high and time > short, (speed, edge, choice, top, time))
            taken[choice] += shown
        self.assertTrue(taken[0] == 0 < taken[1] < taken[2] < taken[3], taken)

    def test_what_it_sees(self):
        drives = [(speed, aside, 60, 3, 190) for speed in (28, 34, 40, 46, 52, 60) for aside in (-5, -1, 0, 2, 5)]
        for (speed, aside, *_), pictures in zip(drives, self.watch(*drives), strict=True):
            with self.subTest(speed=speed, aside=aside):
                shots = [p for p in pictures if p["view"] == JUMP]
                self.assertGreater(len(shots), 20)
                # It begins and ends with the flight, and the time runs at half its speed meanwhile.
                first = pictures.index(shots[0])
                last = first+len(shots)
                self.assertEqual(shots, pictures[first:last])
                self.assertTrue(pictures[first-1]["air"] == 0 == pictures[last+1]["air"] and all(p["air"] > 0 for p in shots[1:-1]))
                self.assertEqual({p["steps"] for p in shots[1:]}, {1})
                self.assertEqual({p["steps"] for p in (*pictures[:first+1], *pictures[last+1:])}, {2})
                # Each camera has the car for a while. The first one stands behind the gap, and the last one sees it come down.
                places = [(place, len(list(rows))) for place, rows in groupby(p["place"] for p in shots)]
                self.assertEqual(places, sorted(set(places)))
                self.assertTrue(places[0][0] > 2048*13 and places[-1][0]-pictures[last+1]["at"] > 7*256 and min(n for _, n in places) >= 20, places)
                for p in shots:
                    self.assertTrue(p["back"] and 400 <= p["focal"] <= 800 and abs(p["left"])/256 < self.WIDE/100-1)
                    away = (p["place"]-p["at"])/256
                    self.assertGreaterEqual(away, 5-speed/60)
                    # Whoever looks back sees on the left what the driver has on the right.
                    x = p["x"]-p["focal"]*(round(256*aside)-p["left"])/256/away
                    y = p["y"]-p["focal"]*(self.level(p["at"])+p["air"]/100-self.level(p["place"])-1.1-p["lift"]/100)/away
                    # A car can be wider than that on the screen.
                    self.assertTrue(-45 <= x < 685 and -12 <= y < 480, (x, y, p))

    def test_no_wall_hides_the_car(self):
        """Where the road bends behind a ramp, a camera may have to stand on the other side, or there is none."""
        for bend in (-150, -40, 40, 150):
            bends, plan, turn = [0]*10+[bend]*20+[0]*170, [0j], 0
            for n in bends:
                plan.append(plan[-1]+cmath.rect(8, turn))
                turn += n/1024

            def spot(place, aside):
                sector, rest = divmod(place/2048, 1)
                ahead = plan[int(sector)+1]-plan[int(sector)]
                return plan[int(sector)]+ahead*rest+ahead*1j*aside/8/256

            drives = [(speed, aside, 60, 3, 190) for speed in (30, 42, 54) for aside in (-4, 4)]
            for (speed, aside, *_), pictures in zip(drives, self.watch(*drives, bends=bends), strict=True):
                shots = [p for p in pictures if p["view"] == JUMP]
                with self.subTest(bend=bend, speed=speed, aside=aside):
                    if abs(bend) < 100:
                        self.assertGreater(len(shots), 40)
                    for p in shots:
                        here, there = spot(p["place"], p["left"]), spot(p["at"], 256*aside)
                        for k in range(1, 20):
                            at = here+(there-here)*k/20
                            # The walls are 1.8 m behind the kerb. The picture shows bends a little wider than they are.
                            self.assertLess(min(abs(at-a-(b-a)*part/4) for a, b in zip(plan, plan[1:60]) for part in range(4)), self.WIDE/100+1.8+1)

    def test_not_for_every_jump(self):
        """Two of them one behind the other. The PC game waits for 5 seconds before it shows the next one."""
        for between, wanted in ((6, 1), (22, 2)):
            slopes = ([0]*5+[100]*3+[-100]*3+[0]*between)*2+[0]*60
            edges = [8, 8+11+between]
            pictures, = self.watch((45, 0, 40, 3, 400), slopes=slopes, jumps=[[edge-3, edge, edge+3] for edge in edges])
            flights = [p["air"] > 0 for p in pictures]
            views = [p["view"] == JUMP for p in pictures]
            for seen, count in ((flights, 2), (views, wanted)):
                self.assertEqual(sum(after and not before for before, after in zip(seen, seen[1:])), count)

    def test_hills_pull(self):
        """A car on a hill gets that part of its weight that points down the road, and nothing in the air."""
        def gains(speed, slope, pedal):
            steps, = self.watch((speed, 0, 40, 0, 31, pedal), slopes=[slope]*200, jumps=[])
            return (steps[-1]["speed"]-steps[0]["speed"])/256

        for speed in 8, 30:
            for pedal in 0, 1:
                level = gains(speed, 0, pedal)
                for slope in -240, -80, 80, 240:
                    # The engine pulls a little less when the car is faster.
                    self.assertAlmostEqual(gains(speed, slope, pedal)-level, -9.81*slope/800, delta=.3 if pedal else .15, msg=(speed, slope, pedal))
        # Without a pedal it stays where it has come to a stop, also with the brake. With the throttle it gets up any hill of the game.
        for slope in -240, 240:
            self.assertEqual((gains(0, slope, 0), gains(0, abs(slope), 1) > 1), (0, True))
            steps, = self.watch((3, 0, 40, 0, 240, 0), slopes=[240]*200, jumps=[])
            self.assertEqual((steps[-1]["speed"], steps[-1]["at"]), (0, steps[-60]["at"]))
        flown, = self.watch((40, 0, 60, 0, 60, 0), slopes=[0]*5+[160]*5+[-400]*60+[0]*60, jumps=[])
        self.assertEqual(len({p["speed"] for p in flown if p["air"] > 0}), 1)

    def test_it_tips_with_the_road(self):
        """Down a hill the camera goes along with the road, so that one sees where that leads. Up it does so only a little. It never
        stays so far behind that the eye would come below the road behind the car."""
        slopes = [0]*12+[-60, -120, -180]+[-240]*16+[-180, -120, -60]+[0]*12+[60, 120, 180]+[240]*12+[180, 120, 60]+[0]*60
        pictures, = self.watch((20, 0, 40, 0, 1000), slopes=slopes, jumps=[])
        before = None
        for p in pictures:
            sector, rest = divmod(p["at"]/2048+.5, 1)
            slope = slopes[int(sector)-1]+(slopes[int(sector)]-slopes[int(sector)-1])*rest
            self.assertAlmostEqual(p["climb"], slope, delta=16)
            self.assertTrue(-240 <= p["tilt"] <= min(64, slope+120) and p["lift"] == 0, p)
            self.assertLess(abs(p["tilt"]-(p["tilt"] if before is None else before)), 20)
            before = p["tilt"]
        for sector, tilt in ((5, 0), (26, -240), (45, 0), (58, 64), (80, 0)):
            self.assertAlmostEqual(next(p["tilt"] for p in pictures if p["at"] >= 2048*sector), tilt, delta=6)

    def test_the_sky_and_the_cars_go_with_it(self):
        """A level road far away ends where the ground meets the towers, however much the camera tips. And the cars lie on the road: 10 m
        of one that drives in front rise as much as the road below it, seen from there."""
        slopes = [0]*12+[-120]+[-240]*14+[-120]+[0]*12+[120]+[240]*12+[120]+[0]*60
        pictures, = self.watch((20, 0, 40, 0, 900), slopes=slopes, jumps=[])
        for p in pictures:
            self.assertAlmostEqual(p["ground"]-9, p["y"]+400*p["tilt"]/800, delta=3)
            self.assertEqual(p["roofs"], 216-p["ground"] & 255)
            self.assertEqual(p["pitch"], 18*(p["climb"]-p["tilt"]))
            for name, before in ("lean", 5000), ("further", 10000):
                sector, rest = divmod((p["at"]+before)/2048-.5, 1)
                slope = slopes[int(sector)]+(slopes[int(sector)+1]-slopes[int(sector)])*rest
                self.assertAlmostEqual(p[name], 1.28*(slope-p["tilt"]), delta=2)
        self.assertLess(min(p["ground"] for p in pictures), 100)
        self.assertGreater(max(p["lean"] for p in pictures), 250)


class Crests(unittest.TestCase):
    """Other cars lie on a layer above the street. Black sheets leave out of them what is behind a crest."""
    EYES = {0: (260, 670), 1: (210, 540), 2: (370, 950), 3: (100, -60)}  # Over the road, and how far in front of the camera the car is.

    def test_black_sheets_hide_what_the_road_hides(self):
        exe, draw = harness(self, "ridge"), random.Random(8)
        hills = [0]*8
        while len(hills) < 400:
            hills += [draw.randrange(-300, 301)]*draw.randrange(1, 9)+[0]*draw.choice((0, 0, 0, 3, 9))
        hills += [0]*30
        drives = [(view, view == 2, 2048*sector+draw.randrange(2048), draw.randrange(-900, 900), draw.randrange(-240, 60), draw.choice((0, 0, 0, 80)))
                  for sector in range(20, 400) for view in self.EYES]
        found = run(exe, [len(hills), *(n for slope in hills for n in (0, slope, 800))], *(map(int, drive) for drive in drives))
        hidden = 0
        for (view, *_), numbers in zip(drives, found, strict=True):
            sheets, rows = numbers[:numbers.index((-1,))], [row for row in numbers[numbers.index((-1,))+1:] if row[0] >= 150]
            eye, car = self.EYES[view]
            self.assertLess(len(sheets), 6)
            top, points = 999, []
            for (z, high, _), (_, other, _) in zip(rows, rows[1:]):
                for part in range(8):
                    at, road = z+100*part, high+(other-high)*part/8
                    points.append((at, road, top))
                    top = min(top, 207+400*(eye-road)/at)
            for at, road, top in points:
                if at < max(car+400, 300):
                    continue  # So close to the player's car there is nobody.
                for over in 0, 60, 130:  # The wheels, the lamps and the roof of a car.
                    row = 207+400*(eye-road-over)/at
                    if 3 < row < 470 and abs(row-top) > 3:
                        gone = any(row > edge and at > far for edge, far in sheets)
                        self.assertEqual(gone, row > top, (view, at, road, over, row, top, sheets))
                        hidden += gone
        self.assertGreater(hidden, 20000)


if __name__ == "__main__":
    unittest.main()
