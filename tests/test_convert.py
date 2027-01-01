"""Original synthetic fixtures plus opt-in private conversion checks."""
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import convert as cv
import surfaces


def chunk(tag, payload):
    return struct.pack("<II", tag, len(payload)) + payload


def jdlz(body, expected):
    return struct.pack("<4sIII", b"JDLZ", 0x1002, expected, 16 + len(body)) + body


def square(last=4, x=-16):
    """Clockwise 32 m square on a single flat 80 m square ground polygon."""
    path = struct.pack("<xBhh6xf24x", 1, 0, last, 128)
    pts = [(x, -16), (-16, 16), (16, 16), (16, -16)]
    nodes = b"".join(struct.pack("<ff8xf", a, b, i * 32) for i, (a, b) in enumerate(pts))
    plane = struct.pack("<3xBh2x12h", 16, 2, -320, 320, 320, -320,
                        -320, -320, 320, 320, 0, 0, 0, 0)
    return (chunk(0x80034147, chunk(0x34148, path) + chunk(0x34149, nodes))
            + chunk(0x34132, plane))


HILL = [(100*i-100, 100*i, 2*i, 2*i+2) for i in range(13)]


def street(*marks, nodes=26, kink=0, closed=0, ground=HILL):
    """An open street of 1 km to the east with 40 m between its nodes. Each piece of its ground goes from one metre to another and
    from one height to another. Usually it climbs 1 m in 50 m."""
    path = struct.pack("<xBhh6xf24x", closed, 0, nodes, 40 * (nodes - 1))
    route = b"".join(struct.pack("<ff8xf", 40 * i - 500, kink * (i % 2), 40 * i) for i in range(nodes))
    rows = b"".join(struct.pack("<8xI4xff24x", cv.solid_key(name), x - 500, 0) for name, x in marks)
    planes = b""
    for west, east, low, high in ground:
        west, east, base = 8 * (west - 500), 8 * (east - 500), min(low, high)
        planes += struct.pack("<3xBh2x12h", 16, base, west, east, east, west, -160, -160, 160, 160,
                              *(256 * (height - base) for height in (low, high, high, low)))
    # The rows of the markers start at a multiple of 16 bytes in the file.
    return (chunk(0x34146, bytes(8) + rows) +
            chunk(0x80034147, chunk(0x34148, path) + chunk(0x34149, route)) + chunk(0x34132, planes))


def boxes(bad_index=False):
    """A boxy synthetic body with independent, file-aligned stock component chunks."""
    output = bytearray()
    parts = [b"RX7_BASE_A"]
    parts.extend(b"RX7_KIT00_" + name + b"_A" for name in
                 b"BODY ROOF HOOD TRUNK FRONT_BUMPER REAR_BUMPER BRAKELIGHT HEADLIGHT SKIRT".split())
    for name in parts:
        body = bytearray()

        def append(tag, payload, alignment):
            pos = len(output) + 16 + len(body)
            padding = cv.aligned(pos, alignment) - pos
            body.extend(chunk(tag, bytes(padding) + payload))

        append(0x134011, struct.pack("<16xI128x", cv.solid_key(name)) + name + b"\0", 16)
        append(0x134900, struct.pack("<52xI8x", 4), 16)
        vertices = [(-2, -.8, 1), (2, -.8, 1), (-2, .8, 1), (2, .8, 1)]
        append(0x134B01, b"".join(struct.pack("<fff24x", *v) for v in vertices), 128)
        append(0x134B02, struct.pack("<12xI36xI4x", 6, 0), 16)
        append(0x134B03, struct.pack("<6H", 0, 1, 2, 1, 8 if bad_index else 3, 2), 16)
        output.extend(chunk(0x80134010, body))
    return bytes(output)


def lamps():
    # One tall right-hand street lamp and a 21 m left-hand building.
    output = bytearray()
    entries = bytearray()
    keys = bytearray()
    for i, (name, x, height) in enumerate(((b"XO_STREETLIGHT", -12, 10), (b"XB_TEST", -30, 21))):
        head = struct.pack("<16xI128x", i + 1) + name + b"\0"
        output.extend(chunk(0x134011, bytes(-(len(output) + 8) % 16) + head))
        entries.extend(struct.pack("<6hH34x", x, 0, 2, x, 0, 2 + height, i))
        keys.extend(struct.pack("<I68x", i + 1))
    instances = chunk(0x34103, bytes(-(len(output) + 16) % 16) + entries)
    output.extend(chunk(0x80034100, instances + chunk(0x34102, keys)))
    return bytes(output)


