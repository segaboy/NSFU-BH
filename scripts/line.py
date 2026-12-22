# SPDX-License-Identifier: Apache-2.0
"""Record a driven Pro race on a private package, as button presses.

The race program is rebuilt from the package's own headers with a test driver
(src/line.h). Its buttons then replay on the untouched package. A fixed list
of presses would stop matching the track after every handling change.
"""
import argparse
from hashlib import sha256
import json
from math import ceil
import os
from pathlib import Path
import shutil
import struct
import subprocess

if __package__:
    from . import garage, nsfu_machine as machine
    from .replay import FIELDS, NO_WINDOW, dump, require
else:
    import garage
    import nsfu_machine as machine
    from replay import FIELDS, NO_WINDOW, dump, require

SRC = Path(__file__).resolve().parents[1]/"src"
LOG, FRAMES = 0x190000, 8192
MARGIN, LEAD = 6, 51  # Quarter m/s above the rivals' corner speed, and 1/64 s of look-ahead.
# Pause, pick Pro, restart, throttle. The test driver takes over at GO.
START = [(135, 64), (270, 0), (385, 128), (520, 0), (670, 256), (790, 1)]


def compile_race(package, root, out, extra=()):
    """Compile race.c exactly as build.py did for this data package."""
    headers = package/"diagnostics"
    manifest = machine.read(package/"nsfu.images.json")
    abi = machine.contract(root, manifest["board_id"])["guest_abi"]
    flags = garage.board_flags(abi, True)+["-DNSFU_PACK"]
    if (headers/"records.json").is_file():
        flags.append("-DNSFU_RECORDS=1")
    search = os.environ.get("BOOTHUSH_ARM_LLVM_BIN") or os.environ["PATH"]
    clang, linker = (shutil.which(tool, path=search) for tool in ("clang", "ld.lld"))
    require(clang and linker, "set BOOTHUSH_ARM_LLVM_BIN to LLVM-MinGW's bin directory")
    out.mkdir(parents=True)
    for cmd in ([clang, "--target=arm-none-eabi", "-march=armv4", "-marm", "-O2", "-std=c11",
                 "-fomit-frame-pointer", "-ffreestanding", "-fno-builtin", "-fno-unwind-tables",
                 "-Wall", "-Wextra", "-Werror", "-I", headers, *flags, "-include", headers/"car.h", *extra,
                 "-c", SRC/"race.c", "-o", "race.o"],
                [linker, "-m", "armelf", "-T", SRC/"guest.ld", f"--defsym=budget={0x180000}",
                 "--oformat=binary", "-o", "race.arm", "race.o"]):
        subprocess.run(cmd, cwd=out, check=True, timeout=60, creationflags=NO_WINDOW)
    return (out/"race.arm").read_bytes()


def presses(keys):
    """Turn one button mask per frame into edges that each frame's read sees."""
    events = []
    for n, value in enumerate(keys):
        if not n or value != keys[n-1]:
            events.append((100+n*100/3-11, value))
    return events


def record(package, root, out, seconds, margin=MARGIN, lead=LEAD):
    package = package.resolve(strict=True)
    plain = compile_race(package, root, out/"plain")
    require(plain == (package/"race.arm").read_bytes(),
            "this checkout does not build the package's race program")
    raw = compile_race(package, root, out/"driver",
                       ["-DNSFU_LINE", f"-DLINE_MARGIN={margin}", f"-DLINE_LEAD={lead}"])
    manifest = machine.read(package/"nsfu.images.json")
    for image in manifest["images"]:
        source = package/image["path"]
        if image["path"] == "race.arm":
            source, image["sha256"] = out/"driver"/"race.arm", sha256(raw).hexdigest()
        image["path"] = os.path.relpath(source, out).replace(os.sep, "/")
    dump(out/"images.json", manifest)
    dump(out/"start.json", dict(schema_version="boothush.input_replay.v1", events=[
        dict(time_ns=round(ms*1e6), device_id="board.play_controls", pin="buttons", value=value)
        for ms, value in START]))
    result = subprocess.run([
        package/machine.CLI, "--machine", "custom", "--board", package/"nsfu.bhm", "--strict-full",
        "--images", out/"images.json", "--input", out/"start.json", "--check-stream",
        "--ticks", str(ceil(seconds*80_000_000)), "--until-us", str(round(seconds*1e6)),
        "--timeout-ms", str(ceil(seconds*10_000)),
        "--inspect-bank", f"3do.dram_2m:0x180000:{4*len(FIELDS)}",
        *[x for i in range(4) for x in ("--inspect-bank", f"3do.dram_2m:0x{LOG+4096*i:x}:4096")]],
        cwd=package, capture_output=True, timeout=seconds*10+10, creationflags=NO_WINDOW)
    require(result.returncode == 0, (result.stderr or result.stdout)[:300])
    bus, *pages = [bytes.fromhex(x["bytes"]) for x in json.loads(result.stdout)["inspections"]]
    state = dict(zip(FIELDS, struct.unpack_from(f"<{len(FIELDS)}i", bus), strict=True))
    frames = state["frame"]
    require(frames < FRAMES and not state["fault"], "test driver fault or log overflow")
    keys = struct.unpack(f"<{FRAMES}H", b"".join(pages))[:frames]
    # The log holds the menu presses too, so it replays from boot.
    return presses(keys), state


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("package", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--boothush", type=Path, default=machine.default_root())
    ap.add_argument("--seconds", type=float, default=108)
    ap.add_argument("--margin", type=int, default=MARGIN, help="quarter m/s above the rivals' corner speed")
    ap.add_argument("--lead", type=int, default=LEAD, help="steering look-ahead in 1/64 s")
    args = ap.parse_args()
    args.output.mkdir(parents=True)
    events, state = record(args.package, args.boothush.resolve(), args.output.resolve(), args.seconds,
                           args.margin, args.lead)
    dump(args.output/"presses.json", events)
    print({k: state[k] for k in ("phase", "place", "lap", "checkpoint", "hits", "collisions", "elapsed", "late", "distance", "speed")},
          len(events), "presses")
