"""Public, synthetic-only media tests. No installation, disc or network needed."""

import hashlib
import io
import json
import lzma
from contextlib import redirect_stdout
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import import_media as media


def chunk(tag, data=b""):
    return struct.pack("<II", tag, len(data)) + data


def tiny_install(root):
    route = chunk(0x34149, bytes(40))
    route += b"".join(chunk(tag, bytes(32)) for tag in range(0x34130, 0x34135))
    for path, data in {
        "Cars/RX7/GEOMETRY.BIN": chunk(0x80134010, chunk(0x134011, b"test")),
        "Cars/RX7/TEXTURES.BIN": chunk(0xB3300000, chunk(0x33310001, bytes(8))),
        "Tracks/TRACKB1001.lzc": route,
        "Tracks/TEX1001TRACK.BIN": chunk(0xB3300000, chunk(0x33310001, bytes(8))),
        "Tracks/STREAML1RA.BUN": chunk(0x80034100, chunk(0x34101, bytes(8))),
        "Tracks/STREAML1RA_1001.BUN": b"",
        "Global/GLOBALB.BUN": chunk(0x34600, bytes(8) + b"RX7".ljust(0xC90, b"\0")),
        "Cars/ignore.exe": b"ignore",
    }.items():
        target = root / path
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_bytes(data)


def lzma_member(payload):
    options = dict(id=lzma.FILTER_LZMA1, dict_size=65536, lc=3, lp=0, pb=2)
    return struct.pack("<BI", 0x5D, 65536) + lzma.compress(
        payload, format=lzma.FORMAT_RAW, filters=[options])


def crc_block(payload):
    return struct.pack("<I", zlib.crc32(payload)) + payload


def header(payload):
    packed = lzma_member(payload)
    blocks = b"".join(crc_block(packed[i:i + 4096]) for i in range(0, len(packed), 4096))
    return crc_block(struct.pack("<IB", len(blocks), 1)) + blocks


def iso_image():
    img = bytearray(24 * 2048)
    pvd = 16 * 2048
    img[pvd:pvd + 7] = b"\x01CD001\x01"
    records = bytearray()
    for index, name in enumerate(media.STAGE):
        row = bytearray(33 + len(name))
        row[0], row[32] = len(row), len(name)
        row[33:] = name.encode("ascii")
        struct.pack_into("<I", row, 2, 21 + index)
        struct.pack_into("<I", row, 10, 64)
        records.extend(row)
    struct.pack_into("<I", img, pvd + 158, 20)
    struct.pack_into("<I", img, pvd + 166, len(records))
    img[20 * 2048:20 * 2048 + len(records)] = records
    return img


class MediaTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_iso_extents_and_unknown_media(self):
        img = iso_image()
        files = media.iso_root(io.BytesIO(img), len(img))
        self.assertEqual(files["SETUP-2.BIN"], (23 * 2048, 64))
        with self.assertRaisesRegex(ValueError, "extent"):
            media.iso_root(io.BytesIO(img), 23 * 2048)
        img[20 * 2048] = 0
        with self.assertRaisesRegex(ValueError, "record"):
            media.iso_root(io.BytesIO(img), len(img))
        bad = self.root / "other.iso"
        bad.write_bytes(img)
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            media.stage_iso(bad, self.root)
        self.assertFalse((self.root / "installer").exists())

    def test_lzma_slices(self):
        payload = bytes(range(256)) * 512
        packed = lzma_member(payload)
        for n, data in enumerate((b"zlb\x1a" + packed[:64], packed[64:]), 1):
            path = self.root / f"SETUP-{n}.BIN"
            path.write_bytes(b"idska32\x1a" + struct.pack("<I", len(data) + 12) + data)
        blocks = media.compressed_blocks(self.root, 0, 1, 12, len(packed))
        self.assertEqual(b"".join(media.lz_blocks(blocks, len(payload))), payload)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            list(media.compressed_blocks(self.root, 0, 1, 12, len(packed) + 1))

    def test_header_crc_and_limits(self):
        payload = bytes(1000)
        packed = lzma_member(payload)
        rows = crc_block(packed)
        header = crc_block(struct.pack("<IB", len(rows), 1)) + rows
        self.assertEqual(media.header_block(io.BytesIO(header)), payload)
        with self.assertRaisesRegex(ValueError, "CRC"):
            media.header_block(io.BytesIO(header[:-1] + bytes([header[-1] ^ 1])))
        with self.assertRaisesRegex(ValueError, "declared size"):
            list(media.lz_blocks([packed], 999))
        with self.assertRaisesRegex(ValueError, "dictionary"):
            list(media.lz_blocks([b"\x5d" + bytes(4)], 1024))
        with self.assertRaisesRegex(ValueError, "trailing"):
            list(media.lz_blocks([packed + b"x"], len(payload)))

    def test_installer_member_filter_and_repair(self):
        # The supported directory has 543 location records. Build a wholly original
        # fixture with a single selected file and 542 ignored application entries.
        dest = self.root / "installer"
        dest.mkdir()
        data = chunk(0x80134010, chunk(0x134011, b"example"))
        packed = lzma_member(data)
        meta = bytearray(b"synthetic")
        table = bytearray()
        for i in range(543):
            name = "Cars\\TEST\\GEOMETRY.BIN" if i == 2 else f"ignored{i}.exe"
            path = ("{app}\\" + name).encode("utf-16-le")
            meta.extend(struct.pack("<I", len(path)) + path + bytes(52) + struct.pack("<I", i) + bytes(23))
            table.extend(media.LOCATION.pack(0, 0, 12, 0, len(data), len(packed),
                                             hashlib.sha1(data).digest(), 0, 0, 0, 0x80))
        version = b"Inno Setup Setup Data (5.5.7) (u)".ljust(64, b"\0")
        (dest / "SETUP.EXE").write_bytes(bytes(0x1DA00) + version + header(meta) + header(table))
        (dest / "SETUP-1.BIN").write_bytes(
            b"idska32\x1a" + struct.pack("<I", len(packed) + 16) + b"zlb\x1a" + packed)
        with redirect_stdout(io.StringIO()):
            directory = media.extract(self.root)
            target = directory / "Cars/TEST/GEOMETRY.BIN"
            self.assertEqual(target.read_bytes(), data)
            self.assertEqual([p for p in directory.rglob("*") if p.is_file()], [target])
            target.write_bytes(bytes(len(data)))
            media.extract(self.root)
            self.assertEqual(target.read_bytes(), data)
            (target.parent / "extra.bin").write_bytes(data)
            with self.assertRaisesRegex(ValueError, "unexpected assets"):
                media.extract(self.root)

    def test_no_cache_escape(self):
        for raw in ("Cars/../steal.bin", r"Cars\CON.bin", "Cars/./a.bin", "Cars/x:ads.bin",
                    "Cars//a.bin", "Cars/abc./a.bin", "Cars/NUL.bin", r"Cars\C:\f.bin"):
            with self.subTest(path=raw), self.assertRaises(ValueError):
                media.asset_path(raw)
        for raw in ("/absolute.bin", "Cars/test.exe", "other/file.bin", "Global/a.dll"):
            self.assertIsNone(media.asset_path(raw))
        with self.assertRaises(ValueError):
            media.output(self.root, Path("..", "outside"))
        (self.root / ".git").mkdir()
        with self.assertRaisesRegex(ValueError, "outside Git"):
            media.private_root(self.root / "nested")

    def test_atomic_repair(self):
        path = self.root / "cached.bin"
        content = b"test"
        expected = hashlib.sha256(content).hexdigest()
        path.write_bytes(b"old!")
        with self.assertRaisesRegex(ValueError, "failed sha256"):
            media.write_verified(path, [b"junk"], 4, "sha256", expected)
        self.assertEqual(path.read_bytes(), b"old!")
        self.assertEqual(list(self.root.iterdir()), [path])
        self.assertTrue(media.write_verified(path, [content], 4, "sha256", expected))
        self.assertFalse(media.write_verified(path, [], 4, "sha256", expected))

    def test_stream_banks(self):
        bank = b"SCHl\x0c\0\0\0testSCDl\x0c\0\0\0waveSCEl\x08\0\0\0"
        self.assertEqual(media.count_streams(bank + bytes(16) + bank), 2)
        for bad in (bank[:-1], bank[:-8], bank[12:], bank + b"x", bytes(10)):
            with self.assertRaises(ValueError):
                media.count_streams(bad)

    def test_directory_override_and_inventory(self):
        source = self.root / "game"
        cache = self.root / "cache"
        tiny_install(source)
        before = sorted(source.rglob("*"))
        with redirect_stdout(io.StringIO()):
            media.main(["--data-dir", str(source), "--cache", str(cache)])
        self.assertEqual(before, sorted(source.rglob("*")))
        report = json.loads((cache / "directory-inventory.json").read_text())
        self.assertEqual(report["geometry_folders"], ["RX7"])
        self.assertEqual(report["routes"], ["1001"])
        self.assertEqual(report["files"]["Tracks/TRACKB1001.lzc"]["collision_polygons"], 1)
        self.assertEqual(report["files"]["Global/GLOBALB.BUN"]["rx7_records"], 1)
        self.assertTrue(report["files"]["Tracks/STREAML1RA_1001.BUN"]["placeholder"])
        self.assertNotIn("Cars/ignore.exe", report["files"])
        self.assertIn("movies", report["missing_categories"])
        self.assertNotIn("iso_sha256", report["source"])

    def test_partial_or_corrupt_directory(self):
        tiny_install(self.root)
        target = self.root / "Tracks" / "TRACKB1001.lzc"
        target.write_bytes(chunk(0x34149, bytes(40)))
        with self.assertRaisesRegex(ValueError, "missing collision"):
            media.inventory(self.root)
        target.write_bytes(b"JDLZ")
        with self.assertRaisesRegex(ValueError, "JDLZ"):
            media.inventory(self.root)
        target.unlink()
        with self.assertRaisesRegex(ValueError, "trackb1001"):
            media.inventory(self.root)


if __name__ == "__main__":
    unittest.main()
