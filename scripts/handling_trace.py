# SPDX-License-Identifier: Apache-2.0
"""Compare the driving model of this checkout with an earlier revision.

Builds src/driving.h and src/rival.h of both for this PC, plays the same key
presses and writes one CSV row per 60 Hz step for each. With --data the car
is a private one, so keep the output folder private too.
"""
import argparse
import csv
import io
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

if __package__:
    from . import convert, powertrain
else:
    import convert
    import powertrain

ROOT = Path(__file__).resolve().parents[1]
HEADERS = "driving.h", "rival.h"
# Start in km/h and metres from the centre to either rail. Then steps, throttle,
# brake, key (1 is right) and bend in milliradians per 8 m.
MOVES = {
    "brake": (100, 20, [(300, 0, 1, 0, 0)]),
    "lane": (120, 60, [(18, 1, 0, 1, 0), (150, 1, 0, 0, 0)]),
    "power": (60, 60, [(120, 1, 0, 1, 0)]),
    "tap": (108, 60, [(12, 0, 1, 1, 0), (8, 1, 0, -1, 0), (100, 1, 0, 0, 0)]),
    "slide": (108, 200, [(27, 0, 1, 1, 120), (42, 1, 0, 1, 120), (60, 1, 0, -1, 120)]),
    "rail": (160, 3, [(30, 1, 0, 1, 0), (120, 1, 0, 0, 0)]),
    "rub": (160, 3, [(120, 1, 0, 1, 0)]),
}


def measure(source, header=""):
    """Rows of every manoeuvre, and the limits that need a search."""
    search = os.environ.get("BOOTHUSH_ARM_LLVM_BIN")
    cc = shutil.which("clang", path=search) or shutil.which("cc")
    convert.require(cc, "a C compiler for this PC is needed")
    with tempfile.TemporaryDirectory() as folder:
        exe = Path(folder)/"trace.exe"
        (Path(folder)/"car.h").write_text(header, encoding="ascii")
        subprocess.run([cc, "-std=c11", "-O2", "-w", "-DNSFU_PACK", "-include", "car.h", "-I", source,
                        ROOT/"tests/handling_trace.c", "-lm", "-o", exe], cwd=folder, check=True, timeout=60)
        moves = "\n".join(" ".join(map(str, (name, *start, len(parts), *(n for part in parts for n in part))))
                          for name, (*start, parts) in MOVES.items())
        run = subprocess.run([exe], input=moves, capture_output=True, text=True, check=True, timeout=60)
    limits = {}
    for line in run.stderr.splitlines():
        kind, which, kmh = line.split()
        limits.setdefault(kind, {})[int(which)] = float(kmh)
    return run.stdout, limits


def pull(kmh, radius):
    return (kmh/3.6)**2/radius


def nose(row):
    """Degrees between the nose and the road: its slip and the way it travels."""
    return row["slip_deg"]+math.degrees(math.atan2(row["across_ms"], max(row["speed_kmh"]/3.6, .1)))


def summary(rows, limits):
    moves = {name: [] for name in MOVES}
    for row in csv.DictReader(io.StringIO(rows)):
        moves[row.pop("move")].append({k: float(v) for k, v in row.items()})

    def slip(name, first=0, last=None):
        return max(abs(row["slip_deg"]) for row in moves[name][first:last])

    def after(name, first, calm):
        """Seconds from a step until a condition holds to the end."""
        rows = moves[name][first:]
        bad = [i for i, row in enumerate(rows) if not calm(row)]
        return (bad[-1]+1)/60 if bad and bad[-1]+1 < len(rows) else 0 if not bad else None

    stop = next(row for row in moves["brake"] if row["speed_kmh"] < .5)
    lane, slide, rail, rub = (moves[name] for name in ("lane", "slide", "rail", "rub"))
    hit, touch = (next(i for i, row in enumerate(move) if row["hits"]) for move in (rail, rub))
    slowest = min(row["speed_kmh"] for row in rail[hit:hit+30])
    return {
        **{f"Cornering, {r} m bend, m/s²": pull(v, r) for r, v in limits["corner"].items()},
        "Cornering on full power, 100 m bend, m/s²": pull(limits["power"][100], 100),
        "Braking from 100 km/h, m": stop["distance_m"],
        "Nose down after 0.2 s of braking, degrees": -moves["brake"][11]["pitch_deg"],
        "Nose after 0.1 s of a key at 120 km/h, degrees": nose(lane[5]),
        "Nose after 0.3 s of it, degrees": nose(lane[17]),
        "Moved by that 0.3 s, m": lane[-1]["across_m"],
        "Settled after the key, s": after("lane", 18, lambda row: abs(row["across_ms"]) < .3),
        "Slip on power from 60 km/h, degrees": slip("power"),
        "Slip after 12 steps of brake and key, degrees": slip("tap", 0, 12),
        "Slip after 27 steps on a bend, degrees": slide[26]["slip_deg"],
        "Most slip with power and the key, degrees": slip("slide", 27, 69),
        "Slip after 0.7 s of that, degrees": slide[68]["slip_deg"],
        "Opposite key until under 4 degrees, s": after("slide", 69, lambda row: abs(row["slip_deg"]) < 4),
        "Steered into a rail at 160 km/h, km/h lost": rail[hit-1]["speed_kmh"]-slowest,
        "Nose towards the rail before it, degrees": nose(rail[hit-1]),
        "0.2 s after it, degrees": nose(rail[hit+11]),
        "0.5 s after it, degrees": nose(rail[hit+29]),
        "Off the rail 1.5 s after it, m": 3-rail[hit+89]["across_m"],
        "Key held into the rail for 1 s on power, km/h lost": rub[touch-1]["speed_kmh"]-rub[touch+59]["speed_kmh"],
        "Club rival, 100 m bend, m/s²": pull(limits["rival"][0], 100),
        "Pro rival, 100 m bend, m/s²": pull(limits["rival"][1], 100),
    }


def revision(name, folder):
    """The two headers as they were in another commit."""
    for header in HEADERS:
        text = subprocess.run(["git", "show", f"{name}:src/{header}"], cwd=ROOT, check=True,
                              capture_output=True, timeout=30).stdout
        (folder/header).write_bytes(text)
    return folder


def show(value):
    return "never" if value is None else f"{value:.1f}" if abs(value) >= 10 else f"{value:.2f}"


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path)
    ap.add_argument("--before", default="a0c63f5", help="revision to compare with")
    ap.add_argument("--data", type=Path, help="private game data. Without it the car is a synthetic one")
    ap.add_argument("--car", default="RX7", choices=convert.CARS)
    ap.add_argument("--tune", type=int, default=0, choices=range(4))
    args = ap.parse_args()
    args.output.mkdir(parents=True)
    header = ""
    if args.data:
        engine = convert.unpack((args.data/"Global"/"GLOBALB.BUN").read_bytes())
        header = powertrain.compile_record(powertrain.find_record(engine, args.car), args.tune)[0]
    results = {}
    with tempfile.TemporaryDirectory() as folder:
        earlier = revision(args.before, Path(folder))
        for name, source in ("before", earlier), ("after", ROOT/"src"):
            rows, limits = measure(source, header)
            (args.output/f"{name}.csv").write_text(rows, encoding="utf-8", newline="\n")
            results[name] = summary(rows, limits)
    (args.output/"summary.json").write_text(json.dumps(results, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    print(f"| Measured | {args.before} | This checkout |\n| --- | ---: | ---: |")
    for key, value in results["before"].items():
        print(f"| {key} | {show(value)} | {show(results['after'][key])} |")
