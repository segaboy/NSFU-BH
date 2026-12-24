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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
from convert import TRACKS, solid_key
from instruments import LCD, _font, _pack, _projection, _radar, _track_name, bake, radar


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
        self.assertEqual(words[page[4]], 0x0421)
        self.assertEqual(words[page[5]], 0x8000)

    def test_dark_words_survive_every_ink(self):
        """The outline of a letter must not become black, for black shows what is behind the picture."""
        inks = [int(value, 16) for value in re.findall(r"H_(?:COOL|WHITE|GOLD|HOT|GREEN)=(0x[0-9a-f]{6})",
                                                       "".join((ROOT/"src"/name).read_text("utf-8") for name in ("instruments.h", "drag_hud.h")))]
        self.assertEqual(len(inks), 5)
        dark = [(0, 0, 0), (0, 0, 16), (8, 0, 0), (0, 24, 0), (0, 32, 32), (12, 12, 20)]
        tex = Image.new("RGBA", (len(dark), 1))
        tex.putdata([(*rgb, 255) for rgb in dark])
        page, clut = _pack(tex)
        for index in page:
            word, = struct.unpack_from("<H", clut, 2*index)
            levels = [word >> shift & 31 for shift in (0, 5, 10)]
            for ink in inks:
                self.assertTrue(any(level*(ink >> shift & 255) >> 7 for level, shift in zip(levels, (16, 8, 0))), (levels, hex(ink)))

    def test_a_strip_without_a_map(self):
        """The PC game has a map of each circuit, but only of one drag strip."""
        class Maps:
            def __init__(self, image=None):
                self.image = image

            def get(self, name):
                return self.image

            def require(self, name):
                if not self.image:
                    raise ValueError(f"missing texture {name}")
                return self.image

        route = [complex(54, 20+4*i) for i in range(17)]
        plain = _radar(Maps(), route, 64, 2202, 16)
        drawn = _radar(Maps(Image.new("RGBA", (256, 256), (120, 90, 60, 255))), route, 64, 2202, 16)
        self.assertEqual(plain.size, (108, 108))
        self.assertEqual(plain.getpixel((40, 60)), (9, 28, 43, 255))
        self.assertEqual(drawn.getpixel((40, 60)), (120, 90, 60, 255))
        for picture in (plain, drawn):
            self.assertGreater(min(picture.getpixel((54, 60))), 200)  # On the route.
        with self.assertRaisesRegex(ValueError, "missing texture TRACK1001_MAP"):
            _radar(Maps(), route, 64, 1001, None)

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
