# SPDX-License-Identifier: Apache-2.0
"""Jumps on made-up streets: where the converter finds them, and how cars fly over them on the guest and what its camera sees."""
import cmath
from itertools import groupby
import json
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/folder) for folder in ("scripts", "tests")]
import check_hub
import convert
import jumps
import line as driver
from test_convert import street as street_file

CLEAR, AIR, LANDED, LOST = range(4)  # What fly_step() says.
JUMP = 4  # The view of the camera at the roadside.


def street(*pieces):
    """Each piece goes from one metre to another and from one height to another. Returns what find() asks for the ground with."""
    def ground(metre, aside):
        return [a+(b-a)*(metre-start)/(end-start) for start, end, a, b in pieces if start <= metre <= end and abs(aside) <= 6]
    return ground


def line(ground, count):
    """The height of the road every 8 m. Like in convert.py, it goes on in a gap as before."""
    found = []
    for sector in range(count):
        heights = ground(8*sector, 0)
        found.append(max(heights) if heights else found[-1])
    return found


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


def find(*pieces, count=120, race=(4, 110)):
    ground = street(*pieces)
    return jumps.find(ground, line(ground, count), race)


class Converter(unittest.TestCase):
    def test_a_ramp_with_a_gap(self):
        found, heights, left = find((0, 400, 0, 0), (400, 440, 0, 8), (460, 960, 5, 5))
        self.assertEqual((found, left), ([[50, 55, 58, 160]], []))
        # The line of the road goes straight across the gap. Its table has the ends of both sides.
        self.assertEqual([round(h, 2) for h in heights[49:60]], [0, 0, 1.6, 3.2, 4.8, 6.4, 8, 7, 6, 5, 5])

    def test_a_crest(self):
        """Behind it the road falls away, but it is there."""
        found, heights, left = find((0, 400, 0, 0), (400, 440, 0, 8), (440, 480, 8, 0), (480, 960, 0, 0))
        (ramp, edge, land, rise), = found
        self.assertEqual((ramp, edge, land, rise, left), (50, 55, 55, 160, []))
        self.assertEqual(heights[edge], 8)
        # An edge like that of a loading dock has no ramp.
        (ramp, edge, land, rise), = find((0, 400, 4, 4), (401, 960, 0, 0))[0]
        self.assertEqual((edge, land, abs(rise)), (50, 50, 0))

    def test_hills_stay_what_they_are(self):
        round_hill = [1.5-1.5*math.cos(math.pi*i/15) for i in range(31)]
        for name, pieces in dict(hill=((0, 400, 0, 0), *((400+8*i, 408+8*i, a, b) for i, (a, b) in enumerate(zip(round_hill, round_hill[1:]))),
                                       (640, 960, 0, 0)),
                                 bump=((0, 400, 0, 0), (400, 404, 0, .2), (404, 408, .2, 0), (408, 960, 0, 0)),
                                 kerb=((0, 400, 0, 0), (401, 960, -.2, -.2)),
                                 slit=((0, 440, 0, 0), (442, 960, 0, 0)),
                                 ditch=((0, 440, 0, 0), (460, 960, 0, 0)),
                                 ramp_up=((0, 400, 0, 0), (400, 440, 0, 8), (440, 960, 8, 8))).items():
            with self.subTest(name):
                ground = street(*pieces)
                before = line(ground, 120)  # A gap that a car rolls over without a ramp stays closed.
                found, heights, left = jumps.find(ground, before, (4, 110))
                if name == "ramp_up":  # A ramp onto a plateau throws a fast car up as well.
                    self.assertEqual([row[1:3] for row in found], [[55, 55]])
                else:
                    self.assertEqual((found, left, heights), ([], [], before))

    def test_a_street_below_the_gap_is_not_the_other_side(self):
        pieces = (0, 400, 0, 0), (400, 440, 0, 8), (460, 960, 5, 5)
        self.assertEqual(find(*pieces, (430, 480, -4, -4))[0], find(*pieces)[0])

    def test_no_jump_without_a_reason(self):
        ramp = (0, 400, 0, 0), (400, 440, 0, 8)
        for reason, pieces, more in (
                ("nobody gets across", (*ramp, (500, 960, 5, 5)), {}),
                ("nobody gets across", ((0, 440, 0, 0), (472, 960, 1, 1)), {}),
                ("at the line", (*ramp, (460, 960, 5, 5)), dict(race=(52, 110))),
                ("at the line", (*ramp, (460, 960, 5, 5)), dict(race=(4, 57))),
                ("too close to another one", (*ramp, (460, 500, 5, 5), (500, 552, 5, 12.8), (568, 960, 11, 11)), {})):
            found, _, left = find(*pieces, **more)
            self.assertEqual([row["reason"] for row in left], [reason], pieces)
            self.assertEqual(len(found), int(reason.startswith("too close")))

    def test_ground_of_polygons(self):
        """The same from the polygons of a file. The street is open, so the table begins behind its seam."""
        pieces = (-160, 400, 10, 10), (400, 440, 10, 18), (460, 1200, 15, 15)
        planes = b""
        for start, end, a, b in pieces:
            for west in range(start, end, 40):
                east = min(west+40, end)
                low, high = (a+(b-a)*(x-start)/(end-start) for x in (west, east))
                planes += struct.pack("<3xBh2x12h", 16, int(low), 8*west, 8*east, 8*east, 8*west, -64, -64, 64, 64,
                                      *(round(256*(h-int(low))) for h in (low, high, high, low)))
        raw = struct.pack("<II", 0x34132, len(planes))+planes
        count, meta = 160, dict(finish=120, seam=140)
        points = [complex(8*(i if i < 140 else i-160), 0) for i in range(count)]
        heights = line(lambda metre, aside: [h for start, end, a, b in pieces for h in [a+(b-a)*(metre-start)/(end-start)]
                                             if start <= metre <= end], 140)+[10]*20
        found = convert.flights(raw, points, heights, meta)
        self.assertEqual((meta["jumps"], meta["no_jumps"]), ([[50, 55, 58, 160]], []))
        self.assertEqual([round(h, 1) for h in found[54:60]], [16.4, 18, 17, 16, 15, 15])
        self.assertEqual((found[:50], found[140:]), ([10]*50, [10]*20))

    def test_only_ramps_are_steep_on_the_board(self):
        road = [(0, slope, 500, 0) for slope in (10, 90, -90, 160, 160, -100, -100, 0, *[-90]*12)]
        flat = [row[1] for row in convert.paved(road, {})]
        self.assertEqual(flat, [10, 55, -55, 55, 55, -55, -55, 0, *[-55]*12])
        self.assertEqual([row[1] for row in convert.paved(road, dict(jumps=[[3, 5, 7, 160]]))],
                         [10, 55, -55, 160, 160, -100, -100, 0, *[-90]*7, *[-55]*5])
        text = "\n".join(convert.extras(dict(jumps=[[3, 5, 7, 160]])))
        self.assertIn("COURSE_JUMPS 1", text)
        self.assertIn("{3,5,7,160}", text.replace(" ", ""))
        self.assertNotIn("JUMPS", "\n".join(convert.extras({})))

    def test_what_the_program_prints(self):
        """A ramp of 40 m with a gap of 20 m in the middle of a street, and another one that only its left side has."""
        marks = ((b"ForwardStartLine", 104), (b"ForwardFinishLine", 904), (b"BackwardStartLine", 880), (b"BackwardFinishLine", 160))
        middle = (-100, 400, 0, 0), (400, 440, 0, 8), (460, 1200, 5, 5)
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder)/"Tracks").mkdir()
            (Path(folder)/"Tracks/TRACKB1102.lzc").write_bytes(street_file(*marks, ground=middle))
            there, back = (jumps.facts(folder, number) for number in (1102, 2102))
        jump, = there["jumps"]
        self.assertEqual({key: jump[key] for key in ("percent", "gap", "lower")}, dict(percent=20, gap=19, lower=3))
        self.assertAlmostEqual(jump["at"], 440-104, delta=1)
        self.assertEqual((there["course"], there["metres"], there["left"], there["beside"], there["steep_sectors"]), (1102, 800, [], {}, 0))
        self.assertEqual(back["jumps"], [])

    def test_a_build_writes_them_down(self):
        """The checks look there for a race with a jump."""
        with tempfile.TemporaryDirectory() as folder:
            told = driver.tell(folder, {1102: dict(jumps=[[5, 10, 13, 160], [30, 35, 35, 60]], no_jumps=[dict(reason="at the line", sector=3)]),
                                        1001: {}})
            self.assertEqual(told, dict(jumps=2, left={"at the line": 1}))
            driver.tell(folder, {2102: dict(jumps=[[7, 9, 9, 60]])})
            rows = json.loads((Path(folder)/driver.JUMPS).read_bytes())
            self.assertEqual((sorted(rows), rows["1102"]["left"]), (["1001", "1102", "2102"], [dict(reason="at the line", sector=3)]))
            game = SimpleNamespace(original=Path(folder), courses=[dict(name=name) for name in ("1001", "1102", "1103", "2102")])
            self.assertEqual(check_hub.leaps(game), [(72, 2102), (80, 1102)])
            game.original = Path(folder)/"older"
            self.assertEqual(check_hub.leaps(game), [])


