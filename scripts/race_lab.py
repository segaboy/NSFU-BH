# SPDX-License-Identifier: Apache-2.0
"""Race made-up drivers against the guest's own field on this PC.

Compiles the driving, rival, contact and drift scoring headers for the host
and runs whole races in a fraction of a second. Without game data the roads
and the car are synthetic. With --data they are private, so keep the results
private too. The motherboard decides: qualify.py races on the real guest.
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
# The spread of a drag racer's key presses in seconds, the chance of a bigger
# miss, and the bottle: 1 empties it once in some gear, 2 whenever it is half
# full again. A negative spread is src/line.h.
RACERS = {"Beginner": (.13, .2, 1), "Average": (.08, .08, 1), "Good": (.05, .02, 2), "Strong": (.03, 0, 2),
          "Test driver": (-1, 0, 0)}
# How long a drifter holds each slide and rests after it, in seconds, and how
# many steps late they see the road. A negative hold is src/line.h.
DRIFTERS = {"Beginner": (.6, 5, 15), "Average": (1.5, 2, 12), "Strong": (2.5, .5, 9), "Test driver": (-1, 0, 0)}
FIELDS = ("pro", "place", "time", "rival1", "rival2", "rival3", "rails", "cars", "top_kmh", "slip", "alone")
DRAG_FIELDS = ("pro", "runs", "wins", "place", "time", "rival1", "perfect", "lost", "top_kmh")
SLIDE_FIELDS = ("score", "medal", "best_chain", "rails", "cars", "sliding", "time")


def bend(side, size, sectors, ease):
    """One bend in milliradians per sector, with softer ends."""
    return [(round(side*size*min(1, math.sin(math.pi*(i+.5)/sectors)/ease)), 0, 700, 0) for i in range(sectors)]


def road(seed, count=450):
    """Even seeds are city blocks with tight corners. Odd ones flow, with bends
    of 48 to 224 m and as tight as 67 m."""
    draw = random.Random(seed).random
    rows = []
    while len(rows) < count:
        if seed % 2:
            size, sectors = (0, 0, 14, 20, 30, 45, 60, 80, 120)[int(draw()*9)], 6+int(draw()*22)
            rows += bend(1 if draw() < .5 else -1, size, sectors, .6)
            straight = 4
        else:
            corner = draw() < .62
            radius, angle = (35+75*draw(), .9+.9*draw()) if corner else (150+350*draw(), .25+.6*draw())
            rows += bend(1 if draw() < .5 else -1, 8000/radius, max(4, round(radius*angle/8)), .4)
            straight = 6+int(26*draw())
        rows.extend([(0, 0, 700, 0)]*straight)
    return rows[:count]


def hills(rows, seed):
    """Put hills under a road, as steep as 30 percent, and where it goes straight a ramp with a gap behind it. It ends as high as it
    begins. Returns the road and its jumps."""
    draw = random.Random(1000+seed).random
    rows, jumps = [list(row) for row in rows], []
    sector, level, end = 12, 0, len(rows)-60
    while sector < end:
        if not jumps and not any(bend for bend, *_ in rows[sector-4:sector+20]):
            for k, slope in enumerate([170]*5+[0]*4+[-170]*5, sector):
                rows[k][1] = slope
            jumps.append([sector, sector+5, sector+9])
            sector += 24
            continue
        up = (1 if level <= 0 else -1)*(1 if draw() < .75 else -1)
        peak, size = 60+190*draw()**2, 4+int(9*draw())
        for k in range(size):
            slope = round(up*peak*min(1, 2*math.sin(math.pi*(k+.5)/size)))
            rows[sector+k][1] = slope
            level += slope
        sector += size+(0 if draw() < .35 else int(20*draw()))
    for left in range(len(rows)-sector, 0, -1):
        rows[-left][1] = round(-level/left)
        level += rows[-left][1]
    return [tuple(row) for row in rows], jumps


def drift_course(seed, count=51):
    """A short lap of hairpins and esses for the scorer of Drift Track 2."""
    draw = random.Random(seed).random
    rows = []
    while len(rows) < count:
        rows += bend(1 if draw() < .5 else -1, (90, 120, 160, 220)[int(draw()*4)], 4+int(draw()*7), .6)
        rows.extend([(0, 0, 700, 0)]*2)
    return rows[:count]


def strip(seed):
    """What convert.extras() writes for a mile with a barrier on each side and an island in the middle."""
    draw = random.Random(seed)
    first, second = draw.sample((1, 8), 2)
    start, island, end = draw.randint(350, 600), draw.randint(720, 850), draw.randint(1000, 1250)
    lanes = []
    for i in range(245):
        swing = 600*max(0, 1-(abs(8*i-island-30)/110)**2)
        lanes.append([round(x+math.copysign(swing, x)) for x in (-1344, -448, 448, 1344)])
    meta = dict(finish=201, seam=221, lanes=lanes, closures=[[start, start+80, first, 0], [end, end+60, second, 40]],
                walls=[[start, start+80, 1 if first == 1 else 4], [island, island+60, 2],
                       [end-40, end+60, 1 if second == 1 else 4]])
    return course_header([(0, 0, 700, 0)]*245, ends=convert.extras(meta))


def narrows(start):
    """A mile where only the outer lanes stay open for 250 m from start on, each between two walls."""
    meta = dict(finish=201, seam=221, lanes=[[-1344, -448, 448, 1344]]*245, closures=[[start, start+250, 6, 0]],
                walls=[[start-20, start+250, 5]])
    return course_header([(0, 0, 700, 0)]*245, ends=convert.extras(meta))


def course_header(rows, first=5536481, second=11072963, ends=()):
    """ends is what convert.extras() writes for a sprint."""
    return "\n".join([f"#define COURSE_COUNT {len(rows)}", f"#define COURSE_SPLIT1_Q24 {first}",
                      f"#define COURSE_SPLIT2_Q24 {second}", *ends,
                      "static const struct Road { short bend,slope,width; unsigned short scenery; } course[] = {",
                      *("{%d,%d,%d,%d}," % row for row in rows), "};", ""])


def simulate(course, car, arguments, define=(), lab="race_lab.c"):
    cc = shutil.which("clang", path=os.environ.get("BOOTHUSH_ARM_LLVM_BIN")) or shutil.which("cc")
    convert.require(cc, "a C compiler for this PC is needed")
    with tempfile.TemporaryDirectory() as folder:
        exe = Path(folder)/"race.exe"
        for name, text in ("course.h", course), ("car.h", car):
            (Path(folder)/name).write_text(text, encoding="ascii")
        subprocess.run([cc, "-std=c11", "-O2", "-w", "-include", "car.h", f"-DLINE_MARGIN={line.MARGIN}",
                        f"-DLINE_LEAD={line.LEAD}", *(f"-D{x}" for x in define), "-I", folder, "-I", ROOT/"src",
                        ROOT/"tests"/lab, "-lm", "-o", exe], cwd=folder, check=True, timeout=60)
        run = subprocess.run([exe, *map(str, arguments)], capture_output=True, text=True, check=True, timeout=120)
    return [list(map(float, row.split())) for row in run.stdout.splitlines()]


def race(course, car="", laps=1, drivers=DRIVERS, define=()):
    """Every driver on Club and Pro, as one dictionary per race."""
    rows = simulate(course, car, ["race", laps, *(x for who in drivers.values() for x in who)], define)
    return [dict(driver=name, **dict(zip(FIELDS, rows[2*i+pro], strict=True)))
            for i, name in enumerate(drivers) for pro in range(2)]


def drags(course, car="", runs=100, racers=RACERS, define=()):
    """Every drag racer on Club and Pro. A row is the mean of many runs."""
    rows = simulate(course, car, [runs, *(x for who in racers.values() for x in who)], define, "drag_lab.c")
    return [dict(driver=name, **dict(zip(DRAG_FIELDS, rows[2*i+pro], strict=True)))
            for i, name in enumerate(racers) for pro in range(2)]


def slides(course, car="", event="attack", drifters=DRIFTERS, define=()):
    """Every drifter in a minute of Drift Attack or on one lap of a drift track."""
    rows = simulate(course, car, [event, 1, *(x for who in drifters.values() for x in who)], define)
    return [dict(driver=name, **dict(zip(SLIDE_FIELDS, row, strict=True)))
            for name, row in zip(drifters, rows, strict=True)]


def private(data, tracks, cars, tunes):
    """Course and car headers from the owner's game files."""
    def read(name):
        return convert.unpack((data/name).read_bytes())
    engine = read("Global/GLOBALB.BUN")
    for course in tracks:
        meta, track = {}, convert.source(course)[0]
        rows = convert.road_geometry(read(f"Tracks/TRACKB{track}.lzc"), read(convert.world(track)[0]), meta, course)
        header = course_header(convert.paved(rows, meta), meta["split1_q24"], meta["split2_q24"], convert.extras(meta, rows))
        for car in cars:
            record = powertrain.find_record(engine, car)
            for tune in tunes:
                yield f"{course} {car} {tune}", header, powertrain.compile_record(record, tune)[0]


