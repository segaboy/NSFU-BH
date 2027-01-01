# SPDX-License-Identifier: Apache-2.0
"""Let the test driver race the courses of a v19 package, and put pictures of each race on one sheet.

So the streets of a whole game can be looked at in a few minutes. Every picture has the second of its race in the corner.
Nothing here decides whether it is right.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw

import courses
import line
from replay import require

WIDE, HIGH = 640, 480
ROW, SIZE = 5, (384, 288)         # Pictures side by side, and how large they are.
GO = line.CLUB[-1][0]/1000+81/30  # The second since power-on at which a race begins, behind the key for it and the countdown.


def sheet(film, seconds, every):
    """The pictures of a race that takes so many seconds, one in every so many of them. film has the picture at the end of each second
    since power-on."""
    times = range(int(np.ceil(GO)), min(len(film), int(GO+seconds))+1, every)
    require(times, "the film has no picture of the race")
    page = Image.new("RGB", (ROW*SIZE[0], -(-len(times)//ROW)*SIZE[1]))
    draw = ImageDraw.Draw(page)
    for i, at in enumerate(times):
        x, y = i % ROW*SIZE[0], i//ROW*SIZE[1]
        page.paste(Image.fromarray(film[at-1]).resize(SIZE, Image.Resampling.LANCZOS), (x, y))
        draw.rectangle((x, y+SIZE[1]-14, x+44, y+SIZE[1]-1), fill="black")
        draw.text((x+4, y+SIZE[1]-13), f"{at-GO:.1f} s", fill="yellow")
    return page


def survey(package, number, every, scratch):
    """The sheet of one course."""
    raw = scratch/"film.rgb"
    _, state = courses.drive(package, number, scratch, ["--video-fps", "1", "--video-rgb", str(raw)])
    film = np.fromfile(raw, np.uint8).reshape(-1, HIGH, WIDE, 3)
    return sheet(film, state["elapsed"]/60, every)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("out", type=Path, help="a new folder for the sheets")
    parser.add_argument("--courses", nargs="+", type=int, metavar="NUMBER", help="only these. 1000 more is the other direction")
    parser.add_argument("--every", type=int, default=4, metavar="SECONDS")
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    package = args.package.resolve(strict=True)
    numbers = args.courses or sorted(int(path.stem) for path in (package/line.DRIVERS).glob("*.arm"))
    require(numbers and args.every > 0, "nothing to look at")
    args.out.mkdir(parents=True)

    def one(number):
        with TemporaryDirectory(dir=args.out) as scratch:
            survey(package, number, args.every, Path(scratch)).save(args.out/f"{number}.png")

    failed = 0
    with ThreadPoolExecutor(args.jobs) as pool:
        for number, job in [(number, pool.submit(one, number)) for number in numbers]:
            try:
                job.result()
                print(number, args.out/f"{number}.png", flush=True)
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                failed += 1
                print("FAIL", number, error, flush=True)
    raise SystemExit(f"{failed} courses failed" if failed else 0)


if __name__ == "__main__":
    main()
