# SPDX-License-Identifier: Apache-2.0
"""Make the board v22 package with the in-game menu from a finished v19 package.

Its disc holds a race program with its scenery for every course, and a mesh, a
body and the tunes of every car. src/hub.h describes the layout. This step
only copies converted images, so it needs no game data.
"""
import argparse
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile

import bodywork
import build
import career as story
import cast
import garage as g
import loan
import looks as wardrobe
import movie
import moviebank
import papers as gazette
import parts
import showroom
import skins
import songbank
import soundbank
import stickers
import style as points
from garage import convert, digest, local, machine, require

BOARD = machine.BOARD22
SECTOR = 2048
DISC = "NSFU-BH.disc"
PLAY = "play.images.json"  # For the player: like the other one, but the game starts with its movies.
# The order of HubCourse.part.
PARTS = ("race.arm", "night.rgb565", "surface.vram", "city.bin", "sky.vdp2", "pictures.bin")
VIDEO, AUDIO, FILM = "dreamcast.vram_8m", "dreamcast.audio_ram_2m", "ps1.main_ram_2m"
# The sample player of v21 leaves the mix as loud as its sounds are. The tune of v19 gets twice as loud beside them.
SAMPLER, TURNS = "dreamcast.aica_arm7", "ps1.cpu_r3000a"
CHIP, MIX = "dreamcast.aica_dsp", {"dreamcast.aica_dsp": 192, "master": 2048}
# The program of the ST018 for the street ahead, and an image with this one and the one for the look back. src/swap.c exchanges
# them. It lies here in the memory of the ST018, above the stack.
STREET, STREETS, SWAP = "streets.arm", "streets.bin", 0x3fe0
CIRCUIT, DRIFT, DRAG, SPRINT = 0, 3, 4, 5  # The events of src/race.c.
COURSES = "courses"  # The folder of courses.py.
SIDES = {1302: "DriftCourse", 1201: "DragCourse"}  # Its two courses with a launcher of their own.
HEADER = "".join((g.SRC/name).read_text("utf-8") for name in ("hub.h", "looks.h"))
AT = {name: int(value, 16) for name, value in re.findall(r"#define HUB_(\w+) (0x[0-9a-f]+)u", HEADER)}
MOST = {name: int(value) for name, value in re.findall(r"HUB_(\w+)=(\d+)", HEADER)}
# The pages of all players, and behind them that of the one who plays: the Records of src/profile.h and the Extras.
SAVE = dict(target_id=g.DRAM, offset=AT["PLAYERS"], length=AT["SKIN"]-AT["PLAYERS"])
COURSE = struct.Struct(f"<8s24s3I{16*MOST['PARTS']}s{2*MOST['POINTS']}s")
CAR = struct.Struct("<12sI16s16s16s16s16s")
SHORTEST = 24  # Sectors. The street in view and the mirror reach 17.
# The loads behind the cars, as in HubCatalogue.
MORE = "career", "briefings", "looks", "room", "room", "room", "cast", "style", "makers", "sounds", "songs", "movies", "papers"
INDEX = 16+COURSE.size*MOST["COURSES"]+CAR.size*MOST["CARS"]+16*len(MORE)


def behind(name):
    """Where the catalogue has one of these loads."""
    return INDEX-16*(len(MORE)-MORE.index(name))


