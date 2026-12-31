# SPDX-License-Identifier: Apache-2.0
"""The papers of the career: its four rankings, the magazines, the records of the tracks, and the credits.

All names, places and texts come from the player's own game data. How they are stored and what they mean follows Michael
Malura's re-nfsu: engine/assets/character_roster.cpp, engine/assets/track_data.cpp, engine/frontend/credits_screen.cpp,
engine/game/career.cpp and engine/game/magazines.cpp. See NOTICE. The changes are listed in docs/papers.md.

    python -B scripts/papers.py --package <v19 package> --data <data> [--pictures <new folder>]

covers.py makes the covers of the magazines. --pictures shows them, with a box in the place of the car.
src/papers.h has the rules for the guest. The functions at the end of this file have them once more, for the tests.
"""
import argparse
import json
from math import ceil
from pathlib import Path
import struct
import unicodedata

if __package__:
    from . import career as story, convert, covers as fronts, instruments
    from .convert import require
    from .garage import digest, local
else:
    import career as story
    import convert
    import covers as fronts
    import instruments
    from convert import require
    from garage import digest, local

FOLDER = "papers"
RACERS, PLACES, PAGES = 64, 10, 4
NAMES, EVENTS = 12, 44            # Bytes of a racer and of an event's four lists in the game.
LISTS = 0, 30, 10, 20             # Where the list of each page starts in them. The tenth place comes first.
MODES = "circuit", "drag", "drift", "sprint"  # What the pages rank, if no event tells it.
RANKED = 6                        # The kind of the events that give the player a place.
RACES, ISSUES = 11, 23            # Magazines that an event brings, and all but the four for races on the internet.
TASKS = dict(parts=11, star=14, looks=15, records=19)  # The first one of each kind behind them.
RECORDS = "drag", "circuit", "drift", "sprint"
NAME, TEXT = 0x8ecb3336, 0x38208033     # The keys of the first name and text of a magazine for an event,
TASK_NAME, TASK_TEXT = 0x937e640e, 0x3cd3b10b  # and of one for a task. The names of these texts are unknown.
SWAPPED = {2: (TASK_NAME, 13)}    # The game has exchanged two names.
CREDITS, LEFT_OUT = 1000, range(766, 782)
HEADS = {"$HEADERBIG$": 3, "$HEADERSMALL$": 2}
PLAIN, SPACE = 1, 0
SECTOR, COURSES = 2048, 64
COLUMN = 470                      # Pixels for a line of the credits.
TITLE, ABOUT, LINES = 32, 160, 3  # Bytes for a title and a text, and its lines.
MOST = 24                         # Sectors of credits.
HEAD = struct.Struct("<4s2HI4x4B")
ISSUE = struct.Struct(f"<{TITLE}s{ABOUT}s")
COVER = struct.Struct("<I12hI")
BYTES = HEAD.size+NAMES*RACERS+(PLACES*PAGES+3)*story.SLOTS+4*COURSES+(ISSUE.size+COVER.size)*ISSUES  # Of the whole table. The covers are at its end.
# The port comes first.
OWN = ((3, "NSFU-BH"), (1, "FOR THE BOOTHUSH BOARD IDEA-0002"), (0, ""), (2, "BUILT ON RE-NFSU"), (1, "MICHAEL MALURA"), (0, ""),
       (2, "FILE FORMATS LEARNED FROM THE NOTES OF"), (1, "CALIKO06"), (0, ""), (3, "THE ORIGINAL GAME"), (0, ""))


def plain(text):
    """The text in letters that the guest can print, without accents."""
    text = text.translate({0xdf: "ss", 0xd8: "O", 0xf8: "o", 0xc6: "AE", 0xe6: "ae", 0x152: "OE", 0x153: "oe", 0x141: "L", 0x142: "l", 0xd0: "D",
                           0x2018: "'", 0x2019: "'", 0x2013: "-", 0x2014: "-", 0xa9: "(C)", 0xae: "", 0x2122: ""})
    return story.clean("".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))).replace("%", "")


def numbered(first, number):
    """The key of a text whose name ends with a number, from the key of the one with the number 1."""
    return convert.solid_key(str(number).encode("ascii"), (first-ord("1"))*pow(33, -1, 1 << 32) % (1 << 32))


