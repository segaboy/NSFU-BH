# SPDX-License-Identifier: Apache-2.0
"""Take the movies of the PC game into a v19 package, for the motion decoder of board v22.

The player's own game data has each one as a MAD file, which FFmpeg reads. What their names mean, where the career names
them and how fast they run follows Michael Malura's re-nfsu, engine/media/movie_names.cpp, engine/assets/track_data.cpp and
app/post_race.cpp. See NOTICE. Changed for NSFU-BH: a file is found by its name without the language, and the shop and
the first race of a kind get the movies that re-nfsu does not play. moviebank.py packs the pictures again, in the size
of the PlayStation, and puts the sound into sectors for the disc.
"""
import argparse
import json
from pathlib import Path
import re
import struct
import subprocess

import numpy as np

import career
import convert
from convert import require
from garage import digest, local
import moviebank
from moviebank import FIRST, RATE, SIDE, WHEN, Movie
from replay import NO_WINDOW
import songbank
import visuals

FOLDER = "Movies"
WIDE, HIGH = 320, 240             # The picture on the screen. The movies are stored with 512 pixels in a line, for the same shape.
BLACK = 24                        # The bars of a movie have no brighter pixel, where 255 is white.
SPEED = 44144                     # The board shows 30 pictures while a movie has 29.97, so its 44,100 samples take as long as these do.
MOST = 1 << 28                    # More bytes than any movie has.
# The game has two rows of movies for its start. re-nfsu takes the one with na_boot and psa for the North American one.
START, TITLE = (("naboot", "psa"), ("logo", "thxlogo")), "e3title"
ONCE = dict(zip(FIRST, ("04gums", "drag", "drift")))
NAMES = {"logo": "EA logo", "thxlogo": "THX logo", TITLE: "Title movie", ONCE["shop"]: "The garage", "drag": "Drag racing", "drift": "Drifting"}
EVENT, CALLED = 0x14c, dict(before=0xac, won=0xc4, lost=0xb8)  # The size of an event of the career, and where it names its movies.


def plain(name):
    """The name of a movie without its language: 02_FAN_S and GR02FANs are the same one, and so are logo_eng and logo_ger."""
    name = re.sub(r"^[a-z]{2,3}_?(?=\d\d|drag$|drift$)", "", name.lower())
    return re.sub(r"^logo_[a-z]{2,3}$", "logo", name).replace("_", "")


def files(data):
    """The movies in the game data, by their plain names. The English one comes before the others, if there are several."""
    found = {}
    for folder in sorted(row for row in data.iterdir() if row.name.casefold() == FOLDER.casefold()):
        for file in sorted(folder.iterdir(), key=lambda row: (plain(row.stem) != row.stem.lower().replace("_", ""), row.name)):
            if file.suffix.lower() == ".mad":
                found.setdefault(plain(file.stem), local(data, f"{folder.name}/{file.name}", MOST))
    return found


def told(front):
    """The movies that the career names, by their plain names: for each one its events, and when it plays there."""
    found = {}
    for tag, start, end in convert.chunks(front, recursive=True):
        if tag != 0x34a02:
            continue
        require((end-start) % EVENT == 0, "bad career events")
        for at in range(start, end, EVENT):
            number, = struct.unpack_from("<I", front, at)
            for when, place in CALLED.items():
                name = plain(front[at+place:at+place+12].split(b"\0")[0].decode("latin-1"))
                # The first event has two movies for a win, and its record has only what their names have in common.
                name += "s"*(name != "" and number == 0 and when == "won")
                if name:
                    found.setdefault(name, []).append((number, when))
    return found


def plan(names, scenes, titles):
    """The order of the list, and for each movie its name, its title, its place and its events. names are those of the
    files, and titles has the names of the career's events."""
    boot = [*next((some for row in START if (some := [name for name in row if name in names])), []), TITLE]
    places = dict.fromkeys(boot, "start") | {name: place for place, name in ONCE.items()}
    # The story in its order, with the garage behind the first event, then the lessons, and last what nobody asks for.
    story = sorted(scenes, key=lambda name: min((event, WHEN.index(when)) for event, when in scenes[name]))
    shop, *lessons = ONCE.values()
    order = [*boot, *(name for name in story if scenes[name][0][0] == 0), shop, *story, *lessons, *sorted(names)]
    rows = []
    for name in dict.fromkeys(name for name in order if name in names):
        events = scenes.get(name, ())
        title = titles.get(events[0][0]) if events else NAMES.get(name)
        rows.append((name, title, places.get(name, ""), tuple(events)))
    return rows


# ---------------------------------------------------------------- reading

def inside(raw):
    """The number of pictures in a movie, how many of them come before the end of its sound, and whether it has one."""
    at, pictures, before, sound = 0, 0, None, False
    while at+8 <= len(raw) and any(raw[at:at+4]):
        tag, size = struct.unpack_from("<4sI", raw, at)
        require(8 <= size <= len(raw)-at, "a movie is damaged")
        pictures += tag[:3] == b"MAD"
        sound |= tag == b"SCHl"
        before = pictures if tag == b"SCEl" else before
        at += size
    return pictures, pictures if before is None else before, sound


