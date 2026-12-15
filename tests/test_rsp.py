"""Exercise the actual VR4300/RSP firmware pair without a display or retail data."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"src"))
import rsp
import workers


def check_pulse(normal, held):
    """Compare two private 11.3 s v13 fixture captures at a known closing event."""
    runs = []
    frames = []
    for path, sent in ((normal, 7), (held, 0)):
        d = json.loads((path/"run_manifest.json").read_bytes())
        if (d["status"] != "guest_time_limit" or d["stop_boundary_ns"] != 11_300_000_000
                or d["devices"][rsp.RSP]["status"] != 3):
            raise ValueError("need a completed 11.3 s v13 replay with RSP halted on BREAK")
        probe = {(i["bank_id"], i["offset"]): bytes.fromhex(i["bytes"]) for i in d["inspections"]}
        request, reply, intensity, gap = probe[rsp.DMEM, 0xf00]
        value, echo = probe["n64.rdram_4m", 0x200]
        if (echo != request or intensity != 7 or gap != (request & 63)
                or reply != ((request & 192) | (sent << 3)) or (value >> 3) != sent):
            raise ValueError("unexpected VR4300/RSP pulse")
        runs.append((d["input_sha256"], d["lock_sha256"], d["devices"][rsp.RSP],
                     d["video"]["published_frames"], request, value & 7))
        magic, dimensions, maximum, raw = (path/"frame.ppm").read_bytes().split(b"\n", 3)
        if (magic, dimensions, maximum, len(raw)) != (b"P6", b"640 480", b"255", 640*480*3):
            raise ValueError("expected a 640x480 PPM")
        frames.append(raw)
    if runs[0] != runs[1]:
        raise ValueError("replays disagree on input, lock, RSP execution, frames or range lamp")
    a, b = frames
    changed = {i//3 for i in range(0, len(a), 3) if a[i:i+3] != b[i:i+3]}
    expected = {y*640+x for y in range(342, 348) for x in range(22, 106)}
    if changed != expected:
        raise ValueError(f"expected only the 84 by 6 closing pulse, got {len(changed)} changed pixels")
    print(f"{runs[0][2]['starts']} releases, {len(changed)} pulse pixels, no other frame changes")


class TestRsp(unittest.TestCase):
    def test_image(self):
        self.assertLessEqual(len(rsp.image()), 4096)
        self.assertEqual(len(rsp.image()) % 4, 0)
        self.assertEqual(len(rsp.image(True)), len(rsp.image()))
        self.assertEqual(sum(i != j for i, j in zip(rsp.image(True), rsp.image())), 1)
        self.assertEqual(rsp.emit(True), rsp.emit(False))

    def test_processor_pair(self):
        bh = Path(os.environ.get("BOOTHUSH_ROOT") or os.environ.get("NSFU_BOOTHUSH")
                  or ROOT.parent / "boothush").resolve()
        if not (bh/"src/board_rsp.h").is_file():
            self.skipTest("set BOOTHUSH_ROOT to a BootHush source tree with v13 support")
        cxx = shutil.which("clang++", path=os.environ.get("BOOTHUSH_ARM_LLVM_BIN")) or shutil.which("c++")
        if not cxx:
            self.skipTest("set BOOTHUSH_ARM_LLVM_BIN for the RSP processor pair")
        lock = json.loads((bh/"boards/idea0002-full-v13.lock.json").read_bytes())
        maps = {(m["master_id"], m["target_id"]): m for m in lock["address_maps"]}
        port = maps[rsp.CPU, "board.bridge_m68k_to_n64"]["base"]
        job = next(j for j in workers.JOBS if j.cpu == rsp.CPU)
        source = f"constexpr uint32_t port = {port};\n"
        for hold in (False, True):
            payloads = []
            def emit(name, data, target, **kwargs):
                self.assertEqual(target, rsp.IMEM)
                self.assertEqual(kwargs, dict(cpu_id=rsp.RSP, entry_pc=0))
                payloads.append(data)
            rsp.install(maps, emit, "closing" if hold else None)
            self.assertEqual(payloads, [rsp.image(hold)])
            cpu = workers._mips(job, port, False, vector=True, hold_rsp=hold)
            for name, data in (("cpu", cpu), ("rsp", payloads[0])):
                values = ",".join(map(str, data))
                source += f"constexpr uint8_t {name}{int(hold)}[] = {{{values}}};\n"
        maps[rsp.CPU, rsp.RSP]["base"] += 4
        with self.assertRaises(ValueError):
            rsp.install(maps, emit, None)
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp)/"jobs.h").write_text(source, encoding="ascii")
            exe = Path(tmp) / ("pair.exe" if os.name == "nt" else "pair")
            link_flags = ["-static"] if os.name == "nt" else []
            subprocess.run([cxx, "-std=c++20", "-O2", "-Wall", "-Wextra", "-Werror",
                            "-I", tmp, "-I", bh/"src", ROOT/"tests/rsp.cpp", "-o", exe, *link_flags],
                           check=True, cwd=tmp, timeout=60)
            subprocess.run([exe], cwd=tmp, check=True, timeout=15)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--check-pulse"]:
        check_pulse(*map(Path, sys.argv[2:]))
    else:
        unittest.main()