def roster(front):
    """The names of the racers, and for each event the four lists with the first place first."""
    for tag, start, end in convert.chunks(front, recursive=True):
        if tag != 0x34a03:
            continue
        require(end-start >= RACERS*NAMES+story.SLOTS*EVENTS, "the rankings are too short")
        names = [plain(name.split(b"\0")[0].decode("latin-1")) if number == i else "" for i, (number, name) in
                 enumerate(struct.iter_unpack("<I8s", front[start:start+RACERS*NAMES]))]
        rows = [front[at+4:at+EVENTS] for at in range(start+RACERS*NAMES, start+RACERS*NAMES+story.SLOTS*EVENTS, EVENTS)]
        lists = [[list(row[first:first+PLACES][::-1]) for first in LISTS] for row in rows]
        require(all(racer < RACERS for row in lists for page in row for racer in page), "an unknown racer in the rankings")
        return names, lists
    raise ValueError("no rankings in this game data")


def ranked(front):
    """For each event that gives a place its page, that place and what kind of race it is, and the magazine of each event."""
    issues = {convert.solid_key(f"MAGAZINE_RACE_{number+1}".encode("ascii")): number for number in range(RACES)}
    ranks, brings = {}, {}
    for tag, start, end in convert.chunks(front, recursive=True):
        if tag != 0x34a02:
            continue
        for at in range(start, end-story.RECORD+1, story.RECORD):
            number, kind, mode = struct.unpack_from("<3I", front, at)
            page, place = struct.unpack_from("<2h", front, at+0x34)
            if kind == RANKED and 0 <= page < PAGES and 1 <= place <= PLACES:
                ranks[number] = page, place, story.MODES[mode]
            for i in range(struct.unpack_from("<I", front, at+0x74)[0]):
                what, value = struct.unpack_from("<2I", front, at+0x38+12*i)
                if what == 1 and value in issues:
                    brings[number] = issues[value]
    return ranks, brings


def pages(ranks):
    """What each page ranks. The events that belong to it say so."""
    found = []
    for page in range(PAGES):
        kinds = [mode for where, _, mode in ranks.values() if where == page]
        found.append(max(sorted(set(kinds)), key=kinds.count) if kinds else None)
    left = [mode for mode in MODES if mode not in found]
    return [mode or (left.pop(left.index(MODES[page])) if MODES[page] in left else left.pop(0)) for page, mode in enumerate(found)]


def records(raw):
    """What to beat on each course: ticks of 1/60 s, or the points in a lap of a drift track."""
    found = {}
    for tag, start, end in convert.chunks(raw, recursive=True):
        if tag != 0x34201:
            continue
        require((end-start) % 0xfc == 0, "bad list of tracks")
        for at in range(start, end, 0xfc):
            track, = struct.unpack_from("<h", raw, at+0x6c)
            for back in (0, 1):
                time, = struct.unpack_from("<f", raw, at+0x80-4*back)
                points, = struct.unpack_from("<i", raw, at+0x88-4*back)
                goal = points//4 if 1300 < track < 1400 else ceil(.06*time) if 0 < time < 36e5 else 0
                if goal > 0:
                    found[str(track+convert.BACKWARD*back)] = goal
    return found


def magazines(language, among):
    """The title and the text of each magazine."""
    def text(key, longest):
        return plain((instruments.string(language, key, longest, among) or "").replace("^", " "))

    found = []
    for issue in range(ISSUES):
        name, about, number = (NAME, TEXT, issue+1) if issue < RACES else (TASK_NAME, TASK_TEXT, issue-RACES+1)
        title, lines = text(numbered(*SWAPPED.get(issue, (name, number))), 256), wrap(text(numbered(about, number), 1024), 560)
        while len(title) >= TITLE:
            title = title.rpartition(" ")[0] or title[:TITLE-1]
        found.append(dict(title=title or f"MAGAZINE {issue+1}", text=lines[:LINES]))
    return found


def wrap(text, column):
    """Break a text into lines of so many pixels."""
    lines, width = [], 0
    for word in text.split():
        size = sum(map(story.advance, word))
        if lines and width+5+size <= column:
            lines[-1] += " "+word
            width += 5+size
        else:
            lines.append(word)
            width = size
    return lines


