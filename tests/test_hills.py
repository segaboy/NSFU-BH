# SPDX-License-Identifier: Apache-2.0
"""The height of made-up roads, and their gaps, as the converter finds them in the ground below."""
import math
from pathlib import Path
import random
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/folder) for folder in ("scripts", "tests")]
import convert
import hills
from test_convert import street as street_file

RAMP = (0, 400, 0, 0), (400, 440, 0, 8)
BEHIND = 460, 960, 5, 5
MARKS = ((b"ForwardStartLine", 104), (b"ForwardFinishLine", 904), (b"BackwardStartLine", 880), (b"BackwardFinishLine", 160))


def street(*pieces):
    """Each piece goes from one metre to another and from one height to another. It has 6 m on both sides of the middle, or what its
    fifth and sixth number say. Returns what the finder asks for the ground with."""
    def ground(metre, aside):
        return [a+(b-a)*(metre-start)/(end-start) for start, end, a, b, *sides in pieces
                if start <= metre <= end and (sides or (-6, 6))[0] <= aside <= (sides or (-6, 6))[1]]
    return ground


def turned(pieces, metres=960):
    """The same street for those who come from the other end."""
    return [(metres-end, metres-start, b, a, *(-side for side in sides[::-1])) for start, end, a, b, *sides in pieces]


def survey(*pieces, count=120, race=(4, 110)):
    heights, gaps, more = hills.survey(street(*pieces), count, race)
    return [round(height, 1) for height in heights], gaps, [row["reason"] for row in more["left"]]