def texture_pack(offset=0):
    """An original in-memory texture with a four-color test pattern."""
    name = surfaces.TILE
    head = chunk(0x33310001, struct.pack("<4x28s64xI", b"TRACK", 543))
    mips = [bytes(size * size) for size in (512, 256, 128)]
    mips.append(struct.pack("<8xHHI", 31, 0xf800, 0xe4e4e4e4) * 256)
    record = struct.pack("<12x24sI8xI4xI8xHH6xB45x", name, cv.solid_key(name), offset,
                         sum(map(len, mips)), 512, 512, len(mips))
    head += chunk(0x33310004, record)
    head += chunk(0x33310005, struct.pack("<20x4s8x", b"DXT3"))
    head += chunk(0x33320001, struct.pack("<12xI", 543))
    padding = bytes(-(len(head) + 16) % 128)
    return chunk(0xb3300000, head + chunk(0x33320002, padding + b"".join(mips)))


class Conversion(unittest.TestCase):
    def test_jdlz_literals_overlap_and_far_copy(self):
        self.assertEqual(cv.unpack(jdlz(b"\x04\x01ab\x01\x03", 8)), b"abababab")
        body = b"\0\0abcdefgh\0ijklmnop\x02q\0\0"
        self.assertEqual(cv.unpack(jdlz(body, 20)), b"abcdefghijklmnopqabc")

    def test_jdlz_malformed(self):
        for data in (b"", b"JDLZ", jdlz(b"\x01\x01\x00\x00", 9), jdlz(b"\0", 1),
                     jdlz(b"a", cv.MAX_BYTES + 1), jdlz(b"xy", 40)[:-1]):
            with self.subTest(length=len(data)), self.assertRaises(ValueError):
                cv.unpack(data)

    def test_container_limits(self):
        nested = b""
        for i in range(21):
            nested = chunk(0x80000000, nested)
        for raw in (nested, b"\0", chunk(1, b"ok")[:-1], chunk(0x80000000, b"bad")):
            with self.subTest(length=len(raw)), self.assertRaises(ValueError):
                list(cv.chunks(raw, recursive=True))

    def test_curve_ground_and_scenery(self):
        meta = {}
        road = cv.road_geometry(square(), lamps(), meta)
        self.assertEqual(len(road), 16)
        self.assertLess(abs(sum(s[0] for s in road) - 6283), 10)
        self.assertTrue(all(s[1:3] == (0, 1200) for s in road))
        self.assertEqual(meta["ground_samples"], 16)
        self.assertEqual(meta["wall_samples"], 0)
        flags = [r[3] for r in road if r[3]]
        self.assertEqual(flags, [2 | 4 | (7 << 4) | (1 << 15)])

    def test_invalid_curves(self):
        for data in (square(last=6), square(x=float("nan")), square(last=2), b""):
            with self.assertRaises(ValueError):
                cv.centreline(data, {})

    def test_circuit_backward(self):
        forward, backward = cv.centreline(square(), {}), cv.centreline(square(), {}, True)
        self.assertEqual(len(forward), len(backward))
        for a, b in zip(forward, backward[:1] + backward[:0:-1]):
            self.assertAlmostEqual(a, b, 9)

    def test_sprint(self):
        marks = ((b"ForwardStartLine", 104), (b"SplitTimeBoundary1", 350), (b"SplitTimeBoundary2", 600),
                 (b"ForwardFinishLine", 904), (b"BackwardStartLine", 880), (b"BackwardFinishLine", 160))
        meta = {}
        road = cv.road_geometry(street(*marks), lamps(), meta, 1102)
        # 800 m of race, 96 m behind it to the end of the route, 104 m before it from the beginning.
        # The view needs 18 sectors at both ends.
        self.assertEqual((meta["finish"], meta["seam"], len(road)), (100, 118, 136))
        self.assertEqual(meta["source_length_m"], 800)
        self.assertEqual([round(meta[f"split{i}_q24"] / (1 << 24) * 800) for i in (1, 2)], [246, 496])
        line = cv.sprint_line(street(*marks), {})
        self.assertEqual([round(p.real + 500) for p in (line[0], line[100], line[117], line[118], line[135])],
                         [104, 904, 1040, -40, 96])
        # The street climbs 16 cm in a sector, except where the end of the array meets the street before the start.
        self.assertEqual({s[1] for i, s in enumerate(road) if 0 < i < 110}, {16})
        self.assertEqual(road[117][:2], (0, 0))
        self.assertEqual(sum(s[0] for s in road), 0)

        meta = {}
        road = cv.road_geometry(street(*marks), lamps(), meta, 2102)
        self.assertEqual((meta["finish"], meta["source_length_m"]), (90, 720))
        self.assertEqual({s[1] for i, s in enumerate(road) if 0 < i < 90}, {-16})
        self.assertEqual([round(meta[f"split{i}_q24"] / (1 << 24) * 720) for i in (1, 2)], [280, 530])

    def test_jumps_of_a_street(self):
        """A ramp of 40 m with a gap of 20 m behind it. The other way nobody gets up there, and the road goes straight on."""
        marks = ((b"ForwardStartLine", 104), (b"ForwardFinishLine", 904), (b"BackwardStartLine", 880), (b"BackwardFinishLine", 160))
        raw = street(*marks, ground=((-100, 400, 0, 0), (400, 440, 0, 8), (460, 1200, 5, 5)))
        meta, back = {}, {}
        road = cv.road_geometry(raw, lamps(), meta, 1102)
        self.assertEqual((meta["jumps"], meta["no_jumps"]), ([[37, 42, 45, 160]], []))
        self.assertEqual([row[1] for row in road[36:46]], [0, *[160]*5, *[-100]*3, 0])
        # The guest gets the ramp as it is. Anything else as steep would be less so.
        self.assertEqual(cv.paved(road, meta), road)
        self.assertEqual([row[1] for row in cv.paved(road, {})[36:46]], [0, *[cv.STEEP]*5, *[-cv.STEEP]*3, 0])
        self.assertEqual(cv.extras(meta)[-2:], ["#define COURSE_JUMPS 1", "static const short course_jumps[][4]={{37,42,45,160},};"])
        reverse = cv.road_geometry(raw, lamps(), back, 2102)
        self.assertNotIn("jumps", back)
        self.assertFalse(any("COURSE_JUMPS" in line for line in cv.extras(back)))
        self.assertEqual(sum(row[1] for row in reverse[:90]), -500)

    def test_sprint_gates(self):
        for marks in ((), ((b"ForwardStartLine", 700), (b"ForwardFinishLine", 300)),
                      ((b"ForwardStartLine", 700), (b"ForwardFinishLine", 900))):
            with self.subTest(marks=marks):
                if marks:
                    with self.assertRaisesRegex(ValueError, "finish line"):
                        cv.sprint_line(street(*marks), {})
                    continue
                # Without markers a race starts after a twentieth of the street and ends with it.
                meta = {}
                line = cv.sprint_line(street(), meta)
                self.assertEqual((meta["start_m"], meta["finish_m"]), (50, 1000))
                self.assertEqual(len(line), meta["finish"] + 2 * cv.VIEW)
        # Splits in the wrong order are replaced by thirds.
        meta = {}
        cv.sprint_line(street((b"SplitTimeBoundary1", 800), (b"SplitTimeBoundary2", 200)), meta)
        self.assertEqual((meta["split1_q24"], meta["split2_q24"]), (round((1 << 24) / 3), round((1 << 25) / 3)))

    def test_open_and_closed(self):
        with self.assertRaisesRegex(ValueError, "open street"):
            cv.sprint_line(square(), {})
        with self.assertRaisesRegex(ValueError, "closed circuit"):
            cv.centreline(street(), {})
        self.assertEqual(cv.source(1003), (1003, False))
        self.assertEqual(cv.source(2109), (1109, True))
        self.assertEqual(len(set(cv.COURSES)), 2*(8+8+6)+8)

    def test_car_index_bounds(self):
        with self.assertRaisesRegex(ValueError, "vertex index"):
            cv.car_shell(boxes(bad_index=True), {})
        with self.assertRaisesRegex(ValueError, "incomplete"):
            cv.car_shell(chunk(1, bytes(4)), {})

    def test_synthetic_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "sample"
            files = {"cars/rX7/geometry.bin": boxes(), "TRacks/Trackb1001.lzc": square(),
                     "TRacks/StreamL1RA.bun": lamps()}
            for relative, contents in files.items():
                f = data / relative
                f.parent.mkdir(exist_ok=True, parents=True)
                f.write_bytes(contents)
            dst = Path(tmp) / "course.h"
            first = cv.convert(dst, data)
            self.assertEqual(first, cv.convert(dst, data))
            self.assertEqual(first["guest_sha256"], hashlib.sha256(dst.read_bytes()).hexdigest())
            self.assertEqual(first["car_body_triangles"], 20)
            self.assertEqual(first, json.loads(dst.with_suffix(".manifest.json").read_bytes()))
            self.assertIn(b"#define COURSE_COUNT 16", dst.read_bytes())
            self.assertIn(b"#define COURSE_FIXTURE 0", dst.read_bytes())
            self.assertFalse(first["fixture"])
            with self.assertRaisesRegex(ValueError, "outside"):
                cv.convert(data / "new.h", data)
            with self.assertRaisesRegex(ValueError, "unknown"):
                cv.convert(dst, data, car="../RX7")
            with self.assertRaisesRegex(ValueError, "unknown"):
                cv.convert(dst, data, track=1001.0)
            (data / "TRacks/Trackb1001.lzc").write_bytes(b"JDLZ")
            with self.assertRaisesRegex(ValueError, "JDLZ"):
                cv.convert(dst, data)
            self.assertEqual(first["guest_sha256"], hashlib.sha256(dst.read_bytes()).hexdigest())

    def test_fixture_is_distinct(self):
        road, faces, meta = cv.fixture()
        self.assertIn(b"#define COURSE_FIXTURE 1", cv.header(road, faces, meta))
        self.assertEqual(len(road), 128)
        self.assertTrue(0 < len(faces) < 100)
        self.assertTrue(all(len(tri) == 9 and 0 <= color <= 32767 for tri, color in faces))
        self.assertGreaterEqual(max(s[0] for s in road), 32)

    def test_dxt3_color_plane(self):
        meta = {}
        tile = surfaces.road_tile(texture_pack(), meta)
        self.assertEqual(meta["mip"], 3)
        # DXT3 always interpolates four colors, including when endpoint 1 > 0.
        expected = (31 << 10, 31, (21 << 10) | 10, (10 << 10) | 21)
        self.assertEqual(tile, struct.pack("<4H", *expected) * 1024)
        self.assertEqual(surfaces.decode_mip(bytes(4096)), b"\0\x80" * 4096)
        with self.assertRaises(ValueError):
            surfaces.road_tile(texture_pack(offset=1), {})
        with self.assertRaises(ValueError):
            surfaces.road_tile(chunk(0x33310001, bytes(4)), {})
        with self.assertRaises(ValueError):
            surfaces.decode_mip(bytes(4095))

    def test_fixture_tile(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "road.bin"
            meta = surfaces.bake(None, 1001, out)
            self.assertEqual(meta["bytes"], 8192)
            self.assertEqual(out.read_bytes(), surfaces.fixture_tile())
            self.assertTrue(meta["fixture"])
            self.assertEqual(meta["sha256"], hashlib.sha256(out.read_bytes()).hexdigest())

    @unittest.skipUnless(os.environ.get("NSFU_TEST_DATA"), "requires private data")
    def test_local_conversions(self):
        root = Path(os.environ["NSFU_TEST_DATA"])
        stream = cv.unpack((root / "Tracks/STREAML1RA.BUN").read_bytes())
        tile = surfaces.road_tile(stream, {})
        self.assertEqual(len(tile), 8192)
        self.assertNotEqual(tile, surfaces.fixture_tile())
        cars, courses = set(), set()
        for car in cv.CARS:
            meta = {}
            raw = cv.unpack((root / f"Cars/{car}/GEOMETRY.BIN").read_bytes())
            faces = cv.car_shell(raw, meta, car)
            self.assertTrue(240 <= len(faces) <= 320)
            if car == "RX7":
                self.assertEqual(meta["car_solids"], 399)
            cars.add(tuple(faces))
        for track in cv.TRACKS:
            meta = {}
            raw = cv.unpack((root / f"Tracks/TRACKB{track}.lzc").read_bytes())
            road = cv.road_geometry(raw, stream, meta)
            self.assertLessEqual(abs(len(road) * 8 - meta["source_length_m"]), 4)
            self.assertEqual(meta["projected_gates"], 3)
            self.assertTrue(0 < meta["split1_q24"] < meta["split2_q24"] < 1 << 24)
            self.assertEqual(sum(s[1] for s in road), 0)
            self.assertTrue(all(250 <= s[2] <= 2400 and 0 <= s[3] <= 65535 for s in road))
            self.assertGreater(meta["lamp_segments"] * meta["building_segments"], 0)
            courses.add(tuple(road))
        self.assertEqual(len(cars), len(cv.CARS))
        self.assertEqual(len(courses), len(cv.TRACKS))


if __name__ == "__main__":
    unittest.main()
