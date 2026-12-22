# SPDX-License-Identifier: Apache-2.0
"""The lanes and walls of a drag strip, on a made-up street."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import convert as cv
import strip


def chunk(tag, payload):
    return struct.pack("<II", tag, len(payload))+payload


def middle(x):
    """The street runs east and swings 24 m to the north."""
    t = min(1, max(0, (x-300)/600))
    return 24*t*t*(3-2*t)


def ramp(x, first, last):
    """From 0 to 1 between two places."""
    return min(1, max(0, (x-first)/(last-first)))


def quad(corners, heights, flags):
    base = int(min(heights)//1)
    return struct.pack("<3xBh2x12h", flags, base, *(round(8*x) for x, _ in corners), *(round(8*y) for _, y in corners),
                       *(round(256*(z-base)) for z in heights))


def wall(start, left, end, right, low=0, high=1.5):
    """A wall from one place to another. Places are metres from the start line, and to the right of the road's middle."""
    a, b = ((x, middle(x)-side) for x, side in ((start, left), (end, right)))
    return quad((a, b, b, a), (low, low, high, high), 18)


def street(*walls, lanes=lambda x: (-5.25, -1.75, 1.75, 5.25), more=lambda x: (), route=2., level=0., places=4):
    """A flat strip of 1,000 m to the east with its route some metres to the left of the four lanes.

    more has the places of up to two other lanes to the east. One that is not there lies 100 m away.
    """
    ends = range(-160, 1161, 20)
    path = struct.pack("<xBhh6xf24x", 0, 0, len(ends), 1320)
    nodes = b"".join(struct.pack("<ff8xf", x, middle(x)+route, x+160) for x in ends)
    marks = [(b"ForwardStartLine", 0, 0, 0), (b"ForwardFinishLine", 0, 1000, 0), (b"BackwardStartLine", 0, 990, 0),
             (b"BackwardFinishLine", 0, 10, 0)]
    for name, x in ((b"ForwardStartingPosition", -4), (b"BackwardStartingPosition", 994)):
        marks += [(name, i, x, side) for i, side in enumerate(sorted(lanes(x))[:places])]
    rows = b"".join(struct.pack("<8xIi3f20x", cv.solid_key(name), i, x, middle(x)-side, 0) for name, i, x, side in marks)
    head = bytearray(0x27c)
    spots = range(-150, 1151, 13)
    struct.pack_into("<h", head, 0x10, len(spots))
    head[0x270:0x276] = 1, 1, 1, 1, 0, 0  # Two lanes to the east with the others, and two to the west.
    head[0x276:0x27c] = 1, 1, 0, 0, 0, 0
    net = b""
    for x in spots:
        node = bytearray(0x88)
        struct.pack_into("<3f", node, 0, x, middle(x), level)
        way = complex(1, (middle(x+1)-middle(x-1))/2)
        way /= abs(way)
        struct.pack_into("<4f", node, 0xc, way.real, way.imag, -way.real, -way.imag)
        a, b, c, d, e, f = [*lanes(x), *more(x), 100, 100][:6]
        struct.pack_into("<12h", node, 0x52, *(round(256*side) for side in (c, d, e, f, 0, 0, -b, -a, 0, 0, 0, 0)))
        net += node
    ground = b"".join(quad(((x, -60), (x+100, -60), (x+100, 100), (x, 100)), [level]*4, 16) for x in range(-300, 1300, 100))
    # The rows of the markers start at a multiple of 16 bytes in the file.
    return (chunk(0x34146, bytes(8)+rows)+chunk(0x80034147, chunk(0x34148, path)+chunk(0x34149, nodes))
            +chunk(0x34121, bytes(head)+net)+chunk(0x34132, ground+b"".join(walls)))