def credits(language, among):
    """The lines of the credits, each with its size."""
    found = []
    for number in range(CREDITS):
        text = None if number in LEFT_OUT else instruments.string(language, f"CREDITS_LINE_{number:05}", 512, among)
        if text is None:
            continue
        size = next((size for head, size in HEADS.items() if text.startswith(head)), PLAIN)
        for head in HEADS:
            text = text.removeprefix(head)
        found += [[size, line] for line in wrap(plain(text), COLUMN//(2 if size == 3 else 1))] or [[SPACE, ""]]
    return found


def read(data):
    """The papers of the PC game in the given folder."""
    data = Path(data).resolve(strict=True)
    front, raw = (convert.unpack((data/name).resolve(strict=True).read_bytes()) for name in ("FrontEnd/FrontB.lzc", "Global/GLOBALB.BUN"))
    language = instruments._language(data)
    among = instruments.texts(language)
    names, lists = roster(front)
    ranks, brings = ranked(front)
    return dict(racers=names, modes=pages(ranks), lists=lists, ranks={str(event): list(row[:2]) for event, row in ranks.items()},
                issues={str(event): issue for event, issue in brings.items()}, magazines=magazines(language, among),
                records=records(raw), credits=credits(language, among))


def check(papers):
    """Refuse what the guest cannot hold."""
    require(len(papers["racers"]) == RACERS and all(len(name) < NAMES and name.isascii() for name in papers["racers"]), "the names of the racers")
    require(sorted(papers["modes"]) == sorted(MODES), "the pages of the rankings")
    require(len(papers["lists"]) == story.SLOTS and all(len(row) == PAGES and all(len(page) == PLACES and all(0 <= racer < RACERS for racer in page)
            for page in row) for row in papers["lists"]), "the rankings")
    require(all(0 <= int(event) < story.SLOTS and 0 <= page < PAGES and 1 <= place <= PLACES for event, (page, place) in papers["ranks"].items()),
            "the places that events bring")
    require(all(0 <= int(event) < story.SLOTS and 0 <= issue < RACES for event, issue in papers["issues"].items()) and
            len(set(papers["issues"].values())) == len(papers["issues"]), "the magazines that events bring")
    require(len(papers["magazines"]) == ISSUES and all(0 < len(row["title"]) < TITLE and len(row["text"]) <= LINES and
            len("\n".join(row["text"])) < ABOUT for row in papers["magazines"]), "the texts of the magazines")
    require(all(0 < goal < 1 << 31 for goal in papers["records"].values()), "the records of the tracks")
    require(all(size in (SPACE, PLAIN, 2, 3) and line.isascii() and len(line) < 200 for size, line in papers["credits"]), "the credits")


def rolled(lines):
    """The credits as the guest reads them: the size of each line, its letters and a zero. Another zero is the end."""
    raw = b"".join(bytes([1+size])+line.encode("ascii")+b"\0" for size, line in lines)+b"\0"
    require(len(raw) <= MOST*SECTOR, "the credits are too long")
    return raw.ljust(-(-len(raw)//SECTOR)*SECTOR, b"\0")


def pack(papers, courses, roll, sectors=None):
    """The table of src/papers.h. courses are their numbers in the order of the disc, roll is the first sector of the credits and how
    many there are, and sectors are the first ones of the covers, or zero for a magazine without one."""
    check(papers)
    none, codes = [story.NEVER]*story.SLOTS, [story.EVENTS[mode] for mode in papers["modes"]]
    page, place, issue = list(none), list(none), list(none)
    for event, row in papers["ranks"].items():
        page[int(event)], place[int(event)] = row
    for event, number in papers["issues"].items():
        issue[int(event)] = number
    return HEAD.pack(b"NHN1", ISSUES, roll[1], roll[0], *codes)+b"".join(name.encode("ascii").ljust(NAMES, b"\0") for name in papers["racers"])+\
        bytes(racer for row in papers["lists"] for page_ in row for racer in page_)+bytes(page+place+issue)+\
        struct.pack(f"<{COURSES}I", *(papers["records"].get(str(course), 0) for course in courses), *[0]*(COURSES-len(courses)))+\
        b"".join(ISSUE.pack(row["title"].encode("ascii"), "\n".join(row["text"]).encode("ascii")) for row in papers["magazines"])+\
        b"".join(COVER.pack(first, *cover["turn"], cover["light"]) if cover and first else bytes(COVER.size)
                 for first, cover in zip(sectors or [0]*ISSUES, papers.get("covers") or [None]*ISSUES))


def table_of(raw):
    """What the guest finds in the table."""
    _, _, sectors, first, *modes = HEAD.unpack_from(raw)
    at, slots = HEAD.size, story.SLOTS
    names = [raw[at+NAMES*i:at+NAMES*(i+1)].rstrip(b"\0").decode("ascii") for i in range(RACERS)]
    at += NAMES*RACERS
    lists = [[list(raw[at+PLACES*(PAGES*event+page):][:PLACES]) for page in range(PAGES)] for event in range(slots)]
    at += PLACES*PAGES*slots
    page, place, issue = (raw[at+slots*i:at+slots*(i+1)] for i in range(3))
    at += 3*slots
    goals = list(struct.unpack_from(f"<{COURSES}I", raw, at))
    rows = [[text.rstrip(b"\0").decode("ascii") for text in ISSUE.unpack_from(raw, at+4*COURSES+ISSUE.size*i)] for i in range(ISSUES)]
    shots = [COVER.unpack_from(raw, at+4*COURSES+ISSUE.size*ISSUES+COVER.size*i) for i in range(ISSUES)]
    return dict(racers=names, modes=modes, lists=lists, records=goals, credits=(first, sectors),
                ranks={str(event): [page[event], place[event]] for event in range(slots) if page[event] != story.NEVER},
                issues={str(event): issue[event] for event in range(slots) if issue[event] != story.NEVER},
                magazines=[dict(title=title, text=text.split("\n") if text else []) for title, text in rows],
                covers=[dict(sector=first, turn=turn, light=light) if first else None for first, *turn, light in shots])


# ----------------------------------------------------------------- package

def keep(package, base, papers, covers=None):
    """Give a package its papers. covers are what covers.press() returns."""
    check(papers)
    folder = Path(package)/FOLDER
    folder.mkdir()
    papers = dict(papers, covers=fronts.keep(folder, covers or [None]*ISSUES))
    (folder/"index.json").write_text(json.dumps(dict(version=1, base_sha256=base, papers=papers))+"\n", encoding="utf-8")


def load(package, base):
    """The papers of a package, or None."""
    path = Path(package)/FOLDER/"index.json"
    if not path.is_file():
        return None
    index = json.loads(path.read_text("utf-8"))
    require(index["version"] == 1 and index["base_sha256"] == base, "the papers belong to another package")
    check(index["papers"])
    fronts.check(index["papers"]["covers"])
    return index["papers"]


def write(package, data, pictures=None):
    """The papers of the PC game for a package, and what there is to say about the covers. Nobody needs those to play, so the package
    goes without them if this program cannot read them."""
    root = Path(package).resolve(strict=True)
    require(not (root/FOLDER).exists(), "the package has its papers already")
    papers, covers, lost = read(data), None, []
    if pictures:
        Path(pictures).mkdir(parents=True)
    try:
        covers, lost = fronts.press(fronts.read(data), pictures)
        said = dict(covers=sum(map(bool, covers)), objects_without_a_texture=lost)
    except (ValueError, OSError, LookupError, struct.error, ArithmeticError) as error:
        said = dict(covers=0, why=f"{type(error).__name__}: {error}")
    keep(root, digest(local(root, "nsfu.images.json").read_bytes()), papers, covers)
    return papers, said


# ------------------------------------------------------------------- rules

def place(papers, won, page):
    """The player's place on a page of the rankings, or zero."""
    return min((row[1] for event, row in papers["ranks"].items() if row[0] == page and int(event) in won), default=0)


def last(career, won):
    """The event whose lists the rankings show: the last one in the table that the player has won. The final shows those of the one before it."""
    found = max((event["id"] for event in career["events"] if event["id"] in won and event["kind"] != story.SAFETY), default=0)
    return found-(found == career["final"])


def looks(level, vinyl, decal):
    """Which of the four magazines for looks a car gets. The levels are in the order of style.py: ten parts of the body, paint, tint and neon."""
    front, rear, skirts, hood, scoop, spoiler, headlights, taillights, rims, exhaust, paint, tint, neon = level
    shell, lights = [front, rear, skirts, spoiler, rims, tint, neon, vinyl], [headlights, taillights]
    return [min(*shell, hood, decal) >= 1, min(*shell, hood, decal, scoop, exhaust, paint) >= 2,
            min(*shell, *lights, scoop, exhaust, paint) >= 3 and max(hood, decal) >= 3,
            min(hood, rims, spoiler, vinyl) >= 4 and min(*shell, *lights, scoop, exhaust, paint) >= 3]


def earned(papers, won, parts, stars, four):
    """The numbers of all magazines that events, parts and looks have brought. parts are the levels of the nine parts."""
    return {issue for event, issue in papers["issues"].items() if int(event) in won} | {TASKS["parts"]+n for n in range(min(3, *parts))} | \
        ({TASKS["star"]} if stars >= 1 else set()) | {TASKS["looks"]+n for n in range(4) if four[n]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--package", required=True, type=Path, help="a v19 package with a garage")
    parser.add_argument("--data", required=True, type=Path, help="the folder with the PC game's data")
    parser.add_argument("--pictures", type=Path, help="a new folder for pictures of the covers")
    args = parser.parse_args()
    papers, said = write(args.package, args.data, args.pictures)
    print(json.dumps(dict(racers=sum(map(bool, papers["racers"])), pages=papers["modes"], events_with_a_place=len(papers["ranks"]),
                          events_with_a_magazine=len(papers["issues"]), magazines_without_a_text=sum(not row["text"] for row in papers["magazines"]),
                          records=len(papers["records"]), lines_of_credits=len(papers["credits"]), **said)))


if __name__ == "__main__":
    main()
