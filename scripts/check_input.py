# SPDX-License-Identifier: Apache-2.0
"""Check that short button taps reach a live race, and time the first changed picture.

Works on the synthetic training fixture and on private packages. Every run is
headless with scheduled switches. No controller or desktop input is read.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from statistics import mean
import struct
import subprocess
from tempfile import TemporaryDirectory

if __package__:
    from . import nsfu_machine as machine
    from .replay import FIELDS, NO_WINDOW, require, dump
else:
    import nsfu_machine as machine
    from replay import FIELDS, NO_WINDOW, require, dump

# Frames start every 1/30 s from 100 ms. Before 0.14 only the even frames read
# the controls, 66.7 ms apart. 4.1 s is one of those reads, 1.3 s after GO.
READ_MS = 4100
OLD_GAP_MS = 200/3
TAP_MS = 45
GAS, LEFT, RIGHT, PAUSE, SPACE = 1, 4, 8, 64, 512
TAP_PHASES = (2, 8, 14, 20)
HOLD_PHASES = (2, 12, 24, 35, 46, 58)


def drive(package, controls, end_ms, manifest="nsfu.images.json", pictures=False):
    """Return the final race state, event page, publication times and picture hashes."""
    board = machine.read(package/"nsfu.images.json")["board_id"]
    meta = package/"diagnostics"/"events.json"
    names = machine.read(meta)["fields"] if meta.is_file() else []
    if board in (machine.BOARD20, machine.BOARD21, machine.BOARD22):
        # This build opens on its menu. Space starts the default race.
        controls = [(120, SPACE), (165, 0), *controls]
    with TemporaryDirectory() as folder:
        source = Path(folder)/"controls.json"
        dump(source, dict(schema_version="boothush.input_replay.v1", events=[
            dict(time_ns=round(ms*1e6), device_id="board.play_controls", pin="buttons", value=value)
            for ms, value in controls]))
        args = [package/machine.CLI, "--machine", "custom",
                "--board", machine.board_file(package, board+".lock.json"), *machine.strict_args(board),
                "--images", manifest, "--input", source, "--ticks", str(80000*end_ms),
                "--until-us", str(1000*end_ms), "--timeout-ms", "100000",
                "--inspect-bank", f"3do.dram_2m:0x180000:{4*len(FIELDS)}",
                "--inspect-bank", "3do.dram_2m:0x18a000:4096"]
        if names:
            args += ["--inspect-bank", f"3do.dram_2m:0x187000:{4*len(names)}"]
        args += (["--evidence", Path(folder)/"movie", "--video-fps", "30"] if pictures else ["--check-stream"])
        result = subprocess.run(args, cwd=package, capture_output=True, timeout=110,
                                creationflags=NO_WINDOW)
        require(result.returncode == 0, (result.stderr or result.stdout)[:300])
        report = json.loads(result.stdout)
    require(report["status"] == "guest_time_limit", "incomplete replay")
    pages = [bytes.fromhex(item["bytes"]) for item in report["inspections"]]
    state = dict(zip(FIELDS, struct.unpack(f"<{len(FIELDS)}i", pages[0]), strict=True))
    require(not state["fault"] and not state["late"], f"fault or missed deadline {state}")
    event = dict(zip(names, struct.unpack(f"<{len(names)}i", pages[2]), strict=True)) if names else {}
    seen = {s["publication"]: s["sha256"] for s in report["video"].get("samples", [])}
    return state, event, struct.unpack("<1024I", pages[1]), seen


def first_change(base, other, press_ms):
    """Milliseconds from the switch closing to the first different published picture."""
    stamps, before = base[2], base[3]
    for number, digest in sorted(other[3].items()):
        if number and before.get(number, digest) != digest:
            # The publication wait polls a timer, so instants differ by a few microseconds.
            shown = other[2][number-1]
            require(abs(shown-stamps[number-1]) < 1000, "presentation times moved")
            return round(shown/1000 - press_ms, 2)
    return None


def measure(package):
    package = package.resolve(strict=True)
    drag = (package/"DragCourse.images.json").is_file()
    end = READ_MS + 400
    jobs = {"base": ([(180, GAS)], end, "nsfu.images.json", True)}
    for ms in TAP_PHASES:
        jobs["tap", ms] = ([(180, GAS), (READ_MS+ms, GAS|RIGHT), (READ_MS+ms+TAP_MS, GAS)],
                           end, "nsfu.images.json", True)
    for ms in HOLD_PHASES:
        jobs["hold", ms] = ([(180, GAS), (READ_MS+ms, GAS|RIGHT)], end, "nsfu.images.json", True)
    # A tap must act once. A second short tap resumes the same race.
    pause = [(180, GAS), (READ_MS+8, GAS|PAUSE), (READ_MS+8+TAP_MS, GAS)]
    jobs["pause"] = (pause, end, "nsfu.images.json", False)
    jobs["resume"] = (pause+[(READ_MS+208, GAS|PAUSE), (READ_MS+208+TAP_MS, GAS)],
                      end, "nsfu.images.json", False)
    if drag:
        for name, key in (("lane", LEFT), ("shift", SPACE)):
            jobs["drag", name] = ([(180, GAS), (READ_MS+8, GAS|key), (READ_MS+8+TAP_MS, GAS)],
                                  end, "DragCourse.images.json", False)
            jobs["drag", name+" held"] = ([(180, GAS), (READ_MS+8, GAS|key)],
                                          READ_MS+960, "DragCourse.images.json", False)
        jobs["drag", "base"] = ([(180, GAS)], end, "DragCourse.images.json", False)
    with ThreadPoolExecutor(3) as pool:
        done = dict(zip(jobs, pool.map(lambda job: drive(package, *job), jobs.values()), strict=True))
    base = done["base"]
    require(base[0]["phase"] == 2 and base[0]["speed"] > 0, "the base drive is not racing")
    require(base[2][120] and abs(base[2][120]-30000-READ_MS*1000) < 1000, "unexpected frame schedule")
    result = dict(tap_ms=TAP_MS, old_read_gap_ms=round(OLD_GAP_MS, 1),
        taps={ms: dict(moved_q8=done["tap", ms][0]["lateral"]-base[0]["lateral"],
                       picture_ms=first_change(base, done["tap", ms], READ_MS+ms)) for ms in TAP_PHASES},
        holds={ms: first_change(base, done["hold", ms], READ_MS+ms) for ms in HOLD_PHASES},
        paused=done["pause"][0]["phase"] == 3, resumed=done["resume"][0]["phase"] == 2
               and done["pause"][0]["elapsed"] < done["resume"][0]["elapsed"] < base[0]["elapsed"])
    if drag:
        start = done["drag", "base"][1]
        for name, field in (("lane", "changes"), ("shift", "shifts")):
            result[name+"_tap"] = done["drag", name][1][field]-start[field]
            result[name+"_held"] = done["drag", name+" held"][1][field]-start[field]
    return result


def check(result):
    """List every lost or repeated action."""
    lost = [f"steering tap {ms} ms after an old read" for ms, tap in result["taps"].items()
            if tap["moved_q8"] <= 0 or tap["picture_ms"] is None]
    lost += [f"steering hold at {ms} ms" for ms, delay in result["holds"].items() if delay is None]
    lost += [name for name in ("paused", "resumed") if not result[name]]
    # 0.96 s of held steering is 57 or 58 steps: one lane now, then one per 24.
    # Holding the shift key never repeats.
    for name, count in (("lane_tap", 1), ("lane_held", 3), ("shift_tap", 1), ("shift_held", 1)):
        if name in result and result[name] != count:
            lost.append(f"{name} acted {result[name]} times, expected {count}")
    return lost


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("--out", type=Path, help="write the measurements to a new JSON file")
    args = parser.parse_args()
    found = measure(args.package)
    if args.out:
        require(not args.out.exists(), "choose a new output file")
        dump(args.out, found)
    print(json.dumps(found, indent=1))
    delays = [value for value in found["holds"].values() if value is not None]
    if delays:
        print(f"first changed picture after steering: mean {mean(delays):.1f} ms, worst {max(delays):.1f} ms")
    lost = check(found)
    if lost:
        raise SystemExit("FAIL " + "; ".join(lost))
    print("PASS short taps, one action each, held controls")
