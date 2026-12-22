# SPDX-License-Identifier: Apache-2.0
"""Race made-up drivers against the guest's own field on this PC.

Compiles the driving, rival and contact headers for the host and runs whole
races in a fraction of a second. Without game data the roads and the car are
synthetic. With --data they are private, so keep the results private too.
The motherboard decides: qualify.py races on the real guest.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import random
import shutil
import subprocess
import tempfile

if __package__:
    from . import convert, line, powertrain
else:
    import convert
    import line
    import powertrain

ROOT = Path(__file__).resolve().parents[1]
# The cornering in m/s² a driver trusts and how many 60 Hz steps late they see
# the road. Zero only holds the throttle. A negative one is src/line.h.
DRIVERS = {"Throttle alone": (0, 0), "Careful": (8, 12), "Average": (11, 12),
           "Good": (13, 12), "Strong": (14, 9), "Test driver": (-1, 0)}
FIELDS = ("pro", "place", "time", "rival1", "rival2", "rival3", "rails", "cars", "top_kmh", "slip")


def road(seed, count=450):
    """Bends of 48 to 224 m with easy ends, up to 67 m tight."""
    draw = random.Random(seed).random
    rows = []
    while len(rows) < count:
        size, sectors = (0, 0, 14, 20, 30, 45, 60, 80, 120)[int(draw()*9)], 6+int(draw()*22)
        side = 1 if draw() < .5 else -1
        for i in range(sectors):
            ease = min(1, math.sin(math.pi*(i+.5)/sectors)/.6)
            rows.append((round(side*size*ease), 0, 700, 0))
        rows.extend([(0, 0, 700, 0)]*4)
    return rows[:count]


def course_header(rows, first=5536481, second=11072963):
    return "\n".join([f"#define COURSE_COUNT {len(rows)}", f"#define COURSE_SPLIT1_Q24 {first}",
                      f"#define COURSE_SPLIT2_Q24 {second}",
                      "static const struct Road { short bend,slope,width; unsigned short scenery; } course[] = {",
                      *("{%d,%d,%d,%d}," % row for row in rows), "};", ""])


def race(course, car="", laps=1, drivers=DRIVERS):
    """Every driver on Club and Pro, as one dictionary per race."""
    cc = shutil.which("clang", path=os.environ.get("BOOTHUSH_ARM_LLVM_BIN")) or shutil.which("cc")
    convert.require(cc, "a C compiler for this PC is needed")
    with tempfile.TemporaryDirectory() as folder:
        exe = Path(folder)/"race.exe"
        for name, text in ("course.h", course), ("car.h", car):
            (Path(folder)/name).write_text(text, encoding="ascii")
        subprocess.run([cc, "-std=c11", "-O2", "-w", "-include", "car.h", f"-DLINE_MARGIN={line.MARGIN}",
                        f"-DLINE_LEAD={line.LEAD}", "-I", folder, "-I", ROOT/"src", ROOT/"tests/race_lab.c",
                        "-lm", "-o", exe], cwd=folder, check=True, timeout=60)
        run = subprocess.run([exe, str(laps), *(str(x) for who in drivers.values() for x in who)],
                             capture_output=True, text=True, check=True, timeout=120)
    rows = [dict(zip(FIELDS, map(float, row.split()), strict=True)) for row in run.stdout.splitlines()]
    return [dict(driver=name, **rows[2*i+pro]) for i, name in enumerate(drivers) for pro in range(2)]


def private(data, tracks, cars, tunes):
    """Course and car headers from the owner's game files."""
    def read(name):
        return convert.unpack((data/name).read_bytes())
    stream, engine = read("Tracks/STREAML1RA.BUN"), read("Global/GLOBALB.BUN")
    for track in tracks:
        meta = {}
        rows = convert.road_geometry(read(f"Tracks/TRACKB{track}.lzc"), stream, meta)
        course = course_header(rows, meta["split1_q24"], meta["split2_q24"])
        for car in cars:
            record = powertrain.find_record(engine, car)
            for tune in tunes:
                yield f"{track} {car} {tune}", course, powertrain.compile_record(record, tune)[0]


def table(results):
    """Wins, mean place and the gap to the first rival for every driver."""
    count = len(results)
    lines = [f"| {count} races | Club wins | Mean place | Pro wins | Mean place "
             "| Seconds behind the first Pro rival |",
             "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for name in DRIVERS:
        cells = []
        for pro in range(2):
            rows = [row for races in results.values() for row in races
                    if row["driver"] == name and row["pro"] == pro]
            cells += [sum(row["place"] == 1 for row in rows), f"{sum(row['place'] for row in rows)/count:.1f}"]
        behind = sum(row["time"]-min(row[f"rival{i}"] for i in (1, 2, 3)) for row in rows)/count
        lines.append(f"| {name} | {cells[0]} | {cells[1]} | {cells[2]} | {cells[3]} | {behind:.1f} |")
    return "\n".join(lines)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path, help="new JSON file with every race")
    ap.add_argument("--data", type=Path, help="private game data. Without it roads and car are synthetic")
    ap.add_argument("--tracks", nargs="+", type=int, choices=convert.TRACKS, default=convert.TRACKS)
    ap.add_argument("--cars", nargs="+", choices=convert.CARS, default=["RX7"])
    ap.add_argument("--tunes", nargs="+", type=int, choices=range(4), default=[0])
    ap.add_argument("--laps", type=int, choices=(1, 2, 3), default=1)
    args = ap.parse_args()
    jobs = list(private(args.data, args.tracks, args.cars, args.tunes) if args.data else
                ((f"road {seed}", course_header(road(seed)), "") for seed in range(1, 13)))
    with ThreadPoolExecutor(4) as pool:
        done = pool.map(lambda job: race(job[1], job[2], args.laps), jobs)
        results = {job[0]: races for job, races in zip(jobs, done, strict=True)}
    with args.output.open("x", encoding="utf-8") as f:
        json.dump(results, f, indent=1)
    print(table(results))