class Guest(unittest.TestCase):
    """A ramp with a gap, and a crest. The road rises 8 m on five sectors, falls 3 m across the gap, and later 8 m again."""
    JUMPS = [5, 10, 13, 160], [39, 45, 45, 160]
    SLOPES = [0]*5+[160]*5+[-100]*3+[0]*26+[0]+[160]*5+[-160]*5+[0]*50

    @classmethod
    def setUpClass(cls):
        cls.exe = harness(cls, "flight")

    def drive(self, *cars):
        """Each car has its speed in m/s, the metre where it starts, and its steps."""
        head = [len(self.SLOPES), len(self.JUMPS), *self.SLOPES, *(n for row in self.JUMPS for n in row)]
        cars = [(round(256*speed), round(256*metre), steps) for speed, metre, steps in cars]
        return [(first, steps) for first, *steps in run(self.exe, head, *cars)]

    def level(self, metre):
        """The height of the line of the road, in metres."""
        sector, rest = divmod(metre, 8)
        return (sum(self.SLOPES[:int(sector)])+self.SLOPES[int(sector)]*rest/8)/100

    def fly(self, edge, rise, speed):
        """Where a car comes down, how high it is above the road at most, and how fast the road stops it."""
        x, z, v, high, step = 8.*edge, self.level(8*edge), speed*rise/800, 0, 1/6000
        while True:
            x, z, v = x+speed*step, z+v*step, v-9.81*step
            over = z-self.level(x)
            high = max(high, over)
            if over <= 0 and x > 8*edge+.1:
                return x, high, speed*self.SLOPES[int(x//8)]/800-v

    def test_cars_fly_as_they_would(self):
        speeds = 25, 33, 45, 60
        for edge, rise in ((10, 160), (45, 160)):
            # Some of these are right on the edge after one of their steps.
            for speed, (_, steps) in zip(speeds, self.drive(*((speed, 8*edge-30, 210) for speed in speeds)), strict=True):
                with self.subTest(edge=edge, speed=speed):
                    states = [state for _, state, _, _ in steps]
                    off, down = states.index(AIR), states.index(LANDED)
                    self.assertEqual(states, [CLEAR]*off+[AIR]*(down-off)+[LANDED]+[CLEAR]*(len(states)-down-1))
                    self.assertEqual(steps[off-1][0]//2048, edge-1)
                    place, high, hard = self.fly(edge, rise, speed)
                    self.assertAlmostEqual(steps[down][0]/256, place, delta=1.5*speed/60)
                    self.assertAlmostEqual(max(air for _, _, air, _ in steps)/100, high, delta=.15)
                    self.assertAlmostEqual(steps[down][3]/256, hard, delta=.3)
                    self.assertEqual(steps[down][2], 0)

    def test_who_is_too_slow_is_lost(self):
        (_, far), (_, slow), (_, crest) = self.drive((16, 50, 300), (6, 60, 500), (6, 340, 500))
        for steps in (far, slow):
            lost = [at//2048 for at, state, _, _ in steps if state == LOST]
            self.assertTrue(lost and 10 <= lost[0] <= 13, lost)
        self.assertTrue(all(state != LOST for _, state, _, _ in crest))  # There is road behind a crest.

    def test_backwards_and_elsewhere_nobody_flies(self):
        (_, steps), = self.drive((40, 130, 300))  # From behind the gap to before the crest.
        self.assertTrue(all(state == CLEAR for at, state, _, _ in steps if at < 45*2048))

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


class Camera(unittest.TestCase):
    """A straight road with the long jump of the other cars twice, 240 m apart, and a low one behind them."""
    JUMPS = [5, 10, 13, 160], [35, 40, 43, 160], [75, 78, 78, 60]
    SLOPES = ([0]*5+[160]*5+[-266]*3+[0]*17)*2+[0]*15+[20, 40, 60]+[-120]+[0]*50
    WIDE = 800

    @classmethod
    def setUpClass(cls):
        cls.exe = harness(cls, "watch")

    def watch(self, *drives, slopes=SLOPES, jumps=JUMPS, bends=[0]*200):
        """Each has a speed in m/s, a place beside the middle of the road, the metre where it starts, a choice, and its pictures."""
        head = [len(slopes), len(jumps), *(n for row in zip(bends, slopes) for n in (*row, self.WIDE)), *(n for row in jumps for n in row)]
        names = "steps view back at air place left focal x y lift"
        return [[dict(zip(names.split(), row, strict=True)) for row in found] for found in run(self.exe, head, *(
            (round(256*speed), round(256*aside), round(256*metre), choice, pictures) for speed, aside, metre, choice, pictures in drives))]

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
            pictures, = self.watch((45, 0, 40, 3, 400), slopes=slopes, jumps=[[edge-3, edge, edge+3, 100] for edge in edges])
            flights = [p["air"] > 0 for p in pictures]
            views = [p["view"] == JUMP for p in pictures]
            for seen, count in ((flights, 2), (views, wanted)):
                self.assertEqual(sum(after and not before for before, after in zip(seen, seen[1:])), count)


if __name__ == "__main__":
    unittest.main()
