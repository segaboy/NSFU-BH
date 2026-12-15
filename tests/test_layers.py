# SPDX-License-Identifier: Apache-2.0
"""Synthetic tests of independent v15 and v16 display interventions."""
from hashlib import sha256
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import layers


class LayerTests(unittest.TestCase):
    def test_mesh_retains_vertices_and_commands(self):
        vertices = b"geometry" * 32768
        stream = b"commands" * 64
        raw = b"\x55\xaa" * (1024 * 1024) + vertices + stream
        masked = layers.blank("mesh.pvr", raw, 16)
        self.assertEqual(masked, bytes(2097152) + vertices + stream)
        with self.assertRaises(ValueError):
            layers.blank("mesh.pvr", raw[:2097151], 16)
        with self.assertRaises(ValueError):
            layers.blank("mesh.pvr", masked, 16)

    def test_lamp_mask_avoids_padding_and_other_effects(self):
        raw = bytes(range(256)) * 2048
        masked = layers.blank("car.vram", raw, 16)
        self.assertEqual(masked[:0x64000], raw[:0x64000])
        for off in (0x64000, 0x65000):
            self.assertEqual(masked[off:off+2304], bytes(2304))
            self.assertEqual(masked[off+2304:off+4096], raw[off+2304:off+4096])
        self.assertEqual(masked[0x66000:], raw[0x66000:])
        with self.assertRaises(ValueError):
            layers.blank("car.vram", raw[:-1], 16)

    def test_legacy_body_only(self):
        raw = b"\x66" * 524288
        stop = 4096 + 11*176*104*2
        expected = raw[:4096] + bytes(stop - 4096) + raw[stop:]
        self.assertEqual(layers.blank("car.vram", raw), expected)
        self.assertEqual(layers.blank("car.vram", raw, 15), expected)

    def test_pixel_leaks(self):
        for name in ("mesh.pvr", "car.vram"):
            layers.check_bounds(name, 16, [125, 205, 515, 460])
            for bounds in ((124, 256, 390, 355), (182, 204, 350, 380),
                           (186, 244, 516, 390), (144, 238, 444, 461)):
                with self.assertRaises(ValueError):
                    layers.check_bounds(name, 16, bounds)
        with self.assertRaises(ValueError):
            layers.check_bounds("car.vram", 15, [125, 205, 515, 460])
        layers.check_bounds("car.vram", 15, [221, 260, 418, 429])

    def test_capture_distinguishes_two_images_in_one_bank(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "drive.json").write_text("{}", encoding="ascii")
            frames = root / "movie" / "frames"
            frames.mkdir(parents=True)
            pic = frames / "frame_0001.ppm"
            pic.write_bytes(b"P6\n1 1\n255\n\x11\x22\x33")
            segments = [dict(target_id="dreamcast.vram_8m", offset=offset,
                             sha256=sha256(str(offset).encode()).hexdigest())
                        for offset in (0, 0x100000)]
            capture = dict(lock_sha256=layers.V16_HASH, input_sha256=layers.sha(root / "drive.json"),
                           guest_image_segments=[row.copy() for row in segments],
                           devices={"dreamcast.pvr2_clx2": dict(ta_triangles=2, ta_texture_reads=1),
                                    "saturn.vdp1": dict(sprites=1, texture_reads=1)},
                           video=dict(samples=[dict(file=pic.name, sha256=layers.sha(pic),
                                                    publication=4)]))
            manifest = root / "movie" / "run_manifest.json"
            layers.dump(manifest, capture)
            result = layers.check_capture(root, root, {"images": segments, "board_lock_sha256":layers.V16_HASH})
            self.assertEqual(result["publication"], 4)
            # A bank-only comparison could accidentally accept stale sky bytes.
            capture["guest_image_segments"][0]["sha256"] = segments[1]["sha256"]
            layers.dump(manifest, capture)
            with self.assertRaises(ValueError):
                layers.check_capture(root, root, {"images": segments, "board_lock_sha256":layers.V16_HASH})


if __name__ == "__main__":
    unittest.main()
