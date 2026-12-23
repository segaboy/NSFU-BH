# SPDX-License-Identifier: Apache-2.0
"""Synthetic PC texture archives and opt-in private reader checks."""
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from convert import CARS, TRACKS, aligned, solid_key
from nightscape import panorama
from textures import TextureIndex


def chunk(tag, payload):
    return struct.pack("<II", tag, len(payload)) + payload


def literals(data):
    # A JDLZ stream containing no back references.
    body = b"\0\0" + b"\0".join(data[i:i+8] for i in range(0, len(data), 8))
    return struct.pack("<4sIII", b"JDLZ", 0x1002, len(data), 16 + len(body)) + body


BLOCK = struct.pack("<HHI", 0xf800, 31, 0xe4e4e4e4)


def pack(fmt=b"DXT1", levels=(BLOCK,), palette=b"", compressed=False,
         name=b"TEST", empty=False, blend=0):
    """One 4 x 4 top mip. Compression and file-level JDLZ are independent."""
    key = solid_key(name)
    data = b"".join(levels)
    record = struct.pack("<12x24sI8x5IHH6xB7xB37x", name[:23], key, 0, len(data),
                         len(data), len(palette), len(levels[0]), 4, 4, len(levels), blend)
    header = chunk(0x33310001, struct.pack("<I28s64xI", 4, b"UNIT", 17))
    header += chunk(0x33310002, b"" if empty else struct.pack("<I4x", key))
    header += chunk(0x33310004, b"" if empty else record)
    header += chunk(0x33310005, b"" if empty else struct.pack("<20x4s8x", fmt))
    node = chunk(0x33320001, struct.pack("<12xI", 17))
    payload = b"" if empty else data + palette
    if compressed:
        payload = literals(payload)
        # Account for three container headers, the payload header and this map.
        base = aligned(len(header) + len(node) + 32 + 28, 128)
        header += chunk(0x33310003, struct.pack("<III8x", key, base, len(payload)))
    pad = bytes(-(len(header) + len(node) + 32) % 128)
    return chunk(0xb3300000, chunk(0xb3310000, header) +
                 chunk(0xb3320000, node + chunk(0x33320002, pad + payload)))


class TextureTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "data"
        self.root.mkdir()

    def index(self, *packs):
        files = []
        for i, raw in enumerate(packs):
            files.append(f"{i}.bin")
            (self.root / files[-1]).write_bytes(raw)
        return TextureIndex(self.root, files)

    def test_bc1_indices_and_subblock_mips(self):
        last = struct.pack("<HHI", 31, 0xf800, 3)
        index = self.index(pack(levels=(BLOCK, BLOCK, last)))
        self.assertEqual(index.names, ("TEST",))
        self.assertEqual(index.lookup("TEST").pack, "UNIT")
        im = index.require(solid_key(b"TEST"))
        self.assertEqual(im.size, (4, 4))
        self.assertEqual([im.getpixel((i, 0)) for i in range(4)],
                         [(255, 0, 0, 255), (0, 0, 255, 255),
                          (170, 0, 85, 255), (85, 0, 170, 255)])
        self.assertEqual(index.get("TEST", 1).size, (2, 2))
        self.assertEqual(index.require("TEST", 2).getpixel((0, 0))[3], 0)
        for mip in (-1, 3):
            with self.assertRaises(ValueError):
                index.get("TEST", mip)
        self.assertIsNone(index.get("MISSING"))
        with self.assertRaises(ValueError):
            index.require("MISSING")

    def test_bc2_and_bc3_alpha_and_compression(self):
        bc2 = pack(b"DXT3", (b"\x5a" * 8 + BLOCK,), compressed=True)
        bc3 = pack(b"DXT5", (b"\xff\0\1" + bytes(5) + BLOCK,), name=b"OTHER")
        index = self.index(bc2, literals(bc3))
        for name, alpha in (("TEST", [170, 85]), ("OTHER", [0, 255])):
            image = index.require(name)
            self.assertEqual([image.getpixel((i, 0))[3] for i in range(2)], alpha)

    def test_palette_and_bgra(self):
        pixel = bytes([11, 22, 33, 44])
        direct = pack(struct.pack("<I", 21), (pixel * 16,))
        palette = bytes(4) + pixel + bytes(1016)
        indexed = pack(struct.pack("<I", 41), (b"\1" * 16,), palette, compressed=True)
        for source in (direct, indexed):
            img = self.index(source).require("TEST")
            self.assertEqual(img.getpixel((1, 3)), (33, 22, 11, 44))

    def test_pictures_that_add_light(self):
        index = self.index(pack(name=b"WALL"), pack(name=b"FENCE", blend=1), pack(name=b"NEON", blend=2))
        self.assertEqual({name: index.lookup(name).adds_light for name in index.names},
                         {"WALL": False, "FENCE": False, "NEON": True})

    def test_truncated_names_first_source_and_empty_packs(self):
        prefix = b"ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        a = pack(name=prefix + b"A")
        b = pack(name=prefix + b"B")
        index = self.index(pack(empty=True), a, b, a)
        self.assertEqual(len(index.by_hash), 2)
        self.assertEqual(index.lookup(prefix[:23].decode()).key, solid_key(prefix + b"A"))
        self.assertEqual(index.lookup((prefix + b"B").decode()).key, solid_key(prefix + b"B"))

    def test_malformed_records(self):
        for tag, offset, value in ((0x33310002, 0, 999), (0x33310004, 48, 1),
                                   (0x33310004, 56, 100), (0x33310004, 68, 0),
                                   (0x33310004, 78, 33), (0x33310005, 20, 888),
                                   (0x33320001, 12, 999), (0x33310003, 4, 0),
                                   (0x33310003, 8, 4096)):
            raw = bytearray(pack(compressed=tag == 0x33310003))
            struct.pack_into("<I", raw, raw.index(struct.pack("<I", tag)) + 8 + offset, value)
            with self.subTest(tag=tag, offset=offset), self.assertRaises(ValueError):
                self.index(raw)
        with self.assertRaises(ValueError):
            self.index(pack()[:-1])

    def test_unsafe_path_and_invalid_track(self):
        (self.root.parent / "outer.bin").write_bytes(pack())
        with self.assertRaises(ValueError):
            TextureIndex(self.root, ["../outer.bin"])
        with self.assertRaises(ValueError):
            panorama(self.root, 1009)


@unittest.skipUnless(os.getenv("NSFU_TEST_DATA"), "private media is optional")
class PrivateMedia(unittest.TestCase):
    def test_real_packs(self):
        data = os.environ["NSFU_TEST_DATA"]
        sources = ["Global/GLOBALA.BUN", "Global/GLOBALB.BUN", "Global/INGAMEB.BUN",
                   "Global/HUDTEX.BIN", "FrontEnd/FrontB.lzc", "Languages/LanguageTextures.bin",
                   "Tracks/STREAML1RA.BUN", "Cars/TEXTURES.BIN"]
        index = TextureIndex(data, sources)
        for key in ("LICENSE_PLATE", "ARC_CITY_WINDOWSLIT", "RPM_DIAL", "FONT_IMPACT36",
                    "RDP_INTERSECTMIDTILE"):
            entry = index.lookup(key)
            self.assertIsNotNone(entry)
            self.assertEqual(index.require(entry.key).mode, "RGBA")
        self.assertEqual(index.require("RDP_INTERSECTMIDTILE", 3).size, (64, 64))
        for car in CARS:
            with self.subTest(car=car):
                index = TextureIndex(data, f"Cars/{car}/TEXTURES.BIN")
                self.assertTrue(index.by_hash)
                self.assertEqual(next(iter(index.by_hash.values())).image().mode, "RGBA")

    def test_panoramas(self):
        data = os.environ["NSFU_TEST_DATA"]
        reference = panorama(data)
        for track in TRACKS:
            with self.subTest(track=track):
                out = panorama(data, track)
                self.assertEqual(len(out), 1024 * 480 * 2)
                self.assertGreater(len(set(out[:1024 * 212 * 2])), 64)
                self.assertEqual(reference == out, track == 1001)


if __name__ == "__main__":
    unittest.main()