def table(results):
    """Wins, mean place, the gap to the first rival and the time on an empty road."""
    count = len(results)
    lines = [f"| {count} races | Club wins | Mean place | Pro wins | Mean place "
             "| Seconds behind the first Pro rival | Seconds on an empty road |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for name in DRIVERS:
        cells = []
        for pro in range(2):
            rows = [row for races in results.values() for row in races
                    if row["driver"] == name and row["pro"] == pro]
            cells += [sum(row["place"] == 1 for row in rows), f"{sum(row['place'] for row in rows)/count:.1f}"]
        cells.append(f"{sum(row['time']-min(row[f'rival{i}'] for i in (1, 2, 3)) for row in rows)/count:.1f}")
        cells.append(f"{sum(row['alone'] for row in rows)/count:.1f}")
        lines.append(f"| {name} | "+" | ".join(map(str, cells))+" |")
    return "\n".join(lines)


def drag_table(results):
    """Races won and lost to a wall or the heat, and the gap to the first rival."""
    lines = ["| Drag races | Club wins | Seconds behind | Pro wins | Seconds behind | Seconds on the strip | Not finished |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for name in RACERS:
        cells = []
        for pro in range(2):
            rows = [row for races in results.values() for row in races if row["driver"] == name and row["pro"] == pro]
            runs = sum(row["runs"] for row in rows)
            cells += [f"{100*sum(row['wins'] for row in rows)/runs:.0f}%",
                      f"{sum(row['time']-row['rival1'] for row in rows)/len(rows):.1f}"]
        cells += [f"{sum(row['time'] for row in rows)/len(rows):.1f}", f"{100*sum(row['lost'] for row in rows)/runs:.0f}%"]
        lines.append(f"| {name} | "+" | ".join(cells)+" |")
    return "\n".join(lines)


def slide_table(results):
    """Points and medals of every drifter."""
    count = len(results)
    lines = [f"| {count} runs | Lowest | Median | Highest | Medals | Rails a run | Time sliding |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for name in DRIFTERS:
        rows = [row for runs in results.values() for row in runs if row["driver"] == name]
        score = sorted(row["score"] for row in rows)
        medals = "/".join(str(sum(row["medal"] == tier for row in rows)) for tier in (3, 2, 1))
        lines.append(f"| {name} | {score[0]:,.0f} | {score[count//2]:,.0f} | {score[-1]:,.0f} | {medals} "
                     f"| {sum(row['rails'] for row in rows)/count:.1f} "
                     f"| {100*sum(row['sliding'] for row in rows)/count:.0f}% |")
    return "\n".join(lines)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path, help="new JSON file with every race")
    ap.add_argument("--data", type=Path, help="private game data. Without it roads and car are synthetic")
    ap.add_argument("--event", choices=("race", "attack", "drag"), default="race",
                    help="attack is a minute of Drift Attack")
    ap.add_argument("--tracks", nargs="+", type=int, metavar="NUMBER", choices=convert.COURSES,
                    help="1001 to 1008 are circuits, 1102 to 1109 sprints, 1201 to 1214 drag strips, and 1000 more is "
                         "the same in reverse")
    ap.add_argument("--cars", nargs="+", choices=convert.CARS, default=["RX7"])
    ap.add_argument("--tunes", nargs="+", type=int, choices=range(4), default=[0])
    ap.add_argument("--laps", type=int, choices=(1, 2, 3), default=1)
    ap.add_argument("--define", nargs="+", default=[], metavar="NAME=VALUE",
                    help="try another value for a constant of the guest's headers")
    args = ap.parse_args()
    drag = args.event == "drag"
    tracks = args.tracks or [track for track in convert.COURSES
                             if track in convert.TRACKS or drag and convert.source(track)[0] in convert.DRAGS]
    tracks = [track for track in tracks if (convert.source(track)[0] in convert.DRAGS) == drag]
    if not tracks:
        ap.error("this event has other tracks")
    jobs = list(private(args.data, tracks, args.cars, args.tunes) if args.data else
                ((f"road {seed}", strip(seed) if drag else course_header(road(seed)), "") for seed in range(1, 13)))

    def run(job):
        if drag:
            return drags(job[1], job[2], define=args.define)
        if args.event == "race":
            return race(job[1], job[2], args.laps, define=args.define)
        return slides(job[1], job[2], args.event, define=args.define)

    with ThreadPoolExecutor(4) as pool:
        results = {job[0]: rows for job, rows in zip(jobs, pool.map(run, jobs), strict=True)}
    with args.output.open("x", encoding="utf-8") as f:
        json.dump(results, f, indent=1)
    print((table if args.event == "race" else drag_table if drag else slide_table)(results))
