# SPDX-License-Identifier: Apache-2.0
"""End-to-end v16/v17 road geometry transaction test using synthetic ARM code."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import tempfile
import sys
import unittest
import test_workers as harness

sys.path.insert(0, str(harness.ROOT / "scripts"))
import causal
BOARD = "idea0002-full-v17" if os.getenv("NSFU_ROAD_BOARD") == "17" else "idea0002-full-v16"
SOURCE = r"""
#include "workers.h"
#define OBS ((volatile unsigned char *)0x180000)
static Workers work;
__attribute__((section(".boot"),noreturn))
void boot(void) {
    for (unsigned i = 0; i < 6; ++i) {
        worker_sensors(i==1 ? 61 : 17, -100, 70, 20);
        crew_inputs(135, 1, 1, 2, 1, 0, 11);
        worker_road(i==1 ? -55 : 0, i==1 ? 55 : i==2 ? 32 : 0,
                    i==1 ? -120 : 0, i==2 ? 96 : i==1 ? 120 : 0);
        unsigned f = i == 3 ? workers_mute(&work) :
            workers_tick(&work, 132, 1, 1, 1, 1, 1, 1, !i || i==5);
        OBS[i*7] = f;
        OBS[i*7+1] = work.beam;
        OBS[i*7+2] = work.skyline_cut;
        OBS[i*7+3] = work.warning;
        OBS[i*7+4] = work.closing;
        OBS[i*7+5] = work.pace;
        OBS[i*7+6] = work.avoidance;
        if (f) break;
    }
    for (;;) __asm__ volatile ("swi 0" ::: "memory");
}
"""


@unittest.skipUnless(harness.EXE.is_file() and shutil.which("clang", path=harness.LLVM),
                     "requires a v16 BootHush and LLVM")
class Geometry(unittest.TestCase):
    def run_guest(self, hold=None):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"driver.c").write_text(SOURCE)
            flags = ["-DNSFU_"+flag for flag in ("CREW", "TWINS", "VECTOR", "GTE", "PACK")]
            harness.run([shutil.which("clang", path=harness.LLVM), *harness.CFLAGS, *flags,
                         "-I", harness.SRC, "-c", "driver.c"], tmp)
            harness.run([shutil.which("ld.lld", path=harness.LLVM), "-m", "armelf",
                         "-T", harness.SRC/"guest.ld", "--defsym=budget=65536",
                         "--oformat=binary", "-o", "driver.bin", "driver.o"], tmp)
            c = harness.contract(BOARD)
            manifest = dict(schema_version="boothush.guest_images.v1", board_id=BOARD,
                            board_lock_sha256=c["board_lock_sha256"], images=[dict(path="fleet.pvr")])
            harness.workers.add_workers(tmp, manifest, c, hold=hold, crew=True, gte=True)
            manifest["images"][0] = dict(target_id="3do.dram_2m", cpu_id="3do.cpu_arm60",
                path="driver.bin", entry_pc=0, init_sp=0x1ffff0,
                sha256=sha256((root/"driver.bin").read_bytes()).hexdigest())
            (root/"images.json").write_text(json.dumps(manifest))
            args = [harness.EXE, "--machine", "custom", "--board", harness.BOARDS/(BOARD+".lock.json"),
                    "--images", "images.json", "--until-us", "30000", "--ticks", "2000000",
                    "--timeout-ms", "10000", "--inspect-bank", "3do.dram_2m:0x180000:42",
                    "--inspect-bank", "genesis.work_ram_64k:0x700:148", "--evidence", "capture"]
            r = json.loads(harness.run(args, tmp))
            self.assertEqual(r["status"], "guest_time_limit", r.get("fault"))
            obs, box = [bytes.fromhex(x["bytes"]) for x in r["inspections"]]
            rows = [list(obs[i*7:i*7+7]) for i in range(6)]
            self.assertEqual([r[0] for r in rows], [0]*6, (rows, box))
            trace = (root / "capture" / "trace.jsonl").read_bytes().splitlines()
            events = [json.loads(line) for line in trace]
            for index, (job, role) in enumerate(causal.ROAD_PORTS.items(), 1):
                cpu = (causal.JOBS | causal.CREW)[job]
                port = "board.bridge_m68k_to_" + ("n64" if job == "warning" else "jaguar")
                calls = [e for e in events if e["device"] == port and
                         e["op"] in ("m68k_mbox_cmd", "worker_mbox_ack")]
                pairs, road = causal.decode_road(calls, cpu, role, box, rows[-1][index], hold==role)
                self.assertEqual(len(pairs), len(rows))
                self.assertEqual([e[1] for e in road], [r[index] for r in rows])
                for bad in (calls[2:], calls[4:] + calls[:4],
                            [calls[0], calls[1] | {"value": calls[1]["value"] ^ 8}, *calls[2:]]):
                    with self.assertRaises(ValueError):
                        causal.decode_road(bad, cpu, role, box, rows[-1][index], hold==role)
            return rows

    def test_visibility_lighting_and_traffic(self):
        rows = self.run_guest()
        self.assertEqual([r[1:3] for r in rows], [[7,0],[0,7],[5,2],[7,0],[7,0],[7,0]])
        self.assertEqual(rows[2][3:], [4,7,6,7])
        self.assertEqual(rows[3][3:], [4,7,0,7])  # 68000 pace mutes on pause
        self.assertEqual(rows[4][4], 6)
        self.assertEqual(rows[5][3:], [0]*4)
        for index, held in enumerate(("beam","skyline_cut"), 1):
            altered = self.run_guest(held)
            expected = [row[:] for row in rows]
            for row in expected:
                row[index] = 0
            self.assertEqual(altered, expected)