class Package:
    """The profiles of a v19 package. Every image is checked when it is read."""
    def __init__(self, root):
        self.root = Path(root).resolve(strict=True)
        base = local(self.root, "nsfu.images.json").read_bytes()
        self.manifest = json.loads(base)
        lock = machine.lock_data(local(self.root, machine.BOARD19+".lock.json"), machine.BOARD19)
        require(self.manifest["board_id"] == machine.BOARD19 and
                self.manifest["board_lock_sha256"] == lock["lock_sha256"], "expected a v19 package")
        self.index = machine.read(local(self.root, "garage/index.json"))
        require(self.index["board"] == machine.BOARD19 and self.index["base_sha256"] == digest(base),
                "the garage belongs to another package")
        self.more = dict(titles={}, profiles={})
        if (self.root/COURSES).is_dir():
            self.more = machine.read(local(self.root, COURSES+"/index.json"))
            require(self.more["base_sha256"] == digest(base), "the other courses belong to another package")
        self.blocks = bodywork.load(self.root, digest(base))
        require(not self.blocks or set(self.blocks) == set(self.index["cars"]), "some cars have no blocks")
        self.rides = cast.load(self.root, digest(base))
        self.vinyls = skins.load(self.root, digest(base))
        require(not self.vinyls or (self.blocks and (self.root/wardrobe.FILE).is_file()), "vinyls need cars of blocks and their inks")
        self.stickers = stickers.load(self.root, digest(base))
        require(not self.stickers or self.vinyls, "stickers need cars with vinyls")
        self.sounds = soundbank.load(self.root, digest(base))
        self.songs = songbank.load(self.root, digest(base))
        self.movies = moviebank.load(self.root, digest(base))
        self.papers = gazette.load(self.root, digest(base))
        self.prizes = points.prizes(self.vinyls) if (self.root/points.FILE).is_file() else []
        self.colors = machine.read(local(self.root, wardrobe.FILE)) if (self.root/wardrobe.FILE).is_file() else {}
        self.lost = []  # What the car on loan of the career would wear, had the disc a place for it.
        self.slots = [row["path"] for row in self.manifest["images"]]
        self.fixed = {row["path"]: row["sha256"] for row in self.manifest["images"]
                      if row["path"] not in (*PARTS, "gear.bin", "mesh.pvr")}

    def profile(self, name):
        """The images of a profile by their name in the package."""
        path = local(self.root, name)
        raw = path.read_bytes()
        index = {"garage": self.index, COURSES: self.more}.get(path.parent.name)
        require(index is None or digest(raw) == index["profiles"].get(path.name), f"altered profile {name}")
        rows = json.loads(raw)["images"]
        require(len(rows) == len(self.slots)+2, f"unexpected image map in {name}")
        images = {slot: dict(row, path=(path.parent/row["path"]).resolve(strict=True))
                  for slot, row in zip([*self.slots, "body.bin", "tune.bin"], rows)}
        require(all(row["path"].is_relative_to(self.root) for row in images.values()), f"unsafe path in {name}")
        # The loader and the menu swap nothing else.
        require(all(images[slot]["sha256"] == key for slot, key in self.fixed.items()),
                f"{name} differs from the package in an image that stays in memory")
        return images

    def course(self, number):
        """The profile of a course, with the first car of the garage or the stock car of its launcher."""
        if number in SIDES:
            return SIDES[number]+".images.json"
        return f"garage/{self.index['cars'][0]}-{number}-0.json" if number in self.index["tracks"] else f"{COURSES}/{number}.json"

    def mixes(self, car):
        """The table of scripts/parts.py with every mix of the car's parts."""
        item = self.index["parts"][car]
        path = (self.root/"garage"/item["path"]).resolve(strict=True)
        require(path.is_relative_to(self.root), "unsafe path")
        raw = read(dict(item, path=path))
        require(len(raw) == parts.BYTES, f"the parts of {car} have another layout")
        return raw


def read(image):
    raw = image["path"].read_bytes()
    require(digest(raw) == image["sha256"], f"altered image {image['path'].name}")
    return raw


def event_of(number):
    """The event that a course was made for."""
    track = convert.source(number)[0]
    return (SPRINT if track in convert.SPRINTS else DRAG if track in convert.DRAGS else
            DRIFT if track in convert.DRIFTS else CIRCUIT)


