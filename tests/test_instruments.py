# SPDX-License-Identifier: Apache-2.0
"""Portable instrument-sheet checks plus opt-in conversion of the owner's media."""
import os
from pathlib import Path
import re
import struct
import sys
import tempfile
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from convert import TRACKS, solid_key
from instruments import LCD, _font, _pack, _projection, _track_name, bake, radar


def chunk(tag, payload):
    return struct.pack("<II", tag, len(payload)) + payload


def digits():
    data = bytearray(512+128+16*10)
    data[:len(LCD)] = LCD.lower().encode("ascii")
    struct.pack_into("<4s6xH8xI", data, 512, b"FNTF", 10, 128)
    for i in range(10):
        struct.pack_into("<HBBHH", data, 640+16*i, ord("0")+i, 2, 2, 2*i, 0)
    return data


class InstrumentTests(unittest.TestCase):
    def test_pc_digit_rectangles(self):
        sheet = Image.new("RGBA", (20, 2), "white")
        data = digits()
        masks = _font(chunk(0x30201, data), LCD, sheet)
        self.assertEqual(set(masks), set("0123456789"))
        self.assertEqual(masks["4"].size, (2, 2))
        for key, value in ((512, 0), (532, 255), (644, 19), (640, ord("1"))):
            broken = data.copy()
            broken[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                _font(chunk(0x30201, broken), LCD, sheet)
        with self.assertRaises(ValueError):
            _font(chunk(0x30201, data), LCD, Image.new("RGBA", sheet.size))

    def test_pc_display_name(self):
        key = solid_key(b"TRACK_NAME_1001")
        data = struct.pack("<IIIIII", 16, 1, 16, 24, key, 0) + b"Down Town\0"
        self.assertEqual(_track_name(chunk(0x39000, data), 1001), "DOWN TOWN")
        for raw in (data[:15], data[:-1], data[:20] + b"\xff"*4 + data[24:]):
            with self.assertRaises(ValueError):
                _track_name(chunk(0x39000, raw), 1001)
        with self.assertRaises(ValueError):
            _track_name(chunk(0x39000, data), 1002)

    def test_transparent_half_and_opaque_ps1_words(self):
        tex = Image.new("RGBA", (6, 1))
        tex.putdata([(255, 255, 255, 0), (255, 0, 0, 255), (0, 255, 0, 128),
                     (0, 0, 255, 255), (0, 0, 0, 255), (0, 0, 0, 128)])
        page, clut = _pack(tex)
        words = struct.unpack("<256H", clut)
        self.assertEqual(page[0], 0)
        self.assertEqual([words[i] for i in page[:4]], [0, 31, 0x83e0, 0x7c00])
        self.assertTrue(0 < words[page[4]] < 0x8000)
        self.assertEqual(words[page[5]], 0x8000)

    def test_unknown_route(self):
        for n in (True, 999, 1009, "1001"):
            with self.assertRaises(ValueError):
                _projection(Path("."), n)


@unittest.skipUnless(os.getenv("NSFU_TEST_DATA"), "private media is optional")
class PrivateMedia(unittest.TestCase):
    def test_all_course_overlays_and_guest_coordinates(self):
        root = Path(os.environ["NSFU_TEST_DATA"]).resolve(strict=True)
        seen = set()
        with tempfile.TemporaryDirectory() as directory:
            header = Path(directory) / "radar.h"
            for track in TRACKS:
                with self.subTest(track=track):
                    page, clut = bake(root, track)
                    self.assertEqual((len(page), len(clut)), (65536, 512))
                    self.assertEqual(clut[:2], b"\0\0")
                    self.assertTrue(any(0 < p < 160 for p in page))
                    self.assertTrue(any(p >= 160 for p in page))
                    pixels = Image.frombytes("L", (256, 256), page)
                    self.assertTrue(pixels.crop((56, 240, 256, 256)).getbbox())
                    seen.add(pixels.crop((148, 0, 256, 108)).tobytes())
                    radar(root, track, header)
                    nodes, *_ = _projection(root, track)
                    rows = re.findall(r"\{(\d+),(\d+),(-?\d+),(-?\d+)\}", header.read_text())
                    self.assertEqual(len(nodes), len(rows))
                    for z, row in zip(nodes, rows):
                        x, y, dx, dy = map(int, row)
                        self.assertLess(abs(complex(x, y)-z), .71)
                        self.assertLess(abs(complex(x-54, y-54)), 43)
                        self.assertTrue(6 <= abs(complex(dx, dy)) <= 8)
            self.assertEqual(len(seen), len(TRACKS))


if __name__ == "__main__":
    unittest.main()