class Strip(unittest.TestCase):
    def survey(self, *walls, backward=False, **options):
        meta = {}
        self.points, self.ways, self.heights, self.widths = strip.survey(street(*walls, **options), meta, backward)
        return meta

    def near(self, rows, expected):
        """Compare closures or walls. Their metres may be off by a cell of the map."""
        self.assertEqual([row[2:3] for row in rows], [row[2:3] for row in expected])
        for row, other in zip(rows, expected):
            for a, b in zip(row, other):
                self.assertAlmostEqual(a, b, delta=strip.CELL)

    def test_the_course_runs_in_the_middle_of_the_lanes(self):
        for backward in (False, True):
            with self.subTest(backward=backward):
                meta = self.survey(backward=backward)
                count = 122 if backward else 125
                self.assertEqual((meta["finish"], meta["closures"], meta["walls"]), (count, [], []))
                self.assertEqual({len(x) for x in (self.points, self.ways, self.heights, self.widths, meta["lanes"])},
                                 {len(self.points)})
                for p in self.points:
                    self.assertLess(abs(p.imag-middle(p.real)), .2)
                for row, width in zip(meta["lanes"], self.widths):
                    for x, place in zip(row, (-5.25, -1.75, 1.75, 5.25)):
                        self.assertAlmostEqual(x/256, place, delta=.2)
                    self.assertAlmostEqual(width, 700, delta=20)
                self.assertEqual(set(self.heights), {0})
                start = 990 if backward else 0
                self.assertAlmostEqual(self.points[0].real, start, delta=1)

    def test_lanes_that_part_around_an_obstacle(self):
        def lanes(x):
            swing = 2.5*max(0, 1-abs(x-500)/100)
            return -5.25-swing, -1.75-swing, 1.75+swing, 5.25+swing
        meta = self.survey(wall(470, -1, 470, 1), wall(470, -1, 530, -1), wall(470, 1, 530, 1), wall(530, -1, 530, 1), lanes=lanes)
        self.assertEqual(meta["closures"], [])
        self.near(meta["walls"], [[470, 531, 2]])
        self.assertAlmostEqual(meta["lanes"][62][3]/256, 7.5, delta=.4)
        self.assertEqual(self.widths[62], max(self.widths))

    def test_a_lane_that_ends_in_another(self):
        """The second lane ends. The first one takes its place, and a lane further left that of the first."""
        def lanes(x):
            move = 3.5*ramp(x, 400, 460)
            return (-5.25, -1.75, 1.75, 5.25) if x < 400 else (-8.75+move, -5.25+move, 1.75, 5.25)
        meta = self.survey(lanes=lanes, more=lambda x: (-8.75,) if x < 400 else ())
        for sector in (40, 70, 110):
            for x, place in zip(meta["lanes"][sector], (-5.25, -1.75, 1.75, 5.25)):
                self.assertAlmostEqual(x/256, place, delta=.2)
        self.assertGreater(min(b-a for row in meta["lanes"] for a, b in zip(row, row[1:]))/256, 2.4)

    def test_other_streets_behind_the_start(self):
        """Lanes that run together there are no reason to refuse the strip."""
        meta = self.survey(lanes=lambda x: (-5.25, -1.75, 1.75, 5.25-1.9*ramp(-x, 40, 80)))
        self.assertGreater(min(b-a for row in meta["lanes"] for a, b in zip(row, row[1:]))/256, 2.4)

    def test_a_way_around_a_closed_street(self):
        """A fence stands across all four lanes, from one end of a building site to the other."""
        site = [wall(a, 0, b, side) for side in (-8, 8) for a, b in ((480, 505), (720, 695))]
        site += [wall(505, side, 695, side) for side in (-8, 8)]

        def aside(x):
            return 5.25+6.75*ramp(x, 440, 480)*(1-ramp(x, 720, 760))
        for left, right in ((True, True), (True, False), (False, True)):
            for backward in (False, True):
                with self.subTest(left=left, right=right, backward=backward):
                    meta = self.survey(*site, more=lambda x: [aside(x)*way for way, there in ((-1, left), (1, right)) if there],
                                       backward=backward)
                    first, last = (270, 510) if backward else (480, 720)
                    closed = 0
                    for start, end, mask, _ in meta["closures"]:
                        self.assertTrue(first-strip.CELL <= start < end <= last+strip.CELL)
                        closed |= mask
                    # Only the outer lanes that have a street beside them stay open.
                    sides = (right, left) if backward else (left, right)
                    self.assertEqual(closed, 6+(not sides[0])+8*(not sides[1]))
                    row = meta["lanes"][(first+last)//16]
                    self.assertAlmostEqual((row[3]-row[0])/256, 10.5+6.75*(left+right), delta=.3)
        with self.assertRaisesRegex(ValueError, "no way through"):
            self.survey(*site)

    def test_closed_lanes(self):
        """A box of concrete on the right lane, and a barrier from the kerb across the left one."""
        box = wall(400, 3.8, 400, 7), wall(400, 3.8, 440, 3.8), wall(440, 3.8, 440, 7)
        barrier = wall(700, -7.2, 724, -3.6), wall(724, -3.6, 760, -3.6), wall(760, -3.6, 760, -7)
        meta = self.survey(*box, *barrier)
        self.near(meta["closures"], [[400, 441, 8, 0], [706, 761, 1, 0]])
        self.near(meta["walls"], [[400, 441, 4], [719, 761, 1]])
        # The same from the other side.
        meta = self.survey(*box, *barrier, backward=True)
        self.near(meta["closures"], [[230, 283, 8, 0], [550, 590, 1, 0]])

    def test_a_wall_can_be_a_trap(self):
        """Who is on the right of a wall that ends at a barrier has no way out."""
        meta = self.survey(wall(300, 3.5, 420, 3.5), wall(420, 3.5, 420, 7.5))
        self.near(meta["closures"], [[420, 421, 8, 120]])
        self.near(meta["walls"], [[300, 421, 4]])

    def test_short_openings_stay_closed(self):
        posts = [wall(x, 3.6, x, 7) for x in (500, 520, 545, 700)]
        self.near(self.survey(*posts)["closures"], [[500, 546, 8, 0], [700, 701, 8, 0]])

    def test_walls_that_no_car_can_hit(self):
        """A bridge above the road, a kerb and a wall on another street."""
        meta = self.survey(wall(300, -9, 300, 9, 4, 6), wall(500, -9, 500, 9, -2, .2), wall(600, -30, 600, -20))
        self.assertEqual((meta["closures"], meta["walls"]), ([], []))

    def test_a_tight_way_through(self):
        """Walls leave 1.2 m of every lane. That is less than a car, but the way is there."""
        posts = [wall(500, x-2.9, 500, x-.6) for x in (-5.25, -1.75, 1.75, 5.25, 8.75)]
        self.assertEqual(self.survey(*posts)["closures"], [])
        with self.assertRaisesRegex(ValueError, "no way through"):
            self.survey(wall(500, -8, 500, 8))

    def test_the_level_of_the_lanes_counts(self):
        """The road of the strip lies above another one."""
        raw = street(level=8.)
        ground = quad(((-300, -60), (1300, -60), (1300, 100), (-300, 100)), [0]*4, 16)
        # Start places below the road do not matter.
        table = raw.rindex(struct.pack("<I", 0x34132))
        size, = struct.unpack_from("<I", raw, table+4)
        both = raw[:table]+chunk(0x34132, ground+raw[table+8:table+8+size])
        for data in (raw, both):
            for height in strip.survey(data, {})[2]:
                self.assertAlmostEqual(height, 8, 6)

    def test_what_is_missing(self):
        with self.assertRaisesRegex(ValueError, "four cars"):
            self.survey(places=3)
        raw = street()
        with self.assertRaisesRegex(ValueError, "no lanes"):
            strip.survey(raw.replace(struct.pack("<I", 0x34121), struct.pack("<I", 0x34122)), {})

    def test_the_race_program_gets_the_tables(self):
        meta = self.survey(wall(400, 4.5, 400, 7))
        lines = cv.extras(meta)
        self.assertEqual(lines[:3], [f"#define COURSE_FINISH {meta['finish']}", f"#define COURSE_SEAM {meta['seam']}",
                                     "#define NSFU_DRAG_COURSE 1"])
        (row,) = meta["closures"]
        self.assertIn("drag_closures[][4]={{%d,%d,8,0},};" % tuple(row[:2]), lines[4])
        self.assertIn("drag_walls[][3]={{0,0,0},};", lines[5])


if __name__ == "__main__":
    unittest.main()