def about(raw):
    """What a race program says about itself: its name, its event and its route."""
    start = raw.find(b"NFBH-PRG")
    require(start >= 0 and raw.find(b"NFBH-PRG", start+1) < 0, "build the v19 package again, its programs have no menu")
    name, event, count, radar = struct.unpack_from("<8s3I", raw, start+8)
    require(SHORTEST <= count <= 4096 and radar+4*count <= len(raw), "invalid route in a race program")
    return name.rstrip(b"\0").decode("ascii"), event, [struct.unpack_from("<BB", raw, radar+4*i) for i in range(count)]


def route(nodes, closed):
    """The course as at most HUB_POINTS points of a 256 by 256 picture."""
    count, points = len(nodes), min(len(nodes), MOST["POINTS"])

    def around(i):
        # The radar only has whole pixels. Average the neighbours.
        near = [nodes[(i+k) % count if closed else min(max(i+k, 0), count-1)] for k in range(-3, 4)]
        return [sum(axis)/7 for axis in zip(*near)]

    places = [around(i*count//points if closed else i*(count-1)//(points-1)) for i in range(points)]
    low, high = ([edge(axis) for axis in zip(*places)] for edge in (min, max))
    scale = 255/max(b-a for a, b in zip(low, high))
    return [tuple(round(127.5+scale*(v-(a+b)/2)) for v, a, b in zip(place, low, high)) for place in places]


class Disc:
    """Whole sectors behind the catalogue. Equal images share theirs."""
    def __init__(self, targets):
        self.targets = targets
        self.data = bytearray(-(-INDEX//SECTOR)*SECTOR)
        self.places = {}

    def load(self, raw, target, offset):
        """Store raw and return its HubLoad."""
        key = digest(raw)
        if key not in self.places:
            self.places[key] = len(self.data)//SECTOR
            self.data += raw+bytes(-len(raw) % SECTOR)
        return struct.pack("<4I", self.places[key], -(-len(raw)//SECTOR), self.targets.index(target), offset)


def text(name, size):
    raw = name.encode("ascii")
    require(0 < len(raw) < size and re.fullmatch(rb"[A-Z0-9 ./:_-]+", raw), f"unsupported name {name!r}")
    return raw


def shapes(disc, package, car):
    """The load of the list of a car's blocks. It is empty if the package has no blocks."""
    kinds, brands = package.blocks.get(car, (None, None))
    if not kinds:
        return bytes(16)
    places = {}
    for part in (part for parts in kinds for part in parts if part.get("sha256")):
        raw = read(dict(part, path=local(package.root, f"{bodywork.FOLDER}/{part['sha256']}.bin")))
        places[part["sha256"]] = struct.unpack("<2I8x", disc.load(raw, VIDEO, 0))
    return disc.load(bodywork.listed(kinds, brands, places, disc.targets.index(VIDEO)), g.DRAM, AT["SHAPES"])


def sheet(disc, package, name):
    """The first sector of a file with stickers, or zero for a car that has none."""
    if not name:
        return 0
    raw = read(dict(sha256=name, path=local(package.root, f"{stickers.FOLDER}/{name}.bin")))
    return struct.unpack("<I12x", disc.load(raw, VIDEO, 0))[0]


def vinyls(disc, package, car):
    """The load of the list of a car's vinyls and stickers. It is empty if the package has no vinyls for it."""
    found = package.vinyls.get(car)
    if not found:
        return bytes(16)

    def unlock(row):
        return points.prize(package.prizes, row["points"], row["group"]) if package.prizes else 0
    places = {}
    for name in filter(None, dict.fromkeys([found["lines"], found["wide"], *(row["sha256"] for row in found["vinyls"])])):
        raw = read(dict(sha256=name, path=local(package.root, f"{skins.FOLDER}/{name}.bin")))
        places[name] = struct.unpack("<2I8x", disc.load(raw, VIDEO, 0))
    raw, index = skins.listed(found, skins.numbered(package.vinyls), places, disc.targets.index(VIDEO), unlock), package.stickers
    more = (sheet(disc, package, index["cars"].get(car, {}).get("sha256")), sheet(disc, package, index["windows"])) if index else (0, 0)
    return disc.load(raw+stickers.tail(index, car, *more), g.DRAM, AT["VINYLS"])


def makers(disc, package, cars):
    """The load of the makers of the stickers. It is empty if the package has none."""
    if not package.stickers:
        return bytes(16)
    return disc.load(stickers.listed(package.stickers, cars, disc.targets.index(VIDEO)), g.DRAM, AT["MAKERS"])


def sounds(disc, package, cars):
    """The load of the list of all sounds. It is empty if the package has none."""
    if not package.sounds:
        return bytes(16)
    places, sizes = {}, {}
    for name, key in package.sounds["banks"].items():
        raw = read(dict(sha256=key, path=local(package.root, f"{soundbank.FOLDER}/{key}.bin")))
        places[name], sizes[name] = struct.unpack("<2I8x", disc.load(raw, AUDIO, 0)), len(raw)
    return disc.load(soundbank.listed(package.sounds, places, sizes, cars, disc.targets.index(AUDIO)), g.DRAM, AT["SOUNDS"])


def songs(disc, package):
    """The load of the list of the songs. It is empty if the package has none."""
    if not package.songs:
        return bytes(16)
    places = [struct.unpack("<2I8x", disc.load(read(dict(song, path=local(package.root, f"{songbank.FOLDER}/{song['sha256']}.bin"))), AUDIO, 0))
              for song in package.songs]
    return disc.load(songbank.listed(package.songs, places, disc.targets.index(AUDIO)), g.DRAM, AT["SONGS"])


def movies(disc, package):
    """The load of the list of the movies. It is empty if the package has none."""
    if not package.movies:
        return bytes(16)
    places = {}
    for name in dict.fromkeys(movie[part] for movie in package.movies["movies"] for part in ("sha256", "sound") if movie[part]):
        raw = read(dict(sha256=name, path=local(package.root, f"{moviebank.FOLDER}/{name}.bin")))
        places[name] = struct.unpack("<2I8x", disc.load(raw, FILM, 0))
    return disc.load(moviebank.listed(package.movies, places, disc.targets.index(FILM), disc.targets.index(AUDIO)), g.DRAM, AT["MOVIES"])


def papers(disc, package, courses):
    """The load of the rankings, magazines and records of the career. It is empty if the package has none."""
    if not package.papers:
        return bytes(16)
    credits = struct.unpack("<2I8x", disc.load(gazette.rolled([*gazette.OWN, *package.papers["credits"]]), g.DRAM, AT["CREDITS"]))
    # The covers show a car made of blocks. Behind each picture is its mask.
    covers = [struct.unpack("<I12x", disc.load(read(dict(sha256=row["sha256"], path=local(package.root, f"{gazette.FOLDER}/{row['sha256']}.bin"))), VIDEO, 0))[0]
              if row and package.blocks else 0 for row in package.papers["covers"]]
    return disc.load(gazette.pack(package.papers, courses, credits, covers), g.DRAM, AT["PAPERS"])


def career(disc, package, courses, cars):
    """The loads of the career's table and briefings. They are empty if the package cannot carry one."""
    path = package.root/story.FILE
    packed = None
    if path.is_file() and "parts" in package.index:
        table = machine.read(local(package.root, story.FILE))
        # A package of an older version does not know the car of the first event.
        lent, package.lost = loan.worn(table.get("loan") or dict(car=cars[0], parts=[]), package)
        packed = story.pack(table, list(map(str, courses)), cars, [row["key"] for row in package.rides["rivals"]], lent)
    if not packed:
        return bytes(2*16)
    table, briefings = packed
    require(AT["CAREER"]+len(table) <= AT["LOOKS"], "the career does not fit its memory")
    return disc.load(table, g.DRAM, AT["CAREER"])+disc.load(briefings, g.DRAM, AT["TEXT"])


def looks(disc, package):
    """The load of the paints, tints, neon lights and inks. It is empty if the package has none."""
    return disc.load(wardrobe.pack(package.colors), g.DRAM, AT["LOOKS"]) if package.colors else bytes(16)


def levels(package):
    """The levels that every car finds for each kind of looks: the parts of its body, then paint, tint and light."""
    cars = [[{part["level"] for part in parts} for parts in kinds[1:]] for kinds, _ in package.blocks.values()]
    return [set.intersection(*rows) for rows in zip(*cars or [[set()]*len(story.COATS)])]+[
        {row["level"] for row in package.colors.get(kind+"s", [])} for kind in wardrobe.KINDS]


def style(disc, package):
    """The load of the style points and what they are good for. It is empty if the package has none."""
    if not (package.root/points.FILE).is_file():
        return bytes(16)
    table, asked = machine.read(local(package.root, points.FILE)), {}
    if (package.root/story.FILE).is_file():
        asked = points.asked(machine.read(local(package.root, story.FILE)), table, levels(package))
    raw = points.pack(table, package.prizes, asked)
    require(AT["STYLE"]+len(raw) <= AT["MAKERS"], "the style points do not fit their memory")
    return disc.load(raw, g.DRAM, AT["STYLE"])


def others(disc, package, cars):
    """The load of the list of the other cars. It is empty if the package has none."""
    rows = [*package.rides["rivals"], *package.rides["traffic"]]
    if not rows:
        return bytes(16)
    sectors = {}
    for row in rows:
        raw = read(dict(row, path=local(package.root, f"{cast.FOLDER}/{row['sha256']}.bin")))
        require(len(raw) == cast.BYTES, "a car of another size")
        sectors[row["sha256"]], = struct.unpack("<I12x", disc.load(raw, VIDEO, 0))
    return disc.load(cast.listed(package.rides, sectors, cars, disc.targets.index(VIDEO)), g.DRAM, AT["CAST"])


def fill(disc, package):
    """Write every course and car to the disc. Returns the default images and where its parts lie."""
    index = package.index
    cars, tunes = index["cars"], index["tunes"]
    require(len(cars) <= MOST["CARS"] and tunes == list(range(len(tunes))) and len(tunes) <= MOST["TUNES"],
            "the menu cannot hold this garage")
    first = package.profile(f"garage/{cars[0]}-{index['tracks'][0]}-0.json")
    titles = index.get("titles", {})
    courses = {track: (package.profile(f"garage/{cars[0]}-{track}-0.json"), titles.get(str(track), f"CIRCUIT {track}"))
               for track in index["tracks"]}
    for number, folder in SIDES.items():
        if (package.root/f"{folder}.images.json").is_file():
            title = machine.read(local(package.root, folder+"/course.json")).get("title", folder[:-6].upper())
            courses[number] = package.profile(f"{folder}.images.json"), title
    for number, title in package.more["titles"].items():
        courses[int(number)] = package.profile(f"{COURSES}/{number}.json"), title
    require(len(courses) <= MOST["COURSES"], "too many courses for the menu")

    rows = b""
    # The images start with the first circuit. The menu goes through the others in this order.
    for number, (images, title) in sorted(courses.items()):
        name, event, nodes = about(read(images["race.arm"]))
        require(name == str(number) and event == event_of(number), f"{title} carries another event")
        points = route(nodes, event not in (DRAG, SPRINT))
        loads = b"".join(disc.load(read(images[part]), images[part]["target_id"], images[part].get("offset", 0))
                         for part in PARTS)
        rows += COURSE.pack(text(name, 8), text(title, 24), event, 8*len(nodes), len(points), loads,
                            bytes(v for point in points for v in point))
    rows = rows.ljust(COURSE.size*MOST["COURSES"], b"\0")
    for car in cars:
        fitted = [package.profile(f"garage/{car}-{index['tracks'][0]}-{tune}.json") for tune in tunes]
        body, *kit = [read(fitted[0]["body.bin"]), *(read(images["tune.bin"]) for images in fitted)]
        require(len(body) <= MOST["BODY_BYTES"] and all(len(tune) <= MOST["TUNE_BYTES"] for tune in kit),
                f"{car} does not fit its kit")
        kit = body.ljust(MOST["BODY_BYTES"], b"\0")+b"".join(tune.ljust(MOST["TUNE_BYTES"], b"\0") for tune in kit)
        mesh, blocks = fitted[0]["mesh.pvr"], shapes(disc, package, car)
        # A car of blocks needs no mesh. The first car starts with the one of the images.
        rows += CAR.pack(text(car, 12), len(tunes),
                         bytes(16) if any(blocks) else disc.load(read(mesh), mesh["target_id"], mesh["offset"]),
                         disc.load(kit, g.DRAM, AT["KIT"]),
                         disc.load(package.mixes(car), g.DRAM, AT["ROWS"]) if "parts" in index else bytes(16), blocks,
                         vinyls(disc, package, car))
    rows = rows.ljust(COURSE.size*MOST["COURSES"]+CAR.size*MOST["CARS"], b"\0")
    rows += career(disc, package, sorted(courses), cars)+looks(disc, package)
    # The garage pages have a room of their own if the car can be seen from all sides.
    rows += b"".join(disc.load(raw, VIDEO, 0) for raw in showroom.pictures()) if package.blocks else bytes(3*16)
    rows += others(disc, package, cars)+style(disc, package)+makers(disc, package, cars)+sounds(disc, package, cars)+songs(disc, package)+movies(disc, package) + \
        papers(disc, package, sorted(courses))
    head = struct.pack("<4s3I", b"NHB1", len(disc.data)//SECTOR, len(courses), len(cars))+rows
    require(len(head) == INDEX, "the catalogue has another layout")
    disc.data[:len(head)] = head
    return first, [disc.places[first[part]["sha256"]] for part in PARTS]


def session(sectors, intro=False):
    """The first HubSession: the first course and car, which the images hold. intro starts the game with its movies."""
    mesh = 0x100000
    return struct.pack(f"<4s{74+MOST['PARTS']}I", b"NHB1", *[0]*10, mesh, 0, MOST["ANY"], 0, 0, *sectors,
                       0, 0, MOST["ANY"], *[0]*(2*MOST["KINDS"]+2*MOST["RIDERS"]+5+len(soundbank.GROUPS)+5), intro, *[0]*6)


def views(tmp, flags, ahead):
    """Both programs of the ST018, in the order of src/board.h, and the routine that exchanges them."""
    room = (AT["STREETS_END"]-AT["STREETS"])//2
    back = g.compile_guest(tmp, "streets", [*flags, "-DNSFU_PACK", "-DNSFU_BACK", "-Oz"], room)
    require(len(ahead) <= room, "the street program does not fit its memory")
    return b"".join(raw.ljust(room, b"\0") for raw in (ahead, back)), g.compile_guest(tmp, "swap", flags, 0x4000, SWAP)


def prepare(package, out, boothush, exe=None, shortcut=None):
    package, bh, out = Package(package), Path(boothush).resolve(strict=True), Path(out).resolve()
    require(not out.is_relative_to(package.root) and
            (not out.is_relative_to(g.ROOT) or out.is_relative_to(g.ROOT/"out")), "choose a separate private folder")
    contract = machine.contract(bh, BOARD)
    require(contract["board_lock_sha256"] == machine.PINS[BOARD], "BootHush has another v22 board")
    out.mkdir(parents=True)
    (out/"diagnostics").mkdir()
    disc = Disc(contract["guest_abi"]["media_targets"])
    images, sectors = fill(disc, package)
    # Like the race programs, the loader is compiled for v19. The later boards only add to it.
    flags = g.board_flags(machine.contract(bh, machine.BOARD19)["guest_abi"], True)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        loader = g.compile_guest(Path(tmp), "loader", flags, AT["SESSION"], AT["LOADER"])
        streets, swap = views(Path(tmp), flags, read(images[STREET]))
    mix = package.manifest["mix_q8"]
    manifest = dict(schema_version="boothush.guest_images.v1", board_id=BOARD, board_lock_sha256=machine.PINS[BOARD],
                    images=[], mix_q8=mix | MIX)
    # The gearbox reads the shift points of the car on display. The bass comes from the sample player here, and the
    # R3000A also plays movies.
    fresh = {"gear.bin": g.gear_image(contract, None), "pulse.bin": soundbank.program(read(images["pulse.bin"]), mix[CHIP]/MIX[CHIP]),
             "turn.bin": movie.program(read(images["turn.bin"]))}
    for name, image in images.items():
        raw = fresh.get(name) or read(image)
        (out/name).write_bytes(raw)
        manifest["images"].append(dict(image, path=name, sha256=digest(raw)))
    for name, raw, target, offset in ((STREETS, streets, g.DRAM, AT["STREETS"]), ("swap.arm", swap, images[STREET]["target_id"], SWAP)):
        (out/name).write_bytes(raw)
        manifest["images"].append(dict(target_id=target, offset=offset, path=name, sha256=digest(raw)))
    (out/DISC).write_bytes(disc.data)
    manifest.update(media=dict(path=DISC, sha256=digest(disc.data)), save=SAVE)
    start = []
    for name, intro in (("hub.bin", False), ("play.bin", True))[:1+bool(package.movies)]:
        raw = loader.ljust(AT["SESSION"]-AT["LOADER"], b"\0")+session(sectors, intro)
        (out/name).write_bytes(raw)
        start.append(dict(target_id=g.DRAM, offset=AT["LOADER"], path=name, sha256=digest(raw)))
    if package.movies:
        build.dump(out/PLAY, dict(manifest, images=[*manifest["images"], start[1]]))
    manifest["images"].append(start[0])
    for name in ("events.json", "drift.json", "metro.json", "records.json"):
        shutil.copyfile(local(package.root, "diagnostics/"+name), out/"diagnostics"/name)
    labels = machine.read(local(package.root, "dashboard.json"))
    # The menu and a movie have no steps of a race. So the panel looks at the pictures of the ARM60, JOB->frame of src/board.h.
    labels["3do.cpu_arm60"].update(monitor=f"{g.DRAM}:0x180060:4")
    jobs = ["car sounds"]*bool(package.sounds)+["songs"]*bool(package.songs)
    if jobs:
        labels[SAMPLER].update(role=" + ".join([*jobs, "bass"][:2]).capitalize())
    if package.movies:
        labels[TURNS].update(role="Cornering + movies")
    if package.sounds:
        # It answers the race program in every picture, and the clock of the tune only while that plays.
        desk, report = (f"{AUDIO}:0x{soundbank.AT[name]:x}:4" for name in ("DESK", "REPORT"))
        labels[SAMPLER].update(depends="ARM60", request=desk, monitor=report, reply=report)
    (out/"dashboard.json").write_text(json.dumps(labels, indent=2)+"\n", encoding="utf-8")
    build.finish(bh, machine.executable(bh, exe), out, manifest, True, shortcut, drives=False)
    import tour
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        tours = tour.record(out, package.root, Path(tmp))
    build.checksums(out)
    sides = sum((package.root/f"{folder}.images.json").is_file() for folder in SIDES.values())
    return dict(courses=len(package.index["tracks"])+sides+len(package.more["titles"]),
                cars=len(package.index["cars"]), disc_bytes=len(disc.data), not_on_loan=package.lost, tour_seconds=tours,
                manifest=str(out/"nsfu.images.json"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, type=Path, help="a v19 package with its garage")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--boothush", type=Path, default=machine.default_root())
    parser.add_argument("--exe", type=Path)
    parser.add_argument("--shortcut", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(prepare(args.package, args.out, args.boothush, args.exe, args.shortcut), indent=2))
    except (OSError, KeyError, ValueError, struct.error, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
