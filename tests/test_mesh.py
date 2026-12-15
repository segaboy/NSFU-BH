"""Synthetic surface and coverage checks plus opt-in private mesh conversion."""
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import mesh
from mesh import art


def grid(count):
    """Regular grid of indexed, upward-facing triangles on a unit surface."""
    row, col = np.indices((count, count))
    xyz = np.column_stack((row.ravel(), col.ravel(), np.zeros(count**2)))/(count-1)
    base = (row*count + col)[:-1, :-1].ravel()[:, None]
    faces = np.vstack((base+[0, count, 1], base+[1, count, count+1]))
    normals = np.zeros((len(faces), 3, 3))
    normals[:, :, 2] = 1
    return mesh.Surface(xyz, faces, np.full(len(faces), art.PAINT), xyz[faces][:, :, :2], normals)


class Mesh(unittest.TestCase):
    def test_surface_reduction(self):
        reduced = mesh._simplify(grid(31))
        self.assertLessEqual(len(reduced.xyz), 700)
        self.assertLessEqual(len(reduced.faces), 1200)
        tri = reduced.xyz[reduced.faces]
        cross = mesh._cross(tri)
        np.testing.assert_allclose(cross.sum(0), [0, 0, 2])
        self.assertTrue(np.all(cross[:, 2] > 0))
        np.testing.assert_allclose(reduced.uv, tri[:, :, :2])
        shared, split = mesh._normals(reduced)
        self.assertTrue(np.all(shared[:, 2] == 1))
        self.assertTrue(np.all(split[:, :, 2] == 1))

    def test_hidden_and_cutout_surfaces(self):
        vertices = np.zeros(7, dtype=art.VERTEX)
        vertices["p"] = [(-1, -2, -1), (-1, 2, -1), (-1, -2, 2), (-1, 2, 2),
                         (1, -.1, .1), (1, .1, .1), (1, .1, .2)]
        faces = np.array([[0, 1, 2, art.PAINT, 0], [2, 1, 3, art.PAINT, 0],
                          [4, 5, 6, art.LAMP, 0]])
        model = art.Model(vertices, faces, None, None, {}, [])
        self.assertEqual(len(mesh._visible_faces(model)), 2)
        faces[:2, 3] = art.BADGE
        self.assertEqual(len(mesh._visible_faces(model)), 3)

    def test_atlas_coverage_and_channel_order(self):
        surface = grid(2)
        surface.mat[:] = art.BADGE
        surface.uv = .25 + surface.uv*.5
        badge = np.array([[[255, 0, 0, 255], [0, 0, 255, 255]],
                          [[0, 255, 0, 255], [255, 255, 255, 0]]], np.uint8)
        uv, atlas = mesh._atlas(surface, {art.PAINT: badge, art.BADGE: badge}, surface.normals)
        texels = np.frombuffer(atlas, "<u2").reshape(1024, 1024)
        self.assertEqual(len(atlas), 2097152)
        x, y = (uv*1024).astype(int).transpose(2, 0, 1)
        self.assertEqual(texels[y, x].tolist(), [[0xfc00, 0x801f, 0x83e0],
                                                 [0x83e0, 0x801f, 0]])
        self.assertTrue(np.all((uv > 0) & (uv < 1)))

    def test_reject_invalid_inputs(self):
        with self.assertRaises(ValueError):
            mesh.bake(Path("."), "../../XX")
        with self.assertRaises(ValueError):
            mesh._project(np.zeros((8, 3)), 0, 2.8)
        with self.assertRaises(ValueError):
            mesh._layout(grid(65))
        bad = grid(2)
        bad.xyz[:] = 0
        with self.assertRaises(ValueError):
            mesh._compact(bad)

    @unittest.skipUnless(os.environ.get("NSFU_TEST_DATA"), "requires private data")
    def test_private_meshes(self):
        data = Path(os.environ["NSFU_TEST_DATA"])
        cars = art.CARS if os.environ.get("NSFU_TEST_CARS_FULL") else ["RX7"]
        seen = set()
        for car in cars:
            with self.subTest(car=car):
                xyz, faces, uv, atlas, metadata = mesh.bake(data, car)
                count, size = len(xyz), len(faces)
                self.assertTrue(450 <= count <= 700 and 650 <= size <= 1200)
                self.assertTrue(size < metadata["visible_faces"] <= metadata["source_faces"])
                self.assertEqual(metadata["vertices"], count)
                self.assertEqual(metadata["faces"], size)
                self.assertEqual(uv.shape, (size, 3, 2))
                self.assertTrue(np.all((uv > 0) & (uv < 1)))
                self.assertEqual(xyz.shape, (count, 3))
                self.assertTrue(np.all(np.abs(xyz) < 4))
                np.testing.assert_array_equal(np.unique(faces), np.arange(count))
                self.assertTrue(np.all(mesh._length(mesh._cross(xyz[faces])) > 1.e-9))
                self.assertEqual(json.loads(json.dumps(metadata, allow_nan=False)), metadata)
                for k, shape in (("normals", (count, 3)), ("corner_normals", (size, 3, 3))):
                    normals = np.asarray(metadata[k])
                    self.assertEqual(normals.shape, shape)
                    np.testing.assert_allclose(mesh._length(normals), 1.)
                self.assertEqual(len(metadata["materials"]), size)
                self.assertSetEqual(set(metadata["materials"]), set(mesh.MATERIALS))
                self.assertEqual(np.shape(metadata["lights"]), (2, 3))
                self.assertIn(np.shape(metadata["exhaust"]), ((1, 3), (2, 3)))
                self.assertTrue(-.4 < metadata["ground_z"] < 0)
                self.assertEqual(len(atlas), 2097152)
                self.assertEqual(metadata["format"], "ARGB1555")
                texels = np.frombuffer(atlas, "<u2")
                self.assertTrue(np.all((texels == 0) | (texels >= 0x8000)))
                self.assertGreater(np.count_nonzero(texels), 100000)
                seen.add(hashlib.sha256(atlas).digest())
                if car == "RX7":
                    second = mesh.bake(data, car)
                    for first, other in zip((xyz, faces, uv), second[:3]):
                        np.testing.assert_array_equal(first, other)
                    self.assertEqual((atlas, metadata), second[3:])
        self.assertEqual(len(seen), len(cars))


if __name__ == "__main__":
    unittest.main()