class Heights(unittest.TestCase):
    def test_a_road_stays_what_it_is(self):
        hill = [1.5-1.5*math.cos(math.pi*i/15) for i in range(31)]
        for name, pieces in dict(hill=((0, 400, 0, 0), *((400+8*i, 408+8*i, a, b) for i, (a, b) in enumerate(zip(hill, hill[1:]))), (640, 960, 0, 0)),
                                 steps=((0, 400, 0, 0), (400, 424, 0, 7), (424, 440, 7, 7), (440, 464, 7, 14), (464, 960, 14, 14)),
                                 crest=(*RAMP, (440, 480, 8, 0), (480, 960, 0, 0))).items():
            with self.subTest(name):
                ground = street(*pieces)
                heights, gaps, left = survey(*pieces)
                self.assertEqual((gaps, left), ([], []))
                for sector, height in enumerate(heights):  # The very edge of a crest is a little rounder.
                    self.assertAlmostEqual(height, max(ground(8*sector, 0)), delta=.45 if name == "crest" else .25)

    def test_small_faults_do_not_count(self):
        for name, piece in dict(bump=((400, 404, 0, .2), (404, 408, .2, 0), (408, 960, 0, 0)), kerb=((401, 960, -.2, -.2),), slit=((403, 960, 0, 0),),
                                stray=((400, 960, 0, 0), (440, 441, 9, 9), (448, 448.5, -3, -3))).items():
            with self.subTest(name):
                heights, gaps, left = survey((0, 400, 0, 0), *piece)
                self.assertLess(max(map(abs, heights)), .25)
                self.assertEqual((gaps, left), ([], []))

    def test_it_keeps_its_level(self):
        """Neither a bridge above nor a street below leads away from the road, not even where that has a hole."""
        level = [0]*120
        self.assertEqual(survey((0, 960, 0, 0), (300, 500, 6, 6)), (level, [], []))
        self.assertEqual(survey((0, 960, 0, 0), (0, 700, -6, -6)), (level, [], []))
        self.assertEqual(survey((0, 400, 0, 0), (464, 960, 0, 0), (200, 760, -6, -6)), (level, [], ["no ramp"]))
        # Beside the hole the road goes on.
        self.assertEqual(survey((0, 400, 0, 0), (464, 960, 0, 0), (380, 480, 0, 0, 8, 12)), (level, [], []))
        # In the middle there is a strip of grass far below. Cars drive beside it.
        self.assertEqual(survey((0, 400, 0, 0), (400, 600, 0, 0, 3, 9), (400, 600, -5, -5, -2, 2), (600, 960, 0, 0)), (level, [], []))

    def test_cars_stand_on_the_upper_one(self):
        """A ramp that stands on a street leads up, and behind its edge the way goes down again. The other way one drives below it."""
        floor = (0, 960, 0, 0)
        heights, gaps, left = survey(floor, (400, 424, 0, 6))
        self.assertEqual((heights[50:58], gaps, left), ([0, 2, 4, 5.7, 3.6, 1.2, 0, 0], [], ["other ground there"]))
        heights, gaps, left = survey(floor, (400, 424, 6, 0))
        self.assertLess(max(heights), 1)
        self.assertEqual((gaps, left), ([], []))

    def test_a_lane_beside_a_hole(self):
        """The road has a hole, and where that begins a lane leads down beside it. Nobody goes down there to come up again behind it."""
        for end, depth in (400+120, -10), (490, -11), (480, -14):
            pieces = (0, 400, 0, 0), (480, 960, 0, 0), (400, end, 0, depth, 2, 8)
            for way in pieces, turned(pieces):
                heights, gaps, left = survey(*way)
                self.assertLess(max(map(abs, heights)), .3)
                self.assertEqual((gaps, left), ([], ["too long"]))

    def test_nobody_takes_a_dip(self):
        """The road goes on further to one side behind a hole, and on the other side a lane leads down and up again."""
        for step in (0, .5, 1, 1.5, 3.5):
            pieces = ((0, 400, 0, 0), (418, 470, 0, 0, -9, -3.5), (455, 960, 0, 0), (395, 425, 0, -3.5, 2, 8), (425, 450, -3.5, -step, 2, 8))
            for way in pieces, turned(pieces):
                self.assertLess(max(map(abs, survey(*way)[0])), .2, step)
        # Another one comes to lie under the middle, where the level road is 12 m further to the left, and nearer later on.
        for last in (-.8, -.3, 0):
            pieces = ((0, 400, 0, 0, -14, 9), (403, 421, 0, 0, -16, -11), (421, 433, 0, 0, -16, -7), (433, 451, 0, 0, -16, -4), (451, 960, 0, 0, -14, 9),
                      (404, 408, -.6, -1.6, 2, 7), (408, 412, -1.6, -2.7, 1, 6), (412, 416, -2.7, -3.3, 0, 5), (416, 445, -3.3, -3.3, -1, 4),
                      (445, 457, -3.3, last, 1, 5))
            for way in pieces, turned(pieces):
                self.assertLess(max(map(abs, survey(*way)[0])), .2, last)

    def test_a_fork(self):
        """The road goes on at one side of a hole. At the other side a lane begins as high as that, and the road comes down to it later."""
        pieces = ((0, 400, 0, 0), (400, 460, .1, .1, -14, -7), (456, 464, 0, 0, -14, 3), (464, 494, 0, -2, -14, 3), (494, 960, -2, -2),
                  (400, 416, 0, -2, 5, 14), (416, 496, -2, -2, 5, 14))
        for way in pieces, turned(pieces):
            heights = survey(*way)[0]
            self.assertLess(max(map(abs, (heights if way is pieces else [0, *heights[::-1]])[49:58])), .2)

    def test_it_hops_to_no_other_road(self):
        """The road goes on at one side, a little higher all the way. A slope in the middle comes up to it again, and is close below it soon."""
        for deep in (1, 1.5, 2):
            pieces = (0, 420, 0, 0, -9, 9), (420, 440, 0, .4, 7, 14), (421, 440, -deep, .4, -9, 5), (440, 960, .4, .4, -9, 14)
            for way in pieces, turned(pieces):
                road = hills.follow(street(*way), 960, False)[0]
                road = road if way is pieces else road[::-1]
                self.assertGreater(min(b-a for a, b in zip(road, road[1:])), -.01, deep)

    def test_a_long_hole_in_a_climb(self):
        """Behind it lies the upper end of the climb, and a lower road comes up to that from one side. This begins a bit later."""
        pieces = ((0, 360, 0, 0), (360, 392, 0, 4, -9, 2), (392, 400, 4, 5, -14, -6), (480, 500, 15, 15, -14, -11), (500, 512, 15, 15, -14, -5),
                  (512, 528, 15, 15, -14, 2), (528, 540, 15, 15, -3, 7), (540, 556, 15, 15, 2, 14), (556, 960, 15, 15), (528, 556, 9, 15, -14, 1))
        for way in pieces, turned(pieces):
            heights = survey(*way)[0]
            self.assertEqual((heights if way is pieces else [0, *heights[::-1]])[60:72], [15]*12)

    def test_a_road_that_crosses_at_a_slant(self):
        """It comes from one side and lies a little lower there. The hole in front of it ends where it begins, not where it is in the middle."""
        def ground(metre, aside):
            found = [20] if metre <= 400 and abs(aside) <= 9 else [12-.05*(metre-480)] if metre >= 510 and abs(aside) <= 9 else []
            return found+[12-.1*(metre-480)+.11*aside]*(440 <= metre <= 530 and abs(aside-.4*(metre-480)) <= 5)
        for way in ground, lambda metre, aside: ground(959-metre, -aside):
            _, solid, _ = hills.follow(way, 960, False)
            self.assertIn(solid.count(False), range(39, 46))

    def test_a_seam_in_the_road(self):
        """The road behind a hole begins far to one side. Before it is in the middle, two metres of it are missing."""
        pieces = (0, 400, 0, 0), (455, 480, 0, 0, -14, -11), (483, 960, 0, 0, -14, 9)
        for way in pieces, turned(pieces):
            self.assertEqual(hills.follow(street(*way), 960, False)[1].count(False), 56)

    def test_it_stays_on_a_road_that_goes_on(self):
        """Beside the road there is another one, a little higher, and for some metres one more below that. Cars stand on the upper
        one of these two. That is nothing for those who drive beside them."""
        for high in (.7, 1.2):
            for low in (-.5, .35):
                pieces = (0, 960, 0, 0), (300, 480, high, high, 7, 14), (400, 416, low, low, 7, 14)
                for way in pieces, turned(pieces):
                    self.assertEqual(survey(*way), ([0]*120, [], []))

    def test_two_roads_up_a_hill(self):
        """They end together. Who is on the upper one stays there, though the other one is in the middle. That begins with a step."""
        pieces = ((0, 400, 0, 0, -9, 9), (400, 440, 0, 10, -9, -2.5), (400, 404, -2.2, -.6, -2, 6), (404, 440, -.6, 10, -2, 6), (440, 960, 10, 10, -9, 9))
        for way in pieces, turned(pieces):
            heights = survey(*way)[0]
            heights = (heights if way is pieces else [0, *heights[::-1]])[50:56]
            for low, high in zip(heights, heights[1:]):
                self.assertAlmostEqual(high-low, 2.1, delta=.4)

    def test_it_leaves_a_road_that_goes_away(self):
        """On one side the road climbs away from the line, and the one to take begins on the other side, a little lower."""
        for hole in 0, 4, 6:
            for first in 405, 415, 425:
                pieces = (0, 400, 1, 1, -9, 9), (400, 480, 1, 5, -14, -3), (400+hole, first, 0, 0, 3, 9), (first, 960, 0, 0, -2, 9)
                for way in pieces, turned(pieces):
                    self.assertLess(max(survey(*way)[0]), 1.6, (hole, first))

    def test_roads_with_many_holes(self):
        """Wherever the finder says that there is a road, the ground has one, in both directions."""
        for seed in range(32):
            draw, metre, height, pieces = random.Random(seed), 60, 0, [(0, 60, 0, 0)]
            while metre < 400:
                size, rise = draw.choice((6, 10, 24, 40)), draw.choice((-2, -1, 0, 0, 1, 2))
                pieces.append((metre, metre+size, height, height+rise))
                metre, height = metre+size+draw.choice((0, 2, 9, 15)), height+rise+draw.choice((-1.5, 0, 0, 1.5))
            pieces.append((metre, 480, height, height))
            for way in pieces, turned(pieces, 480):
                ground = street(*way)
                road, solid, _ = hills.follow(ground, 480, False)
                self.assertLess(max(min(abs(there-height) for there in ground(metre, 0)) for metre, height in enumerate(road) if solid[metre]), .01, seed)

    def test_a_box_on_the_road(self):
        """Something flat that stands on the road is no part of it, whether its ends are upright or steep. One with a ramp in front is."""
        for front in range(7):
            box = (0, 960, 0, 0), (410+front, 440-front, 1.5, 1.5, -8, 4)
            if front:
                box += (410, 410+front, 0, 1.5, -8, 4), (440-front, 440, 1.5, 0, -8, 4)
            for way in box, turned(box):
                heights, gaps, left = survey(*way)
                self.assertLess(max(map(abs, heights)), .2, front)
                self.assertEqual((gaps, left), ([], []))
        heights = survey((0, 960, 0, 0), (400, 410, 0, 1.5), (410, 440, 1.5, 1.5, -14, 14))[0]
        self.assertEqual(heights[52:55], [1.5]*3)
        ramp = (0, 960, 0, 0), (400, 410, 0, 2.5)  # From behind it is a wall, and nobody gets up there.
        self.assertEqual([max(survey(*way)[0]) for way in (ramp, turned(ramp))], [2, 0])

    def test_a_cut_corner(self):
        """The line leaves the road and comes back to it further down. There the road had a longer way than the line."""
        pieces = (0, 400, 11, 11), (400, 420, 11, 10.5, -12, -6), (460, 960, 0, 0)
        for way in pieces, turned(pieces):
            heights, gaps, left = survey(*way)
            self.assertEqual((gaps, left, heights[40], heights[80]), ([], ["no ramp"], *((11, 0) if way is pieces else (0, 11))))
            self.assertLess(max(abs(b-a) for a, b in zip(heights, heights[1:])), .16*8)
        # A hill that is as steep as that stays what it is.
        heights = survey((0, 400, 20, 20), (400, 440, 20, 8), (460, 480, 2, -4), (480, 960, -4, -4))[0]
        self.assertEqual([round(a-b, 1) for a, b in zip(heights[51:59], heights[52:])], [2.4]*8)

    def test_the_foot_of_a_hill(self):
        """A steep hill ends above a plate that begins below it, or its last part is only there beside the middle. The road goes on
        down to the foot as evenly as the hill does."""
        for steepest, *pieces in ((.31, (400, 450, 20, 5), (430, 960, 2.3, 2.3)), (.31, (400, 452, 20, 4.4), (440, 960, 2.3, 2.3)),
                                  (.31, (400, 440, 20, 8), (425, 470, 6, 4), (470, 960, 4, 4)),
                                  (.38, (400, 430, 20, 11), (425, 450, 12.5, 3.5, -14, -7), (450, 485, 3.5, -4, -14, -7), (480, 960, -4, -4)),
                                  (.38, (400, 430, 20, 11), (425, 450, 12.5, 3.5, -14, -7), (450, 475, 3.5, -4, -14, -7), (460, 960, -4, -4))):
            pieces.insert(0, (0, 400, 20, 20))
            for way in pieces, turned(pieces):
                heights = survey(*way)[0]
                self.assertLess(max(abs(b-a) for a, b in zip(heights, heights[1:])), 8*steepest, pieces)

    def test_both_directions_have_the_same_road(self):
        for pieces in (((0, 440, 8, 8), (441, 960, 0, 0)), ((0, 400, 0, 0), (400, 436, 0, 8), (470, 506, 8, 0), (506, 960, 0, 0)),
                       ((0, 400, 20, 20), (400, 450, 20, 5), (470, 960, 0, 0)), ((0, 400, 0, 0), (380, 480, 0, 0, 8, 12), (464, 960, 2, 2))):
            there, back = (hills.survey(street(*way), 120, race)[2]["road"] for way, race in ((pieces, (4, 110)), (turned(pieces), (10, 116))))
            self.assertLess(max(abs(a-b) for a, b in zip(there[1:], back[:0:-1])), .5)

    def test_a_drop_begins_at_the_edge(self):
        heights, gaps, left = survey((0, 400, 4, 4), (401, 960, 0, 0))
        self.assertEqual((heights[48:54], gaps, left), ([4, 4, 4, 1.7, 0, 0], [], []))
        heights = survey((0, 400, 0, 0), (401, 960, 4, 4))[0]
        self.assertEqual((heights[:48], heights[51:]), ([0]*48, [4]*69))

    def test_a_circuit_ends_where_it_begins(self):
        """The bridge over the start line is the road of another street. Without what comes before it nobody could tell."""
        pieces = (0, 960, 0, 0), (0, 40, 6, 6), (930, 960, 6, 6)
        self.assertEqual(survey(*pieces, race=None), ([0]*120, [], []))

    def test_too_little_ground(self):
        for pieces in ((), ((0, 400, 0, 0),)):
            with self.assertRaisesRegex(ValueError, "ground along the course"):
                survey(*pieces)


