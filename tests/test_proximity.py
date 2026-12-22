# SPDX-License-Identifier: Apache-2.0
"""Verify the warning about close cars across the two guest memory buses."""
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import nsfu_machine as machine
from replay import NO_WINDOW

# Every half second of the opening scramble. When a gap closes depends on the
# handling and on the rivals, so no single moment stays the right one.
MOMENTS_US = range(5_000_000, 9_000_001, 500_000)


def stop(pkg, moment):
    size = 632 if (pkg / "diagnostics" / "metro.json").is_file() else 552
    cmd = [pkg / machine.CLI, "--machine", "custom", "--board",
           next(pkg.glob("*.lock.json")), "--images", "nsfu.images.json",
           "--input", "drive.json", "--ticks", str(85*moment), "--until-us", str(moment),
           "--timeout-ms", "120000", "--check-stream",
           "--inspect-bank", "genesis.work_ram_64k:0x780:16",
           "--inspect-bank", f"3do.dram_2m:0x180000:{size}"]
    return json.loads(subprocess.check_output(cmd, cwd=pkg, timeout=130, creationflags=NO_WINDOW))


@unittest.skipUnless(os.getenv("NSFU_TEST_PACK") or os.getenv("NSFU_PROXIMITY_TRACE"),
                     "requires a four-car package or a captured dual-bank inspection")
class Proximity(unittest.TestCase):
    def test_relative_warning(self):
        if os.getenv("NSFU_PROXIMITY_TRACE"):
            reports = [json.loads(Path(os.environ["NSFU_PROXIMITY_TRACE"]).read_bytes())]
        else:
            pkg = Path(os.environ["NSFU_TEST_PACK"]).resolve(strict=True)
            with ThreadPoolExecutor(4) as pool:
                reports = list(pool.map(lambda moment: stop(pkg, moment), MOMENTS_US))
        turned = urgent = 0
        for report in reports:
            with self.subTest(stopped_ns=report["stop_boundary_ns"]):
                angle, closing, distance, eta, alerts = self.sample(report)
                turned += angle != 0
                urgent += closing > 1 and distance < 12*64 and eta < 16 and alerts > 0
        self.assertTrue(turned, "the car never turned")
        self.assertTrue(urgent, "no gap closed fast enough for a red warning")

    def sample(self, report):
        """Check one answer of the workers against the same sums in Python."""
        self.assertEqual(report["status"], "guest_time_limit")
        for unit in ("genesis.addon_svp", "snes.addon_cx4",
                     "snes.addon_dsp1", "snes.addon_spc7110"):
            self.assertGreater(report["devices"][unit]["ops_executed"], 0, unit)
        mailbox, race = [bytes.fromhex(row["bytes"]) for row in report["inspections"]]
        angle, x, z, closing, side, forward, distance, eta = struct.unpack(">8h", mailbox)
        self.assertGreater(closing, 0)
        theta = math.tau * angle / 65536
        c, s = [round(f(theta) * 32767) >> 3 for f in (math.cos, math.sin)]
        self.assertEqual(side, (x*c - z*s) >> 12)
        self.assertEqual(forward, (x*s + z*c) >> 12)
        self.assertEqual(distance, round(math.hypot(side, forward)))
        self.assertEqual(eta, distance // closing)
        self.assertIn(len(race), (552, 632))
        words = struct.unpack("<5i", race[-20:])
        self.assertEqual(words[:4], (side, forward, distance, eta))
        return angle, closing, distance, eta, words[4]
