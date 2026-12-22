# SPDX-License-Identifier: Apache-2.0
"""Add the sprints and the reversed tracks to a v19 package, for the in-game menu.

The launchers of the v19 package keep their eight circuits. scripts/hub.py
puts these courses on the disc of its v20 package as well. Each one is a
manifest with the first car of the garage, so v19 can run it on its own.
sprint.json is a recorded drive along the shortest sprint.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile

import garage as g
from garage import convert, digest, encoded, local, machine, require
import hub
import instruments
import line
import visuals

COURSES = tuple(number for number in convert.COURSES if number not in convert.TRACKS)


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


def record(package, number, driver):
    """Let the test driver race a stored sprint to its finish line. driver is its race program with src/line.h."""
    source, name = hub.Package(package), f"{hub.COURSES}/{number}.json"
    profile, race = machine.read(source.root/name), source.profile(name)["race.arm"]["path"]
    with tempfile.TemporaryDirectory(dir=source.root) as scratch:
        out, program = Path(scratch)/"drive", Path(scratch)/"driver.arm"
        out.mkdir()
        program.write_bytes(driver)
        files = {row["path"]: (source.root/hub.COURSES/row["path"]).resolve(strict=True) for row in profile["images"]}
        presses, state = line.play(source.root, profile, {at: program if file == race else file for at, file in files.items()},
                                   line.CLUB, length(race.read_bytes())/25+8, out)
    require(state["phase"] in (4, 5) and state["lap"], "the test driver did not reach the finish line")
    seconds = round(4+state["elapsed"]/60, 1)  # With the countdown and a look at the results.
    (source.root/"sprint.json").write_bytes(encoded(line.replay([row for row in presses if row[0] < 1000*seconds])))
    (source.root/hub.COURSES/"drive.json").write_bytes(encoded(dict(course=str(number), seconds=seconds)))
    return dict(place=state["place"], hits=state["hits"], seconds=round(state["elapsed"]/60, 2))


def convert_course(number, data, cache, abi, inverse, scratch):
    """The title and the images of one course, and for a sprint its program with the test driver.

    Its scenery takes a while, so each course has a process of its own.
    """
    tmp = Path(scratch)/str(number)
    tmp.mkdir()
    route, stream = (convert.unpack(local(data, name).read_bytes())
                     for name in (f"Tracks/TRACKB{convert.source(number)[0]}.lzc", visuals.STREAM))
    meta = dict(course=str(number))
    road = convert.road_geometry(route, stream, meta, number)
    visuals.headers(data, number, tmp, ta=True)
    race = g.course_image(tmp, abi, road, meta, inverse, True, True)
    driver = number in convert.SPRINTS and g.course_image(tmp, abi, road, meta, inverse, True, True,
                                                          extra=line.driver_flags())
    art = visuals.Library(data, cache, ta=True, vdp2=True).course(number)
    require(len(art["city.bin"]) == 580*len(road), f"the scenery of {number} does not fit its road")
    return instruments.title(data, number), {"race.arm": race, **art}, driver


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
    write(source.root, {number: (title, images) for number, (title, images, _) in made.items()})
    result = dict(courses=len(numbers), folder=str(source.root/hub.COURSES))
    sprints = [number for number in numbers if number in convert.SPRINTS]
    if sprints:
        shortest = min(sprints, key=lambda number: length(made[number][1]["race.arm"]))
        result["drive"] = dict(course=shortest, **record(source.root, shortest, made[shortest][2]))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, type=Path, help="a v19 package with its garage")
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--boothush", type=Path, default=machine.default_root())
    parser.add_argument("--courses", nargs="+", type=int, choices=COURSES, default=COURSES, metavar="NUMBER",
                        help="1102 to 1109 are sprints, and 1000 more is the same track in reverse")
    parser.add_argument("--jobs", type=int, help="courses to convert at a time")
    args = parser.parse_args()
    try:
        print(json.dumps(prepare(args.package, args.data, args.boothush, args.courses, args.jobs), indent=2))
    except (OSError, KeyError, ValueError, struct.error, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