class Gaps(unittest.TestCase):
    def test_a_ramp_with_a_gap(self):
        heights, gaps, left = survey(*RAMP, BEHIND)
        self.assertEqual((gaps, left), ([[50, 55, 57]], []))
        # Across the gap the line goes straight on. The table has the ends of both sides.
        self.assertEqual(heights[49:59], [0, 0, 1.6, 3.2, 4.8, 6.4, 8, 6.5, 5, 5])
        self.assertEqual(survey(*RAMP, BEHIND, (430, 480, -4, -4)), (heights, gaps, left))

    def test_the_edges_come_to_lie_between_two_sectors(self):
        """They do so wherever they are. The slope of the ramp and the way across stay about the same."""
        for off in range(8):
            heights, gaps, left = survey((0, 400+off, 0, 0), (400+off, 440+off, 0, 8), (460+off, 960, 5, 5))
            (ramp, edge, land), = gaps
            self.assertAlmostEqual(8*edge, 440+off, delta=4)
            self.assertAlmostEqual(8*land, 460+off, delta=4)
            self.assertIn(ramp, (50, 51))
            self.assertEqual((heights[edge], heights[land]), (8, 5))
            self.assertAlmostEqual(heights[edge]-heights[edge-1], 1.6, delta=.2)

    def test_a_ramp_with_a_flat_end(self):
        """Cars fly from where it stops climbing. Its last metres can lie at one side only, if the edge runs across the road."""
        down = (470, 510, 8, 0), (510, 960, 0, 0)
        for end in ((), ((440, 443, 8, 8),), ((440, 443, 8, 8, 3.5, 14), (440, 444, 8, 1)), ((440, 443, 8, 8, 7.5, 14), (440, 444, 8, 1)),
                    [(440, 440+i, 8, 8+.2*i, 1.5*i-.1, 14) for i in range(1, 4)]):
            for way, row in ((*RAMP, *end, *down), [50, 55, 59]), (turned((*RAMP, *end, *down)), [56, 61, 65]):
                heights, gaps, left = survey(*way)
                self.assertEqual((gaps, left), ([row], []), end)
                self.assertAlmostEqual(heights[row[1]]-heights[row[1]-1], 1.6, delta=.2)

    def test_not_every_hole_is_a_gap(self):
        for reason, pieces, more in (
                ("nobody gets across", (*RAMP, (500, 960, 5, 5)), {}),
                ("nobody gets across", (*RAMP, (470, 960, 9.5, 9.5)), {}),
                ("no ramp", ((0, 440, 0, 0), (472, 960, 0, 0)), {}),
                ("too long", (*RAMP, (510, 960, 5, 5)), {}),
                ("at the line", (*RAMP, BEHIND), dict(race=(52, 110))),
                ("at the line", (*RAMP, BEHIND), dict(race=(4, 57))),
                ("too close to another one", (*RAMP, (460, 480, 5, 5), (480, 532, 5, 12.8), (550, 960, 11, 11)), {})):
            _, gaps, left = survey(*pieces, **more)
            self.assertEqual(left, [reason], pieces)
            self.assertEqual(len(gaps), int(reason.startswith("too close")))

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
        found = convert.road_heights(convert.ground_grid(raw)[0], points, meta)
        self.assertEqual((meta["jumps"], meta["no_jumps"], meta["metres_without_ground"]), ([[50, 55, 57]], [], 19))
        self.assertEqual([round(h, 1) for h in found[54:59]], [16.4, 18, 16.5, 15, 15])
        self.assertEqual((found[:50], found[140:]), ([10]*50, [10]*20))


