# SPDX-License-Identifier: Apache-2.0
"""Opt-in check of the ARM60's actual suspension and brake slide on Market Street."""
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

# Milliseconds and button masks. Accelerate and boost, brake into the first
# right-hand bend for half a second, hold the slide on the power, catch it
# with the opposite key and drive out.
ENTRY = [(122, 1), (5189, 129), (6389, 10)]
EXIT = [(6889, 9), (7189, 5), (7489, 1)]
MOTION = "drift roll heave slip_angle camera_x camera_y camera_z body_yaw".split()
PEAKS = "drift_ticks peak_slip peak_roll peak_pitch peak_heave".split()


def sample(package, events, end_ms):
    # 0.7 contains one traffic list. 0.8 adds two after the mask.
    count = 6 if (package/"diagnostics"/"metro.json").is_file() else 4
    motion = 74 + count*8 + 4
    peaks = motion + len(MOTION) + 2*count + 2
    length = peaks + len(PEAKS)
    with tempfile.TemporaryDirectory() as tmp:
        controls = Path(tmp) / "slide.json"
        controls.write_text(json.dumps(dict(schema_version="boothush.input_replay.v1",
            events=[dict(device_id="board.play_controls", pin="buttons",
                         time_ns=ms*1_000_000, value=buttons) for ms, buttons in events])),
            encoding="utf-8")
        args = [package / "boothush.exe", "--machine", "custom",
                "--board", next(package.glob("*.lock.json")), "--images", "nsfu.images.json",
                "--input", controls, "--ticks", str(80_000*end_ms), "--until-us", str(1000*end_ms),
                "--timeout-ms", "100000", "--coalesce-polls", "--check-stream",
                "--inspect-bank", f"3do.dram_2m:0x180000:{4*length}"]
        run = subprocess.run(args, cwd=package, capture_output=True,
                             creationflags=NO_WINDOW, timeout=110)
    if run.returncode:
        raise AssertionError(f"BootHush exited {run.returncode}: {run.stderr[:300]}")
    report = json.loads(run.stdout)
    words = struct.unpack(f"<{length}i", bytes.fromhex(report["inspections"][0]["bytes"]))
    state = dict(zip(FIELDS, words[:len(FIELDS)], strict=True))
    state.update(zip(MOTION, words[motion:motion+len(MOTION)], strict=True))
    state.update(zip(PEAKS, words[peaks:], strict=True))
    return report, state


@unittest.skipUnless(os.getenv("NSFU_TEST_PACK"), "requires the four-car RX7 package")
class GuestHandling(unittest.TestCase):
    def test_brake_slide_and_exit(self):
        package = Path(os.environ["NSFU_TEST_PACK"]).resolve(strict=True)
        first, entry = sample(package, ENTRY, 6889)
        second, leave = sample(package, ENTRY+EXIT, 9000)
        for report, state in ((first, entry), (second, leave)):
            self.assertEqual(report["status"], "guest_time_limit")
            self.assertEqual((state["phase"], state["fault"], state["late"]), (2, 0, 0))
            self.assertGreater(report["devices"]["dreamcast.pvr2_clx2"]["ta_visible_pixels"], 0)
            for name, ceiling in (("peak_slip", 6144), ("peak_roll", 768),
                                  ("peak_pitch", 768), ("peak_heave", 48)):
                self.assertGreater(state[name], 0, name)
                self.assertLessEqual(state[name], ceiling, name)
        self.assertEqual(entry["keys"], 10)
        self.assertGreater(entry["drift"], 64)
        self.assertGreater(entry["slip_angle"], 6*256)
        self.assertGreater(entry["body_yaw"], 6*256)
        self.assertLess(entry["pitch"], 0)
        self.assertLess(entry["roll"], 0)
        self.assertGreater(entry["drift_ticks"], 0)
        self.assertEqual(leave["keys"], 1)
        self.assertEqual(leave["drift"], 0)
        self.assertLess(abs(leave["slip_angle"]), 3*256)
        self.assertLess(abs(leave["body_yaw"]), abs(entry["body_yaw"]))
        self.assertGreater(leave["drift_ticks"], entry["drift_ticks"])
        self.assertGreater(leave["distance"], entry["distance"])
        self.assertNotEqual(leave["camera_x"], entry["camera_x"])


if __name__ == "__main__":
    unittest.main()
