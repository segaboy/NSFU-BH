# SPDX-License-Identifier: Apache-2.0
"""Let the test driver race every course of a v19 package to its finish line, and from the menu as well.

The builders keep a race program with the driver of src/line.h for each course. It must arrive without a
late frame. The place, the hits and the points tell how the course drives, but they decide nothing here.

With --menu it races each course again in the package of hub.py, with the rivals, the traffic, the sounds and
the songs of its disc. That has to be the same race, again without a late frame. Cameras at the roadside may show
its jumps in slow motion, and the car has to leave the road as often as before, and at least wherever there is a gap.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

import check_hub as menu
import courses
import garage as g
import hub
import line
import nsfu_machine as machine
from replay import require

COSTS = g.DRAM, 0x181000, 4*4096  # What each frame of a race program took, in microseconds.
AFTER_S = 5                       # A load, the countdown, and a look at the results.
SLOW_S, LONG = 4, 8               # What the slow motion adds to a race for each long jump, at most, and how many of them a lap can have.


def about(state, event):
    """The results of a race as one line of facts."""
    facts = dict(place=state["place"], seconds=round(state["elapsed"]/60, 2), hits=state["hits"], late=state["late"],
                 slowest_ms=round(state["max_us"]/1000, 1))
    if state["flights"]:
        facts["flights"] = state["flights"]
    names = {hub.DRAG: ("shifts", "perfect", "cleared"), hub.DRIFT: ("score", "best_chain")}.get(event, ())
    return dict(facts, **{name: state["event"][name] for name in names})


def from_menu(game, package, number, known, jumps, folder):
    """The same race from the menu of game. package is a copy with the test driver, known the state of the first race, and jumps has
    the rows of course_jumps."""
    event, first = hub.event_of(number), 1000+number % 1000
    place = [game.courses[i]["name"] for i in game.forward(event)].index(str(first))
    keys, frame = menu.schedule([*menu.BOOT, *menu.OPEN_RACE, *menu.start(event, place, int(number != first)), (0, 1)])
    slow = SLOW_S*min(known["flights"], LONG*known["laps"])
    run = menu.Run(package, "nsfu.images.json", keys, menu.moment(frame)+1e6*(AFTER_S+known["elapsed"]/60+slow), folder, peek=[COSTS, menu.JUMPED])
    _, flights, shown, *_ = struct.unpack("<5I", run.peeked[1])
    state = dict(run.state, flights=flights, event=dict(zip(known["event"], run.event)))
    require(game.courses[run.session["course"]]["name"] == str(number) and not run.session["error"],
            f"the menu leads to {game.courses[run.session['course']]['name']} instead of {number}")
    late = state["late"]+run.session["late"]
    require(not late, f"{late} frames came late on {number} from the menu")
    menu.walls(game, run)
    ours, theirs = ({k: v for k, v in about(row, event).items() if k != "slowest_ms"} for row in (state, known))
    require(state["phase"] in menu.RESULTS and ours == theirs, f"another race on {number} from the menu: {ours}, not {theirs}")
    costs = sorted(us for us, in struct.iter_unpack("<I", run.peeked[0]) if us)
    facts = dict(slowest_ms=round(state["max_us"]/1000, 1), p95_ms=round(costs[len(costs)*95//100]/1000, 1))
    gaps = known["laps"]*len(jumps)
    require(flights >= gaps, f"the car has left the road {flights} times, and there are {gaps} gaps on {number}")
    return dict(facts, gaps=gaps, slow_pictures=shown) if flights else facts


def check(package, numbers=None, jobs=2, keep=None, disc=None):
    """Yield the number of each course with its facts or the error. keep is a folder for the presses, disc the package of hub.py."""
    source = hub.Package(package)
    known = sorted(int(path.stem) for path in (source.root/line.DRIVERS).glob("*.arm"))
    require(known, "build the package again, it has no test drivers")
    game = disc and menu.Game(disc, source.root)
    listed = source.root/line.JUMPS
    jumps = {int(number): row["jumps"] for number, row in machine.read(listed).items()} if listed.is_file() else {}

    with TemporaryDirectory(dir=source.root) as scratch, ThreadPoolExecutor(jobs) as pool:
        scratch = Path(scratch)
        driven = game and menu.chauffeur(game, scratch, *(row["name"] for row in game.courses))

        def one(number):
            for part in ("race", "menu"):
                (scratch/f"{number}-{part}").mkdir()
            presses, state = courses.drive(source.root, number, scratch/f"{number}-race")
            if keep:
                (keep/f"{number}.json").write_bytes(g.encoded(line.replay(presses)))
            require(not state["late"], f"{state['late']} frames came late on {number}")
            facts = about(state, hub.event_of(number))
            if game:
                facts["menu"] = from_menu(game, driven, number, state, jumps.get(number, ()), scratch/f"{number}-menu")
            return facts

        running = {number: pool.submit(one, number) for number in numbers or known}
        for number, job in running.items():
            try:
                yield number, job.result()
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                yield number, error


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("--menu", type=Path, help="the package of hub.py. Race each course from its menu too")
    parser.add_argument("--courses", nargs="+", type=int, metavar="NUMBER", help="only these. 1000 more is the other direction")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--keep", type=Path, help="a new folder for the recorded presses of each course")
    options = parser.parse_args()
    failed = 0
    if options.keep:
        options.keep.mkdir(parents=True)
    for course, outcome in check(options.package, options.courses, options.jobs, options.keep, options.menu):
        bad = isinstance(outcome, Exception)
        failed += bad
        print("FAIL" if bad else "PASS", course, outcome if bad else json.dumps(outcome), flush=True)
    raise SystemExit(f"{failed} courses failed" if failed else 0)
