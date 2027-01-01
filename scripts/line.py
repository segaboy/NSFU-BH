# SPDX-License-Identifier: Apache-2.0
"""Record a driven race or drift event on a private package, as button presses.

The race program is rebuilt from the package's own headers with a test driver
(src/line.h). Its buttons then replay on the untouched package. A fixed list
of presses would stop matching the track after every handling change. The
builders keep such a program of every course in the folder drivers.
"""
import argparse
from collections import Counter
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
FLIGHTS = 0x1802e8  # JOB->jumps in src/board.h: how often the player's car has left the road.
MARGIN, LEAD = 6, 51  # Quarter m/s above the planned corner speed, and 1/64 s of look-ahead.
# The test driver takes over at GO. Pro and Drift Attack are picked in the pause menu first.
CLUB = [(100, 1)]
PRO, ATTACK = ([(135, 64), (270, 0), (385, key), (520, 0), (670, 256), (790, 1)] for key in (128, 512))
ATTACK_S, TRACK_S = 64.5, 40  # From boot to the results of Drift Attack and of a lap of Drift Track 2.
DRIVES = dict(race=(CLUB, 62), drift=(ATTACK, ATTACK_S))  # What each build records of itself.
DRIVERS = "drivers"  # A race program with the test driver for every course, by its number.
JUMPS = DRIVERS+"/jumps.json"  # And where the cars fly there.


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


def driver_flags(margin=MARGIN, lead=LEAD):
    return ["-DNSFU_LINE", f"-DLINE_MARGIN={margin}", f"-DLINE_LEAD={lead}"]


def keep(package, programs):
    """Store race programs with the test driver. programs maps the number of a course to its program."""
    folder = Path(package)/DRIVERS
    folder.mkdir(exist_ok=True)
    for number, raw in programs.items():
        (folder/f"{number}.arm").write_bytes(raw)


def tell(package, courses):
    """Add courses to the list of jumps beside these programs. courses maps a number to what the converter says about the course. Each
    has the rows of course_jumps, the places that hills.py left out, and its steepest hill. Returns how many there are of the first two."""
    path = Path(package)/JUMPS
    path.parent.mkdir(exist_ok=True)
    told = json.loads(path.read_bytes()) if path.exists() else {}
    for number, meta in courses.items():
        told[str(number)] = dict(jumps=meta.get("jumps", []), left=meta.get("no_jumps", []), hill=meta.get("hill"))
    path.write_text(json.dumps(told, indent=2, sort_keys=True)+"\n", encoding="ascii")
    return dict(jumps=sum(len(meta.get("jumps", [])) for meta in courses.values()),
                left=dict(Counter(row["reason"] for meta in courses.values() for row in meta.get("no_jumps", []))))


def presses(keys):
    """Turn one button mask per frame into edges that each frame's read sees."""
    events = []
    for n, value in enumerate(keys):
        if not n or value != keys[n-1]:
            events.append((100+n*100/3-11, value))
    return events


def replay(events):
    """A list of milliseconds and button masks as a BootHush input file."""
    return dict(schema_version="boothush.input_replay.v1", events=[
        dict(time_ns=round(ms*1e6), device_id="board.play_controls", pin="buttons", value=value)
        for ms, value in events])


def play(package, manifest, sources, start, seconds, out, film=()):
    """Let the test driver play a manifest whose race program holds it.

    sources maps the image paths of the manifest to files on this PC. film has the options of BootHush for a film of the drive.
    """
    images = [dict(image, path=os.path.relpath(sources[image["path"]], out).replace(os.sep, "/"),
                   sha256=sha256(sources[image["path"]].read_bytes()).hexdigest())
              for image in manifest["images"]]
    dump(out/"images.json", dict(manifest, images=images))
    dump(out/"start.json", replay(start))
    names = machine.read(package/"diagnostics"/"events.json")["fields"]
    result = subprocess.run([
        package/machine.CLI, "--machine", "custom", "--board", package/"nsfu.bhm", "--strict-full",
        "--images", out/"images.json", "--input", out/"start.json", *(film or ["--check-stream"]),
        "--ticks", str(ceil(seconds*80_000_000)), "--until-us", str(round(seconds*1e6)),
        "--timeout-ms", str(ceil(seconds*10_000)),
        "--inspect-bank", f"3do.dram_2m:0x180000:{4*len(FIELDS)}",
        "--inspect-bank", f"3do.dram_2m:0x187000:{4*len(names)}",
        "--inspect-bank", f"3do.dram_2m:0x{FLIGHTS:x}:4",
        *[x for i in range(4) for x in ("--inspect-bank", f"3do.dram_2m:0x{LOG+4096*i:x}:4096")]],
        cwd=package, capture_output=True, timeout=seconds*10+10, creationflags=NO_WINDOW)
    require(result.returncode == 0, (result.stderr or result.stdout)[:300])
    bus, event, flights, *pages = [bytes.fromhex(x["bytes"]) for x in json.loads(result.stdout)["inspections"]]
    state = dict(zip(FIELDS, struct.unpack(f"<{len(FIELDS)}i", bus), strict=True))
    state["event"] = dict(zip(names, struct.unpack(f"<{len(names)}i", event), strict=True))
    state["flights"], = struct.unpack("<I", flights)
    frames = state["frame"]
    require(frames < FRAMES and not state["fault"], "test driver fault or log overflow")
    keys = struct.unpack(f"<{FRAMES}H", b"".join(pages))[:frames]
    # The log holds the menu presses too, so it replays from boot.
    return presses(keys), state


def record(package, root, out, seconds, margin=MARGIN, lead=LEAD, start=PRO):
    package = package.resolve(strict=True)
    plain = compile_race(package, root, out/"plain")
    require(plain == (package/"race.arm").read_bytes(),
            "this checkout does not build the package's race program")
    compile_race(package, root, out/"driver", driver_flags(margin, lead))
    manifest = machine.read(package/"nsfu.images.json")
    sources = {image["path"]: package/image["path"] for image in manifest["images"]}
    sources["race.arm"] = out/"driver"/"race.arm"
    return play(package, manifest, sources, start, seconds, out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("package", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--boothush", type=Path, default=machine.default_root())
    ap.add_argument("--event", choices=("club", "pro", "attack"), default="pro", help="attack is Drift Attack")
    ap.add_argument("--seconds", type=float, default=108)
    ap.add_argument("--margin", type=int, default=MARGIN, help="quarter m/s above the planned corner speed")
    ap.add_argument("--lead", type=int, default=LEAD, help="steering look-ahead in 1/64 s")
    args = ap.parse_args()
    args.output.mkdir(parents=True)
    events, state = record(args.package, args.boothush.resolve(), args.output.resolve(), args.seconds,
                           args.margin, args.lead, dict(club=CLUB, pro=PRO, attack=ATTACK)[args.event])
    dump(args.output/"presses.json", events)
    print({k: state[k] for k in ("phase", "place", "lap", "checkpoint", "hits", "collisions", "elapsed", "late", "distance", "speed")},
          len(events), "presses", state["event"]["score"], "points")
