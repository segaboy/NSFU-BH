# SPDX-License-Identifier: Apache-2.0
"""Opt-in regression for the live ARM60 to Dreamcast TA vertex stream."""
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from replay import FIELDS, NO_WINDOW


def drive(package, controls, turn):
    events = [dict(device_id="board.play_controls", pin="buttons", time_ns=t, value=v)
              for t, v in ((122_000_000, 1), (3_950_000_000, 1 | turn))]
    controls.write_text(json.dumps(dict(schema_version="boothush.input_replay.v1", events=events)),
                        encoding="utf-8")
    # Frame 129 starts at 4366.7 ms and v19 holds it for 30 ms before it
    # publishes. Stop after that and before the next frame at 4400 ms.
    args = [package / "boothush.exe", "--machine", "custom", "--board", next(package.glob("*.lock.json")),
            "--images", "nsfu.images.json", "--input", controls, "--ticks", "360000000",
            "--until-us", "4398000", "--timeout-ms", "60000", "--check-stream",
            "--inspect-bank", "3do.dram_2m:0x180000:216",
            "--inspect-bank", "dreamcast.vram_8m:0x340000:3072"]
    result = subprocess.run(args, cwd=package, capture_output=True, timeout=70, creationflags=NO_WINDOW)
    if result.returncode:
        raise AssertionError(f"BootHush exited {result.returncode}: {result.stderr[:300]}")
    report = json.loads(result.stdout)
    state, stream = (bytes.fromhex(a["bytes"]) for a in report["inspections"])
    return report, dict(zip(FIELDS, struct.unpack("<54i", state), strict=True)), stream


@unittest.skipUnless(os.getenv("NSFU_TEST_V16"), "requires a local v16 package")
class TileAcceleratorDrive(unittest.TestCase):
    def test_steering_changes_projected_vertices_and_lighting(self):
        package = Path(os.environ["NSFU_TEST_V16"]).resolve(strict=True)
        with (package / "mesh.pvr").open("rb") as mesh:
            mesh.seek(0x200004)
            triangles, = struct.unpack("<I", mesh.read(4))
            mesh.seek(0x240000)
            seed = mesh.read(3072)

        # 96 vertices, each with a command, x, y, reciprocal z, UV bits and two shade words.
        def columns(data):
            self.assertEqual(len(data), 3072)
            return tuple(zip(*struct.iter_unpack("<Ifff8s8s", data)))

        commands, _, _, _, uv, _ = columns(seed)
        self.assertEqual(commands, (0xe0000000, 0xe0000000, 0xf0000000)*32)
        dynamic = []
        with tempfile.TemporaryDirectory() as tmp:
            for turn, sign in ((4, -1), (8, 1)):
                m, state, stream = drive(package, Path(tmp) / "turn.json", turn)
                self.assertEqual(m["status"], "guest_time_limit")
                self.assertEqual((state["fault"], state["phase"], state["keys"]), (0, 2, 1 | turn))
                self.assertGreater(sign * state["steer"], 0)
                frames = m["video"]["published_frames"]
                pvr = m["devices"]["dreamcast.pvr2_clx2"]
                self.assertEqual(pvr["frames"], frames)
                self.assertEqual(pvr["ta_renders"], frames)
                if (package/"fleet.pvr").exists():
                    self.assertGreater(pvr["ta_triangles"],triangles*frames)
                    self.assertGreater(pvr["ta_headers"],frames)
                else:
                    self.assertEqual(pvr["ta_triangles"], triangles * frames)
                self.assertEqual(pvr["ta_vertices"], pvr["ta_triangles"] * 3)
                for field in ("ta_tiles", "ta_pixels", "ta_texture_reads", "ta_visible_pixels", "ta_dma_words"):
                    self.assertGreater(pvr[field], 0, field)
                cmd, x, y, inv_z, tex, shade = columns(stream)
                self.assertEqual((cmd, tex), (commands, uv))
                self.assertTrue(all(0 <= a < 640 and 0 <= b < 480 and 0 < c < 1
                                    for a, b, c in zip(x, y, inv_z)))
                dynamic.append((x, y, inv_z, shade))

        for name, left, right in zip(("x", "y", "reciprocal depth", "shade"), *dynamic):
            self.assertNotEqual(left, right, name)


if __name__ == "__main__":
    unittest.main()
