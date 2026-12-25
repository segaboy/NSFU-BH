"""Original car-compiler fixtures and opt-in checks against local private media."""
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import unittest

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import car_art as art


def triangle(index=2, material=0, vertex=0., marker_bytes=80, uv=0.):
    """A single aligned indexed triangle plus one local attachment."""
    sub, raw = {}, bytearray()

    def add(tag, block, alignment=1):
        a = len(raw)
        raw.extend(bytes(-a % alignment) + block)
        sub[tag] = a, len(raw)

    add(0x134900, struct.pack("<52xI", 3), 16)
    add(0x134012, struct.pack("<II", 7, 0))
    add(0x134013, struct.pack("<II", art.PAINT, 0))
    verts = np.zeros(3, art.VERTEX)
    verts["p"] = [(vertex, 0, 0), (1, 0, 0), (0, 1, 0)]
    verts["uv"][1] = uv, -uv
    verts["n"][:, 2] = 1
    add(0x134b01, verts.tobytes(), 128)
    add(0x134b02, struct.pack("<12xI16xI24x", 3, material), 16)
    add(0x134b03, struct.pack("<3H", 0, 1, index), 16)
    add(0x13401a, (struct.pack("<I12x", 13) + np.eye(4, dtype="<f4").tobytes())[:marker_bytes], 16)
    return bytes(raw), sub


class CarArt(unittest.TestCase):
    def test_indexed_mesh(self):
        mesh = art._read_solid(*triangle())
        self.assertEqual(mesh.faces.tolist(), [[0, 1, 2, art.PAINT, 7]])
        np.testing.assert_array_equal(mesh.markers[13][0], np.eye(4))
        self.assertEqual(len(mesh.vertices), 3)
        # A texture that repeats very often is fine.
        self.assertEqual(art._read_solid(*triangle(uv=1000.)).vertices["uv"][1].tolist(), [1000, -1000])

    def test_reject_bad_resources(self):
        for fixture in (triangle(index=3), triangle(material=1), triangle(vertex=float("nan")),
                        triangle(marker_bytes=79), triangle(uv=float("nan")), triangle(uv=1e6)):
            with self.assertRaises(ValueError):
                art._read_solid(*fixture)
        with self.assertRaises(ValueError):
            art.bake(Path("."), "../RX7")
        with self.assertRaises(ValueError):
            art._solids(b"", {"BASE": "RX7_BASE_A"})
        with self.assertRaises(ValueError):
            art._wheel_mounts(b"", "RX7")
        with self.assertRaises(ValueError):
            art._ranges(np.array([0]), np.array([3000000]))

    def test_vdp1_words(self):
        pixels = np.array([[(255, 255, 255, 0), (255, 0, 0, 255), (0, 255, 0, 128),
                            (0, 0, 255, 255), (0, 0, 0, 255), (255, 255, 255, 255)]], np.uint8)
        words = struct.unpack("<6H", art._pack(Image.fromarray(pixels)))
        self.assertEqual(words, (0, 0x801f, 0x83e0, 0xfc00, 0x8000, 0xffff))

    def test_depth_and_cutout(self):
        # Two coincident projections at two distances. Transparent badge
        # texels must reveal the underlying surface in either draw order.
        vertices = np.zeros(6, art.VERTEX)
        screen = np.array([(1, 1, 1), (4, 1, 1), (1, 4, 1)])
        vertices["p"] = np.vstack((screen * 2, screen * 3))
        faces = np.array([[0, 1, 2, art.BADGE, 3], [3, 4, 5, art.PAINT, 4]])
        camera = art.Camera(0, np.eye(3), np.zeros(3))
        badge = np.zeros((1, 1, 4), np.uint8)
        for order in (faces, faces[::-1]):
            model = art.Model(vertices, order, None, None, {art.BADGE: badge}, [])
            for alpha, expect in ((0, art.PAINT), (255, art.BADGE)):
                badge[:, :, 3] = alpha
                pixels, material, *_ = art._visible(model, camera)
                self.assertGreater(len(pixels), 0)
                self.assertTrue(np.all(material == expect))

    def test_perspective_and_edge_ownership(self):
        screen = np.array([[0., 0., 1], [4., 0., 2], [0., 4., 4], [4., 4., 8]])
        faces = np.array([[0, 1, 2], [2, 1, 3]])
        pixels, which, bary, depth = art._fragments(screen, faces)
        self.assertEqual(len(np.unique(pixels)), (4*art.SAMPLES)**2)
        self.assertEqual(len(pixels), len(np.unique(pixels)))
        point = screen[faces[which]]
        xy = np.column_stack((pixels % (art.WIDTH*art.SAMPLES), pixels // (art.WIDTH*art.SAMPLES)))
        recovered = (point[:, :, :2] * (point[:, :, 2]*bary)[:, :, None]).sum(1)
        np.testing.assert_allclose(recovered*depth[:, None], (xy+.5)/art.SAMPLES)
        np.testing.assert_allclose(bary.sum(1), 1.)

    @unittest.skipUnless(os.environ.get("NSFU_TEST_DATA"), "requires private data")
    def test_private_garage(self):
        data = Path(os.environ["NSFU_TEST_DATA"])
        self.assertSetEqual(set(art.CARS), set(art.MANUFACTURER))
        hashes = set()
        for car in art.CARS:
            with self.subTest(car=car):
                model = art._assemble(data, car)
                self.assertGreater(len(model.faces), 5000)
                self.assertIn("PLATE", model.parts)
                self.assertIn("WHEEL", model.parts)
                self.assertEqual(len(model.lights), 2)
                self.assertIn(len(model.exhaust), (1, 2))
                camera = art._cameras(model)[5]
                image = art._render(model, camera)
                red = np.asarray(image, dtype=int)
                hot = (red[:, :, 0] > 150) & (red[:, :, 1] < 142)
                for x, y in camera.project(model.lights)[:, :2].astype(int):
                    self.assertTrue(hot[y-8:y+9, x-10:x+11].any())
                hashes.add(hashlib.sha256(art._pack(image)).digest())
        self.assertEqual(len(hashes), len(art.CARS))

    @unittest.skipUnless(os.environ.get("NSFU_TEST_DATA"), "requires private data")
    def test_private_views(self):
        data = Path(os.environ["NSFU_TEST_DATA"])
        cars = art.CARS if os.environ.get("NSFU_TEST_CARS_FULL") else ["RX7"]
        for car in cars:
            with self.subTest(car=car):
                raw, meta = art.bake(data, car)
                self.assertEqual(json.loads(json.dumps(meta)), meta)
                self.assertEqual(len(raw), 11*176*104*2)
                self.assertEqual([v["yaw"] for v in meta["views"]], list(range(-15, 16, 3)))
                words = np.frombuffer(raw, "<u2").reshape(11, 104, 176)
                self.assertTrue(np.all((words == 0) | (words >= 0x8000)))
                self.assertFalse(words[:, :, [0, -1]].any() or words[:, [0, -1], :].any())
                self.assertEqual(len({w.tobytes() for w in words}), 11)
                for frame, v in zip(words, meta["views"]):
                    self.assertLess(v["lights"][0][0], v["lights"][1][0])
                    self.assertGreater(np.count_nonzero(frame), 5000)
                    for x, y in v["lights"] + v["exhaust"]:
                        self.assertTrue(0 <= x < 176 and 0 <= y < 104)
                if car == "RX7":
                    self.assertIn("SPOILER", meta["parts"])
                    self.assertEqual(art.bake(data, car), (raw, meta))


if __name__ == "__main__":
    unittest.main()