class Facts(unittest.TestCase):
    def test_cars_fly_over_a_crest(self):
        road = hills.survey(street((0, 400, 0, 0), (400, 440, 0, 6), (440, 480, 6, 0), (480, 960, 0, 0)), 120, (4, 110))[2]["road"]
        (metre, seconds, high, landing), = hills.flights(road, [], 32, 880)
        self.assertAlmostEqual(metre, 440, delta=3)
        # From a slope of 15 percent to the same one down: 2*v*.3/g.
        self.assertAlmostEqual(seconds, 2*40*.15/9.81, delta=.15)
        self.assertEqual((high > 1, landing > 9), (True, True))
        self.assertEqual(hills.flights(road, [], 32, 880, speed=5), [])

    def test_what_the_program_prints(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder)/"Tracks").mkdir()
            (Path(folder)/"Tracks/TRACKB1102.lzc").write_bytes(street_file(*MARKS, ground=((-100, 400, 0, 0), (400, 440, 0, 8), (460, 1200, 5, 5))))
            there, back = (hills.facts(folder, number, folder) for number in (1102, 2102))
            self.assertEqual(sorted(path.name for path in Path(folder).glob("*.png")), ["1102.png", "2102.png"])
        gap, = there["gaps"]
        self.assertEqual({key: gap[key] for key in ("percent", "ramp", "gap", "lower")}, dict(percent=20, ramp=40, gap=19, lower=3))
        self.assertAlmostEqual(gap["at"], 440-104, delta=1)
        self.assertEqual((there["course"], there["metres"], there["lost"], there["left"], there["steepest"][0]), (1102, 800, 19, [], 20))
        self.assertAlmostEqual(sum(there["percent"]), 100, delta=.5)
        self.assertEqual((back["gaps"], [row["reason"] for row in back["left"]]), ([], ["no ramp"]))


if __name__ == "__main__":
    unittest.main()
