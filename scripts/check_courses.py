# SPDX-License-Identifier: Apache-2.0
"""Let the test driver race every course of a v19 package to its finish line.

The builders keep a race program with the driver of src/line.h for each course. It must arrive without a
late frame. The place, the hits and the points tell how the course drives, but they decide nothing here.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import courses
import garage as g
import hub
import line
from replay import require


def about(state, event):
    """The results of a race as one line of facts."""
    facts = dict(place=state["place"], seconds=round(state["elapsed"]/60, 2), hits=state["hits"], late=state["late"],
                 slowest_ms=round(state["max_us"]/1000, 1))
    names = {hub.DRAG: ("shifts", "perfect", "cleared"), hub.DRIFT: ("score", "best_chain")}.get(event, ())
    return dict(facts, **{name: state["event"][name] for name in names})


def check(package, numbers=None, jobs=2, keep=None):
    """Yield the number of each course with its facts or the error. keep is a folder for the presses."""
    source = hub.Package(package)
    known = sorted(int(path.stem) for path in (source.root/line.DRIVERS).glob("*.arm"))
    require(known, "build the package again, it has no test drivers")

    def one(number):
        with TemporaryDirectory(dir=source.root) as scratch:
            presses, state = courses.drive(source.root, number, Path(scratch))
        if keep:
            (keep/f"{number}.json").write_bytes(g.encoded(line.replay(presses)))
        require(not state["late"], f"{state['late']} frames came late on {number}")
        return about(state, hub.event_of(number))

    with ThreadPoolExecutor(jobs) as pool:
        running = {number: pool.submit(one, number) for number in numbers or known}
        for number, job in running.items():
            try:
                yield number, job.result()
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                yield number, error


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("--courses", nargs="+", type=int, metavar="NUMBER", help="only these. 1000 more is the other direction")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--keep", type=Path, help="a new folder for the recorded presses of each course")
    options = parser.parse_args()
    failed = 0
    if options.keep:
        options.keep.mkdir(parents=True)
    for course, outcome in check(options.package, options.courses, options.jobs, options.keep):
        bad = isinstance(outcome, Exception)
        failed += bad
        print("FAIL" if bad else "PASS", course, outcome if bad else json.dumps(outcome), flush=True)
    raise SystemExit(f"{failed} courses failed" if failed else 0)
