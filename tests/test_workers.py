# SPDX-License-Identifier: Apache-2.0
"""Synthetic bus regression. Use scripts/causal.py to check participation in the game."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))
import workers
import crew

BH = Path(os.environ.get("BOOTHUSH_ROOT") or os.environ.get("NSFU_BOOTHUSH")
          or ROOT.parent / "boothush").resolve()
BOARDS = BH / "boards"
NATIVE, CLI = ("windows", "boothush.exe") if os.name == "nt" else ("linux", "boothush")
BUILDS = [BH / "bin" / CLI, BH / "out/package/bin" / CLI, BH / "out/boothush-native-win64/bin" / CLI,
          *[BH / "out" / d / CLI for d in (NATIVE, "guest", "arm")]]
EXE = Path(os.environ.get("NSFU_EXE") or next((p for p in BUILDS if p.is_file()), BUILDS[0])).resolve()
LLVM = os.environ.get("BOOTHUSH_ARM_LLVM_BIN") or os.environ.get("PATH")
V10 = "idea0002-full-v10"
V11 = "idea0002-full-v11"
V12 = "idea0002-full-v12"
V13 = "idea0002-full-v13"
V14 = "idea0002-full-v14"
CFLAGS = ["--target=arm-none-eabi", "-march=armv4", "-marm", "-O2", "-ffreestanding",
          "-fno-builtin", "-fomit-frame-pointer", "-fno-unwind-tables",
          "-std=c11", "-Wall", "-Wextra", "-Werror"]
DRIVER = r"""
#include "workers.h"
#define OBS ((volatile unsigned char *)0x180000)
static Workers work;
__attribute__((section(".boot"),noreturn))
void boot(void) {
    for (unsigned i = 0; i < 15; ++i) {
#ifdef NSFU_BOUNDARIES
        worker_sensors(7, 0, i < 4 ? 63 : i < 6 ? 64 : i < 8 ? 191 : 192, 20);
        work.rpm = i < 4 ? 22 : 16;
#else
        worker_sensors(i==1 ? 13 : 7, -100, 70, 20);
#endif
#ifdef NSFU_CREW
        crew_inputs(135, 1, 1, 2, 1, 0, 11);
#endif
        unsigned f = i == 13 ? workers_mute(&work) :
            workers_tick(&work, 132, 1, 1, 1, 1, 1, 1, !i || i == 14);
        OBS[i*8] = f;
        OBS[i*8+1] = work.gear;
        OBS[i*8+2] = work.rpm;
        OBS[i*8+3] = work.boost;
        OBS[i*8+4] = work.shake;
        OBS[i*8+5] = work.rival;
        OBS[i*8+6] = work.lights;
        OBS[i*8+7] = work.skid;
        OBS[120+i*6] = work.flame;
        OBS[121+i*6] = work.warning;
        OBS[122+i*6] = work.turn;
        OBS[123+i*6] = work.gate;
        OBS[124+i*6] = work.shift;
        OBS[125+i*6] = work.slip;
#ifdef NSFU_TWINS
        OBS[223+i*3] = work.gate_pulse;
        OBS[224+i*3] = work.urgency;
        OBS[225+i*3] = work.corner_light;
#endif
#ifdef NSFU_VECTOR
        OBS[268+i*2] = work.closing;
        OBS[269+i*2] = work.avoidance;
#endif
#ifdef NSFU_CREW
        if (i == 12) {
            OBS[210] = work.damage;
            OBS[211] = work.pace;
            OBS[212] = work.lane;
            OBS[213] = work.street;
            OBS[214] = work.launch;
            OBS[215] = work.wake;
            OBS[216] = work.backup;
            OBS[217] = work.rescue;
            OBS[218] = work.marker;
            OBS[219] = work.danger;
            OBS[220] = work.wind;
            OBS[221] = work.delta;
            OBS[222] = work.heat;
        }
#endif
        if (f) break;
    }
    for (;;) __asm__ volatile ("swi 0" ::: "memory");
}
"""


def run(cmd, cwd):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=20,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if p.returncode:
        raise AssertionError((p.stderr + p.stdout)[:1500])
    return p.stdout


def contract(version=V10):
    return json.loads((BOARDS / (version + ".generated.json")).read_bytes())


@unittest.skipUnless((BOARDS / (V10 + ".generated.json")).is_file(), "requires historical source boards")
class Generation(unittest.TestCase):
    def test_bad_board_and_gear_bands(self):
        with tempfile.TemporaryDirectory() as tmp:
            for shifts in [[20, 15], [1, 2], [18, 20], [400], [2.5]]:
                with self.assertRaises(ValueError):
                    workers.add_workers(tmp, dict(images=[]), contract(), shifts=shifts)
            c = contract()
            c["guest_abi"]["arm60_timer_us"] += 4
            with self.assertRaises(ValueError):
                workers.add_workers(tmp, dict(images=[]), c)

    def test_images(self):
        with tempfile.TemporaryDirectory() as tmp:
            m = dict(images=[])
            workers.add_workers(tmp, m, contract())
            self.assertEqual(len(m["images"]), len(workers.JOBS) + 1)
            for im in m["images"]:
                data = (Path(tmp) / im["path"]).read_bytes()
                self.assertEqual(sha256(data).hexdigest(), im["sha256"])

    @unittest.skipUnless((BOARDS / (V14 + ".generated.json")).is_file(), "v14 unavailable")
    def test_v14_preserves_worker_images(self):
        images = []
        for board in (V13, V14):
            with tempfile.TemporaryDirectory() as tmp:
                manifest = dict(images=[])
                workers.add_workers(tmp, manifest, contract(board), crew=True, gte=True, audio=True)
                images.append(manifest["images"])
        self.assertEqual(images[0], images[1])

    def test_nested_routes(self):
        with tempfile.TemporaryDirectory() as tmp:
            m = dict(images=[])
            workers.add_workers(tmp, m, contract(V13), crew=True, gte=True)
            by_id = {im.get("cpu_id"): im for im in m["images"]}
            for machine in ("saturn", "sega32x"):
                first = by_id[machine + ".cpu_sh2_master"]
                second = by_id[machine + ".cpu_sh2_slave"]
                self.assertEqual(first["target_id"], second["target_id"])
                self.assertLess((Path(tmp) / first["path"]).stat().st_size, second["offset"])
                self.assertEqual(second["offset"], 0x10000)
                self.assertEqual(second["entry_pc"], 0x06000000)
                self.assertLess(second["offset"] + (Path(tmp) / second["path"]).stat().st_size,
                                0x1ff00)
            for cpu in ("jaguar.tom_gpu", "n64.rsp"):
                self.assertLess((Path(tmp) / by_id[cpu]["path"]).stat().st_size, 0xf00)
        with tempfile.TemporaryDirectory() as tmp:
            c = contract(V12)
            c["guest_abi"]["sh2_secondary_offset"] = 0
            with self.assertRaisesRegex(ValueError, "shared RAM layout"):
                workers.add_workers(tmp, dict(images=[]), c)
            with self.assertRaises(ValueError):
                workers.add_workers(tmp, dict(images=[]), contract(V11), gte=True)
            with self.assertRaises(ValueError):
                workers.add_workers(tmp, dict(images=[]), contract(V13))


@unittest.skipUnless((BOARDS / (V10 + ".generated.json")).is_file() and EXE.is_file() and all(shutil.which(i, path=LLVM) for i in ("clang", "ld.lld")),
                     "set NSFU_EXE and BOOTHUSH_ARM_LLVM_BIN for ARM board regression")
class Board(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.arm = cls.compile()
        cls.crew_arm = cls.compile("-DNSFU_CREW=1")
        cls.twins_arm = cls.compile("-DNSFU_TWINS=1", "-DNSFU_GTE=1")
        cls.vector_arm = cls.compile("-DNSFU_TWINS=1", "-DNSFU_GTE=1",
                                     "-DNSFU_CREW=1", "-DNSFU_VECTOR=1")

    @staticmethod
    def compile(*flags):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "driver.c").write_text(DRIVER)
            run([shutil.which("clang", path=LLVM), *CFLAGS, *flags, "-I", SRC, "-c", "driver.c"], tmp)
            run([shutil.which("ld.lld", path=LLVM), "-m", "armelf", "-T", SRC / "guest.ld",
                 "--defsym=budget=65536", "--oformat=binary", "-o", "driver.bin", "driver.o"], tmp)
            return (Path(tmp) / "driver.bin").read_bytes()

    def probe(self, hold=None, missing=None, corrupt=False, version=V10, extra=False, poll=None,
              idle_sender=False, arm_image=None):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            c = contract(version)
            m = dict(schema_version="boothush.guest_images.v1", board_id=version,
                     board_lock_sha256=c["board_lock_sha256"], images=[])
            workers.add_workers(tmp, m, c, hold=hold, shifts=[54, 94, 150, 205],
                                crew=extra or version in (V13, V14), gte=version in (V12, V13, V14))
            if idle_sender:
                # The bridge here has no crew. This ROM publishes once and
                # keeps reading READY while its first byte awaits an ACK.
                rom = crew.wind(False)
                (root / "wind.bin").write_bytes(rom)
                m["images"].append(dict(target_id="atari2600.boot_rom_4k", path="wind.bin",
                                        sha256=sha256(rom).hexdigest()))
            if poll is not None:
                target, cycles = poll
                im = next(im for im in m["images"] if im["path"] == target + ".bin")
                im["poll_wait_cycles"] = cycles
            if missing:
                m["images"] = [im for im in m["images"] if im["path"] != missing + ".bin"]
            if corrupt:
                # Change the gear reset response to 31, outside the wire limits.
                im = next(im for im in m["images"] if im["path"] == "gear.bin")
                data = bytearray((root / im["path"]).read_bytes())
                pos = data.index(bytes.fromhex("a90085d2a20186d0"))
                data[pos + 5] = 31
                im["sha256"] = sha256(data).hexdigest()
                (root / im["path"]).write_bytes(data)
            arm = arm_image or {V12: self.twins_arm, V13: self.vector_arm, V14: self.vector_arm}.get(
                version, self.crew_arm if extra else self.arm)
            (root / "driver.bin").write_bytes(arm)
            m["images"].append(dict(target_id="3do.dram_2m", cpu_id="3do.cpu_arm60",
                                    path="driver.bin", entry_pc=0, init_sp=0x1ffff0,
                                    sha256=sha256(arm).hexdigest()))
            (root / "images.json").write_text(json.dumps(m))
            r = json.loads(run([EXE, "--machine", "custom", "--board", BOARDS / (version+".lock.json"),
                                "--images", "images.json", "--until-us", "30000", "--ticks", "2000000",
                                "--timeout-ms", "10000", "--inspect-bank", "3do.dram_2m:0x180000:298",
                                "--inspect-bank", "genesis.work_ram_64k:0x700:80",
                                "--evidence", "capture"], tmp))
            self.assertEqual(r["status"], "guest_time_limit", r.get("fault"))
            self.assertEqual(r["trace"]["dropped"], 0)
            obs, box = [bytes.fromhex(x["bytes"]) for x in r["inspections"]]
            r["crew"] = list(obs[210:223])
            r["twins"] = [list(obs[223+i*3:226+i*3]) for i in range(15)]
            r["vector"] = [list(obs[268+i*2:270+i*2]) for i in range(15)]
            return [list(obs[i*8:i*8+8]+obs[120+6*i:126+6*i]) for i in range(15)], box, r

    def test_roundtrip(self):
        rows, box, r = self.probe()
        self.assertEqual(rows[0], [0, 1, 0, 30]+[0]*10)
        self.assertEqual(rows[14], rows[0])
        self.assertEqual(rows[13], rows[12])
        for i in range(1, 13):
            self.assertEqual(rows[i], [0, 3, 4*i, 30-i, 7, i//4, 5, min(i, 7),
                                       7, 5, 9, 4, (i-1)//2, min(i, 7)])
        self.assertEqual(list(box[:3]), [15, 15, 0])
        self.assertGreater(r["audio"]["mix"]["peak"], 0)
        self.assertEqual(r["audio"]["mix"]["clipped"], 0)
        for j, job in enumerate(workers.JOBS):
            m = r["devices"]["board.bridge_m68k_to_" + job.link]
            self.assertEqual((m["host_writes"], m["dev_writes"]), (15, 15))
            self.assertEqual((box[48+j], box[64+j]), (15, 15))
            self.assertGreater(r["masters"][job.cpu]["instructions"], 0)
            if job.sound:
                self.assertGreater(r["audio"]["stems"][job.sound]["peak"], 0)

    def test_stale_and_invalid(self):
        for name, code in (("rival", 5), ("bridge", 17), ("shift", 15)):
            rows, _, _ = self.probe(missing=name)
            self.assertEqual(rows[0], [code] + [0]*13)
        rows, _, _ = self.probe(corrupt=True)
        self.assertEqual(rows[0], [21] + [0]*13)

    @unittest.skipUnless((BOARDS / (V11 + ".lock.json")).is_file(), "v11 unavailable")
    def test_v11_same_firmware(self):
        a, x, old = self.probe(idle_sender=True)
        b, y, new = self.probe(version=V11, idle_sender=True)
        self.assertEqual((a, x), (b, y))
        self.assertEqual(old["audio"]["mix"]["wav_sha256"], new["audio"]["mix"]["wav_sha256"])
        for j in workers.JOBS:
            self.assertEqual(old["masters"][j.cpu], new["masters"][j.cpu])
        self.assertEqual(old["masters"]["atari2600.cpu_6507"], new["masters"]["atari2600.cpu_6507"])
        latch = "board.bridge_2600_to_m68k"
        self.assertEqual(old["devices"][latch], new["devices"][latch])
        self.assertEqual(new["devices"][latch]["writes_from_2600"], 1)
        self.assertEqual(new["devices"][latch]["acks_by_m68k"], 0)

    def test_hold(self):
        for i, job in enumerate(workers.JOBS):
            rows, _, r = self.probe(hold=job.name)
            self.assertEqual(rows[12][0], 0)
            if job.sound:
                self.assertEqual(r["audio"]["stems"][job.sound]["peak"], 0)
            elif i < 7:
                self.assertEqual(rows[12][1+i], job.reset)
            else:
                self.assertEqual(rows[12][i-2], job.reset)
        rows, _, r = self.probe(hold="bridge")
        self.assertEqual(rows[12][2], 48)
        self.assertEqual(r["audio"]["stems"]["genesis.psg_sn76489"]["peak"], 0)

    def test_v11_latches_and_crew(self):
        rows, box, r = self.probe(version=V11, extra=True)
        self.assertEqual(box[:3], bytes([15, 15, 0]))
        expected = [15, 6, 2, 4, 1, 2, 1, 4, 2, 3, r["crew"][10], 2, 7]
        self.assertLessEqual(r["crew"][10], 7)
        self.assertEqual(r["crew"], expected)
        waiting, _, r2 = self.probe(version=V11, extra=True, poll=("wake", 512))
        self.assertEqual(waiting, rows)
        self.assertEqual(r2["crew"][:10], expected[:10])
        master = r2["masters"]["snes.addon_superfx"]
        self.assertGreater(master["repeated_polls"], 0)
        self.assertEqual(master["poll_delay_cycles"], master["repeated_polls"] * 512)
        self.assertLess(master["instructions"], r["masters"]["snes.addon_superfx"]["instructions"])
        for slot, job in enumerate(crew.JOBS):
            self.assertGreater(r["masters"][job.cpu]["instructions"], 0)
            mutated, _, result = self.probe(version=V11, extra=True, hold=job.name)
            self.assertEqual(mutated, rows)
            self.assertEqual(result["crew"][slot], 0)

    def test_invalid_waits(self):
        for version, name, cycles in ((V11, "boost", 0), (V11, "boost", 4097),
                                      (V11, "turn", 128), (V10, "shake", 128)):
            with self.assertRaisesRegex(AssertionError, "poll_wait_cycles"):
                self.probe(version=version, poll=(name, cycles))

    def test_v12_secondary(self):
        rows, box, r = self.probe(version=V12)
        self.assertEqual(box[:3], bytes([15, 15, 0]))
        self.assertEqual(rows, self.probe()[0])
        expected = [[0,0,0]] + [[i & 7, 7 if i > 1 else 0, 3] for i in range(1,13)]
        expected += [expected[-1], [0,0,0]]
        self.assertEqual(r["twins"], expected)
        for cpu in ("saturn.cpu_sh2_slave", "sega32x.cpu_sh2_slave"):
            self.assertGreater(r["masters"][cpu]["instructions"], 0)
        self.assertEqual(r["devices"]["ps1.gte_cop2"]["commands"], 12)
        for slot, name in enumerate(workers.EXTRA_HOLD):
            muted, _, altered = self.probe(version=V12, hold=name)
            self.assertEqual(rows, muted)
            self.assertEqual(altered["twins"], [[0 if k==slot else v for k,v in enumerate(row)]
                                                for row in expected])
            self.assertEqual(altered["devices"]["ps1.gte_cop2"]["commands"], 12)
        muted, _, altered = self.probe(version=V12, hold="turn")
        self.assertEqual(altered["twins"], expected)
        self.assertEqual(muted[12][10], 0)

    def test_v12_edges_and_stale(self):
        arm = self.compile("-DNSFU_TWINS=1", "-DNSFU_GTE=1", "-DNSFU_BOUNDARIES=1")
        rows, _, r = self.probe(version=V12, arm_image=arm)
        self.assertEqual([row[0] for row in rows], [0]*15)
        self.assertEqual([row[11] for row in rows], [0,5,5,5,4,4,1,1] + [0]*7)
        self.assertEqual([row[0] for row in r["twins"]], [0,2,4,6,7,0,1,2] + [0]*7)
        self.assertEqual([row[1] for row in r["twins"]], [0,7,6,5,4,3,2,1] + [0]*7)
        for image, fault in (("gate_pulse", 14), ("urgency", 15)):
            stalled, _, _ = self.probe(version=V12, missing=image)
            self.assertEqual(stalled[0][0], fault)

    @unittest.skipUnless((BOARDS / (V14 + ".lock.json")).is_file(), "v14 unavailable")
    def test_v14_worker_signals(self):
        rows, box, old = self.probe(version=V13)
        next_rows, next_box, new = self.probe(version=V14)
        self.assertEqual((rows, box), (next_rows, next_box))
        for key in ("crew", "twins", "vector"):
            self.assertEqual(old[key], new[key])

    def test_v13_signals(self):
        rows, box, r = self.probe(version=V13)
        self.assertEqual(box[:3], bytes([15, 15, 0]))
        self.assertEqual(rows, self.probe()[0])
        expected = [[0,0],[0,7]] + [[max(0, 9-i), 7] for i in range(2,14)] + [[0,0]]
        self.assertEqual(r["vector"], expected)
        self.assertEqual(r["crew"][1], 6)
        for slot, name in enumerate(workers.VECTOR_HOLD):
            muted, _, altered = self.probe(version=V13, hold=name)
            self.assertEqual(rows, muted)
            self.assertEqual(altered["crew"][1], 6)
            self.assertEqual(altered["vector"], [[0 if k==slot else v for k,v in enumerate(row)]
                                                 for row in expected])
        for name in ("warning", "pace"):
            muted, _, altered = self.probe(version=V13, hold=name)
            self.assertEqual(altered["vector"], expected)
            self.assertEqual(muted[12][9] if name == "warning" else altered["crew"][1], 0)


if __name__ == "__main__":
    unittest.main()