def _ffmpeg(path, *more):
    return ["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), *more, "-"]


def pictures(path):
    """The pictures of a movie as the screen shows them: their brightness, and both colors of two by two pixels."""
    size, shape = WIDE*HIGH, f"scale={WIDE}:{HIGH}:out_color_matrix=bt601:out_range=pc,format=yuv420p"
    # Every picture has its own thirtieth of a second, so FFmpeg neither leaves one out nor shows one twice.
    command = _ffmpeg(path, "-map", "0:v:0", "-vf", f"setpts=N/({RATE}*TB),{shape}", "-r", str(RATE), "-f", "rawvideo")
    with subprocess.Popen(command, stdout=subprocess.PIPE, creationflags=NO_WINDOW) as job:
        while len(raw := job.stdout.read(size*3//2)) == size*3//2:
            planes = np.frombuffer(raw, np.uint8)
            yield planes[:size].reshape(HIGH, WIDE), *planes[size:].reshape(2, HIGH//2, WIDE//2)
    require(not raw and job.returncode == 0, f"FFmpeg cannot read {path.name}")


def window(path):
    """How many squares the pictures have above and beside one another without the black bars, which are a part of them, and how
    many pictures there are."""
    lines, count = [np.zeros(size, np.uint8) for size in (HIGH, WIDE)], 0
    for bright, *_ in pictures(path):
        lines = [np.maximum(line, bright.max(axis)) for line, axis in zip(lines, (1, 0))]
        count += 1
    shape = []
    for line, most in zip(lines, (moviebank.HIGH, moviebank.WIDE)):
        there = np.flatnonzero(line > BLACK)
        # It stays in the middle. A little of a full picture is lost at the top and at the bottom, as on any television.
        far = len(line)//2-min(there[0], len(line)-1-there[-1]) if len(there) else 1
        shape.append(min(most//SIDE, -(-far*2//SIDE)))
    return *shape, count


def cut(planes, rows, columns):
    """The middle of a picture, with so many squares."""
    top, left = (HIGH-SIDE*rows)//2, (WIDE-SIDE*columns)//2
    return [plane[top//part:HIGH//part-top//part, left//part:WIDE//part-left//part] for plane, part in zip(planes, (1, 2, 2))]


def sound(path):
    """Both sides of the sound, at the rate of a song. It runs as much faster as the pictures do."""
    raw = subprocess.run(_ffmpeg(path, "-map", "0:a:0", "-af", f"aresample=44100,asetrate={SPEED},aresample={songbank.RATE}", "-ac", "2",
                                 "-f", "s16le"), stdout=subprocess.PIPE, creationflags=NO_WINDOW, check=True).stdout
    return np.frombuffer(raw, "<i2").reshape(-1, 2)


# ---------------------------------------------------------------- package

def write(package, data):
    """Put the movies into a v19 package. Returns what each one is like."""
    root, data = Path(package).resolve(strict=True), Path(data).resolve(strict=True)
    require(not (root/moviebank.FOLDER).exists(), "the package has its movies already")
    base = json.loads(local(root, "diagnostics/course.manifest.json").read_bytes())
    require(digest(local(data, visuals.STREAM).read_bytes()) == base["sha256"][visuals.STREAM],
            "select the game data that the package was built from")
    found, scenes = files(data), told(convert.unpack(local(data, "FrontEnd/FrontB.lzc").read_bytes()))
    require(found, "the game data has no movies")
    titles = {event["id"]: event["title"] for event in json.loads(local(root, career.FILE).read_bytes())["events"]}
    rows, facts = plan(found, scenes, titles), []

    def read():
        for name, title, place, events in rows:
            path = found[name]
            many, before, heard = inside(path.read_bytes())
            high, wide, count = window(path)
            require(count and count in (many, before), f"FFmpeg finds {count} of {many} pictures in {path.name}")
            facts.append(dict(file=path.name, plays=place or [f"{event} {when}" for event, when in events] or "from its page"))
            letters = "".join(c if c in songbank.LETTERS else " " for c in (title or path.stem).upper())[:moviebank.TITLE-1]
            yield Movie(letters, (cut(planes, high, wide) for planes in pictures(path)), sound(path) if heard else None, place, events)
    notes = moviebank.keep(root, digest(local(root, "nsfu.images.json").read_bytes()), read())
    return [note | fact for note, fact in zip(notes, facts)], sorted(set(scenes)-set(found))


def sheet(package, row, count=5):
    """Some pictures of a movie as the board shows them, side by side."""
    parts = list(moviebank.parts((Path(package)/moviebank.FOLDER/f"{row['sha256']}.bin").read_bytes()))
    strip = np.zeros((HIGH, (WIDE+8)*count-8, 3), np.uint8)
    top, left = (HIGH-SIDE*row["rows"])//2, (WIDE-SIDE*row["columns"])//2
    for i in range(count):
        part = parts[(2*i+1)*len(parts)//(2*count)]
        strip[top:HIGH-top, (WIDE+8)*i:][:, left:WIDE-left] = moviebank.shown(part, row["columns"], row["rows"])
    return strip


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, type=Path, help="a v19 package with a garage")
    parser.add_argument("--data", required=True, type=Path, help="the folder with the PC game's data")
    parser.add_argument("--pictures", type=Path, help="a new folder for some pictures of every movie")
    args = parser.parse_args()
    if args.pictures:
        args.pictures.mkdir(parents=True)
    notes, missing = write(args.package, args.data)
    for note in notes:
        print(json.dumps(note))
    print(json.dumps(dict(movies=len(notes), minutes=round(sum(note["seconds"] for note in notes)/60, 1),
                          megabytes=round(sum(note["megabytes"] for note in notes), 1), missing=missing)))
    if args.pictures:
        from PIL import Image
        base = digest((args.package/"nsfu.images.json").read_bytes())
        for i, row in enumerate(moviebank.load(args.package, base)["movies"]):
            Image.fromarray(sheet(args.package, row)).save(args.pictures/f"{i+1:02}.png")


if __name__ == "__main__":
    main()
