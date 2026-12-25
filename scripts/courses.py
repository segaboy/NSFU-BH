# SPDX-License-Identifier: Apache-2.0
"""Add the sprints, the drag strips, the drift tracks and the reversed tracks to a v19 package, for the in-game menu.

The launchers of the v19 package keep their eight circuits, one drift track and
one strip. scripts/hub.py puts these courses on the disc of its v22 package as
well. Each one is a manifest with the first car of the garage, so v19 can run
it on its own. sprint.json is a recorded drive along the shortest sprint,
lap.json one lap of the shortest circuit in reverse, strip.json a mile between
the most obstacles and slides.json a lap of the shortest drift track.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile

import build
import career
import garage as g
from garage import convert, digest, encoded, local, machine, powertrain, require
import hub
import instruments
import line
import looks
import style
import visuals

# The drift track and the strip that the stock car of a v19 package has launchers for.
STOCK = {1302: "DriftCourse", 1201: "DragCourse"}
COURSES = tuple(number for number in convert.COURSES if number not in (*convert.TRACKS, *STOCK))
DRIVES = hub.COURSES+"/drives.json"  # The course of each recorded drive and its length in seconds.


def write(package, courses):
    """Store finished courses. courses maps a number to its title and the images that hub.PARTS names."""
    package = hub.Package(package)
    require(not (package.root/hub.COURSES).exists(), "the package has its other courses already")
    cars, tracks = package.index["cars"], package.index["tracks"]
    first = json.loads(local(package.root, f"garage/{cars[0]}-{tracks[0]}-0.json").read_bytes())
    index = dict(base_sha256=package.index["base_sha256"], titles={}, profiles={})
    with tempfile.TemporaryDirectory(dir=package.root) as scratch:
        folder = Path(scratch)/hub.COURSES
        folder.mkdir()
        for number, (title, images) in courses.items():
            require(set(images) == set(hub.PARTS), f"course {number} is incomplete")
            rows = []
            for slot, row in zip([*package.slots, "body.bin", "tune.bin"], first["images"], strict=True):
                if slot in images:
                    key = digest(images[slot])
                    (folder/f"{key}.bin").write_bytes(images[slot])
                    row = dict(row, path=f"{key}.bin", sha256=key)
                elif not row["path"].startswith("../"):
                    row = dict(row, path="../garage/"+row["path"])
                rows.append(row)
            raw = encoded(dict(first, images=rows))
            (folder/f"{number}.json").write_bytes(raw)
            index["titles"][str(number)] = title
            index["profiles"][f"{number}.json"] = digest(raw)
        (folder/"index.json").write_bytes(encoded(index))
        folder.rename(package.root/hub.COURSES)


def length(race):
    """From the start to the finish of a race program, in metres."""
    return 8*len(hub.about(race)[2])


def drive(package, number, out):
    """Let the test driver race a course to its finish line. Returns its presses and the state of the results."""
    source, program = hub.Package(package), Path(package)/line.DRIVERS/f"{number}.arm"
    manifest = source.course(number)
    profile, race = machine.read(source.root/manifest), source.profile(manifest)["race.arm"]["path"]
    files = {row["path"]: ((source.root/manifest).parent/row["path"]).resolve(strict=True) for row in profile["images"]}
    # At this many metres per second it arrives in time.
    pace = {hub.DRAG: 45, hub.DRIFT: 8}.get(hub.event_of(number), 30)
    presses, state = line.play(source.root, profile, {at: program if file == race else file for at, file in files.items()},
                               line.CLUB, length(race.read_bytes())/pace+8, out)
    require(state["phase"] in (4, 5) and state["lap"], f"the test driver did not reach the finish line of {number}")
    return presses, state


def record(package, name, number):
    """Keep a drive along a stored course as name.json."""
    source, drives = hub.Package(package), Path(package)/DRIVES
    with tempfile.TemporaryDirectory(dir=source.root) as scratch:
        presses, state = drive(source.root, number, Path(scratch))
    seconds = round(4+state["elapsed"]/60, 1)  # With the countdown and a look at the results.
    (source.root/f"{name}.json").write_bytes(encoded(line.replay([row for row in presses if row[0] < 1000*seconds])))
    known = machine.read(drives) if drives.is_file() else {}
    drives.write_bytes(encoded({**known, name: dict(course=str(number), seconds=seconds)}))
    return dict(course=number, place=state["place"], hits=state["hits"], seconds=round(state["elapsed"]/60, 2))


def convert_course(number, data, cache, abi, inverse, scratch, records=True):
    """What the game's files say about a course: its facts, its images, and its program with the test driver.

    Its scenery takes a while, so each course has a process of its own.
    """
    tmp = Path(scratch)/str(number)
    tmp.mkdir()
    track = convert.source(number)[0]
    route, stream = (convert.unpack(local(data, name).read_bytes())
                     for name in (f"Tracks/TRACKB{track}.lzc", convert.world(track)[0]))
    meta = dict(course=str(number), title=instruments.title(data, number))
    road = convert.road_geometry(route, stream, meta, number)
    visuals.headers(data, number, tmp, ta=True)
    race, driver = (g.course_image(tmp, abi, road, meta, inverse, True, records, extra) for extra in ((), line.driver_flags()))
    library = visuals.Library(data, cache, ta=True, vdp2=True)
    art = library.course(number)
    require(len(art["city.bin"]) == 580*len(road), f"the scenery of {number} does not fit its road")
    meta["sha256"] = {name: key for name, key in library.dependencies.items() if not name.endswith(".py")}
    meta.update(library.metadata[str(number)])
    return meta, {"race.arm": race, **art}, driver


def prepare(package, data, boothush, numbers=COURSES, jobs=None):
    source, data = hub.Package(package), Path(data).resolve(strict=True)
    contract = machine.contract(Path(boothush).resolve(strict=True), machine.BOARD19)
    require(contract["board_lock_sha256"] == source.manifest["board_lock_sha256"], "BootHush has another v19 board")
    require((source.root/"diagnostics"/"records.json").is_file(), "the menu needs a package built with --records")
    base = machine.read(local(source.root, "diagnostics/course.manifest.json"))
    require(digest(local(data, visuals.STREAM).read_bytes()) == base["sha256"][visuals.STREAM],
            "select the game data that the package was built from")
    inverse = local(source.root, "diagnostics/inverse.h").read_bytes()
    with tempfile.TemporaryDirectory(dir=source.root) as scratch, \
            ProcessPoolExecutor(jobs or min(6, os.cpu_count())) as pool:
        made = {number: pool.submit(convert_course, number, data, source.root.parent/"art-cache",
                                    contract["guest_abi"], inverse, scratch) for number in numbers}
        made = {number: course.result() for number, course in made.items()}
    write(source.root, {number: (meta["title"], images) for number, (meta, images, _) in made.items()})
    line.keep(source.root, {number: driver for number, (_, _, driver) in made.items()})
    result = dict(courses=len(numbers), folder=str(source.root/hub.COURSES),
                  career=career.write(source.root, data, source.index["cars"]), looks=looks.write(source.root, data),
                  style=style.write(source.root, data))

    def obstacles(number):
        return -len(made[number][0]["closures"])

    def metres(number):
        return length(made[number][1]["race.arm"])

    for name, group, order in (("sprint", convert.SPRINTS, metres), ("strip", convert.DRAGS, obstacles),
                               ("lap", [convert.BACKWARD+track for track in convert.TRACKS], metres),
                               ("slides", convert.DRIFTS, metres)):
        found = [number for number in numbers if number in group]
        if found:
            result[name] = record(source.root, name, min(found, key=order))
    return result


def stock(package, data, boothush, number, launcher, replay, drive, inspect, controls="", convert_only=False):
    """Put the stock RX7 of a v19 package on a drift track or a drag strip, with a launcher and a recorded drive.

    drive(root, profile, race, driver, tmp) returns the presses for replay. The check of the launcher prints the
    first inspect bytes of the event status.
    """
    root, data = (Path(p).resolve(strict=True) for p in (package, data))
    require(not root.is_relative_to(data) and not any((p/".git").exists() for p in (root, *root.parents))
            and any(p.name == "org.segaboy.nsfu-bh" and p.parent.name == "Builds" for p in root.parents),
            "keep the package under Builds/org.segaboy.nsfu-bh outside Git and original media")
    folder = STOCK[number]
    names = folder+".images.json", folder, launcher, replay
    require(convert_only or not any((root/name).exists() or (root/name).is_symlink() for name in names),
            "use a fresh profile destination")
    lock = machine.lock_data(local(root, machine.BOARD19+".lock.json"), machine.BOARD19)
    manifest = machine.read(local(root, "nsfu.images.json"))
    contract = machine.contract(Path(boothush).resolve(strict=True), machine.BOARD19)
    require(manifest["board_id"] == machine.BOARD19 and contract["guest_abi"] == lock["guest_abi"] and
            manifest["board_lock_sha256"] == lock["lock_sha256"] == contract["board_lock_sha256"],
            "expected the pinned v19 machine")
    base, power = (machine.read(local(root, f"diagnostics/{name}.json")) for name in ("course.manifest", "powertrain"))
    model, engine = "Cars/RX7/GEOMETRY.BIN", "Global/GLOBALB.BUN"
    files = {name: local(data, name).read_bytes() for name in (model, engine, visuals.STREAM)}
    tune, shifts = powertrain.compile_record(powertrain.find_record(convert.unpack(files[engine]), "RX7"), 0)
    require(not base["fixture"] and base["car"] == power["car"] == "RX7" and power["tune"] == 0 and
            list(shifts) == power["shifts"] and digest(files[engine]) == power["source_sha256"] and
            all(digest(files[name]) == base["sha256"][name] for name in (model, visuals.STREAM)),
            "select the stock RX7 package and its original game data")
    body = g.body_image("RX7", convert.car_shell(convert.unpack(files[model]), {}, "RX7"))
    with tempfile.TemporaryDirectory(dir=root.parent if convert_only else root) as scratch:
        tmp = Path(scratch)
        meta, images, driver = convert_course(
            number, data, root.parent/"art-cache", contract["guest_abi"],
            local(root, "diagnostics/inverse.h").read_bytes(), tmp, (root/"diagnostics/records.json").is_file())
        meta.update(car="RX7", tune=0)
        if not convert_only:
            race = images.pop("race.arm")
            require(images.keys() | {"race.arm", "gear.bin", "damage.bin"} <= {row["path"] for row in manifest["images"]},
                    "missing v19 game images")
            assets = tmp/folder
            assets.mkdir()
            profile = g.course_profile(assets, root, manifest, race, body, g.tune_image(tune), images)
            (assets/"course.json").write_bytes(encoded(meta))
            (tmp/names[0]).write_bytes(encoded(profile))
            build.dump(tmp/replay, drive(root, profile, race, driver, tmp))
            if (root/"Play-NSFU-BH.cmd").is_file():
                text = (root/"Play-NSFU-BH.cmd").read_text(encoding="ascii").replace("nsfu.images.json", names[0]).replace(
                    "--check-stream", f"--check-stream --inspect-bank 3do.dram_2m:0x187000:{inspect}")
                text = "\n".join(controls if controls and row.startswith("echo NSFU-BH ") else row
                                 for row in text.splitlines())+"\n"
                (tmp/launcher).write_text(text, encoding="ascii", newline="\r\n")
            for name in names:
                if (tmp/name).exists():
                    (tmp/name).rename(root/name)
            line.keep(root, {number: driver})
            build.checksums(root)
    keep = "sectors", "panels", "closures", "walls", "zones"
    return dict(course=number, **{key: meta[key] for key in keep if key in meta},
                manifest=None if convert_only else str(root/names[0]))


def main(description, prepare):
    """The command line of drift_course.py and drag_course.py."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--package", required=True, type=Path)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--boothush", type=Path, default=machine.default_root())
    parser.add_argument("--convert-only", action="store_true")
    args = parser.parse_args()
    try:
        print(json.dumps(prepare(args.package, args.data, args.boothush, args.convert_only), indent=2))
    except (OSError, KeyError, ValueError, struct.error, subprocess.SubprocessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, type=Path, help="a v19 package with its garage")
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--boothush", type=Path, default=machine.default_root())
    parser.add_argument("--courses", nargs="+", type=int, choices=COURSES, default=COURSES, metavar="NUMBER",
                        help="1102 to 1109 are sprints, 1201 to 1214 strips and 1301 to 1308 drift tracks. "
                             "1000 more is the same track in reverse")
    parser.add_argument("--jobs", type=int, help="courses to convert at a time")
    args = parser.parse_args()
    try:
        print(json.dumps(prepare(args.package, args.data, args.boothush, args.courses, args.jobs), indent=2))
    except (OSError, KeyError, ValueError, struct.error, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
