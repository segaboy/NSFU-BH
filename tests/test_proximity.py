# SPDX-License-Identifier: Apache-2.0
"""Verify a real brake-turn sample across the two guest memory buses."""
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import unittest


@unittest.skipUnless(os.getenv("NSFU_TEST_PACK") or os.getenv("NSFU_PROXIMITY_TRACE"),
                     "requires a four-car package or a captured dual-bank inspection")
class Proximity(unittest.TestCase):
    def test_relative_warning(self):
        if os.getenv("NSFU_PROXIMITY_TRACE"):
            report = json.loads(Path(os.environ["NSFU_PROXIMITY_TRACE"]).read_bytes())
        else:
            pkg = Path(os.environ["NSFU_TEST_PACK"]).resolve(strict=True)
            cmd = [pkg / "boothush.exe", "--machine", "custom", "--board",
                   "idea0002-full-v16.lock.json", "--images", "nsfu.images.json",
                   "--input", "drive.json", "--ticks", "560000000", "--until-us", "6659000",
                   "--timeout-ms", "90000", "--check-stream",
                   "--inspect-bank", "genesis.work_ram_64k:0x780:16",
                   "--inspect-bank", "3do.dram_2m:0x180000:552"]
            report = json.loads(subprocess.check_output(cmd, cwd=pkg, timeout=100,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)))
        self.assertEqual(report["status"], "guest_time_limit")
        for unit in ("genesis.addon_svp", "snes.addon_cx4",
                     "snes.addon_dsp1", "snes.addon_spc7110"):
            self.assertGreater(report["devices"][unit]["ops_executed"], 0, unit)
        mailbox, race = [bytes.fromhex(row["bytes"]) for row in report["inspections"]]
        angle, x, z, closing, side, forward, distance, eta = struct.unpack(">8h", mailbox)
        self.assertGreater(angle, 0)
        self.assertGreater(closing, 1)
        theta = math.tau * angle / 65536
        c, s = [round(f(theta) * 32767) >> 3 for f in (math.cos, math.sin)]
        self.assertEqual(side, (x*c - z*s) >> 12)
        self.assertEqual(forward, (x*s + z*c) >> 12)
        self.assertEqual(distance, round(math.hypot(side, forward)))
        self.assertEqual(eta, distance // closing)
        words = struct.unpack("<138i", race)
        self.assertEqual(words[133:137], (side, forward, distance, eta))
        self.assertGreater(words[137], 0)
        self.assertLess(distance, 12*64)
        self.assertLess(eta, 16)
