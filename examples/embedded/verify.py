# SPDX-License-Identifier: Apache-2.0
"""Run the embedded sample with an original NSFU-BH training package."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class Embedded(unittest.TestCase):
    def drive(self, *args, code=0):
        result = subprocess.run([host, *args], capture_output=True, text=True,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                                timeout=30)
        self.assertEqual(result.returncode, code, result.stderr)
        if code:
            self.assertTrue(result.stderr)
            self.assertFalse(result.stdout)
        else:
            return json.loads(result.stdout)

    def test_inputs_and_outputs(self):
        self.assertTrue((fixture / "nsfu.bhm").is_file())
        expected = json.loads((fixture / "nsfu.images.json").read_bytes())["board_lock_sha256"]
        left = self.drive(fixture, "left")
        self.assertEqual(left, self.drive(fixture, "left", "4500", "--lock"))
        right = self.drive(fixture, "right")
        for state, keys in ((left, 5), (right, 9)):
            self.assertEqual(state["lock_sha256"], expected)
            self.assertEqual(state["guest_us"], 4500000)
            self.assertEqual(state["phase"], 2)
            self.assertEqual(state["keys"], keys)
            self.assertGreater(state["frames"], 120)
            self.assertGreater(state["samples"], 190000)
            self.assertGreater(state["speed_kmh"], 0)
            self.assertEqual(state["trace_dropped"], 0)
        self.assertLess(left["steer_q8"], 0)
        self.assertGreater(right["steer_q8"], 0)
        self.assertLess(left["lateral_q8"], right["lateral_q8"])
        self.assertNotEqual(left["last_rgb_fnv32"], right["last_rgb_fnv32"])
        self.assertNotEqual(left["pcm_word_fnv32"], right["pcm_word_fnv32"])
        print("left", left, "right", right)

    def test_rejections(self):
        self.drive(fixture, "drift", code=2)
        for bad in ("0", "999999", "4500abc"):
            self.drive(fixture, "straight", bad, code=2)
        with tempfile.TemporaryDirectory() as root:
            self.drive(root, code=1)
            (Path(root) / "nsfu.bhm").write_text("{}", encoding="ascii")
            self.drive(root, code=1)


if __name__ == "__main__":
    host, fixture = (Path(p).resolve(strict=True) for p in sys.argv[1:])
    unittest.main(argv=[sys.argv[0]])
