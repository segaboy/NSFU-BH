# SPDX-License-Identifier: Apache-2.0
"""Drive the menu of a v20 package and compare what it switches with its disc and the v19 package.

Each case boots the board, replays keys and stops in the middle of a race or a
menu page. The board's memories then show whether the claim holds. The player's
Circuit.sav is never touched.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter

import garage as g
import hub
import nsfu_machine as machine
import parts
from chassis import Levels
from replay import FIELD_NAMES, FIELDS, METRO_FIELDS, METRO_NAMES, NO_WINDOW, dump, require

GAS, BRAKE, LEFT, RIGHT, PAUSE, NITRO, SPACE = 1, 2, 4, 8, 64, 128, 512
UP, DOWN = GAS, BRAKE
CIRCUIT, ATTACK, KNOCKOUT, DRIFT, DRAG, SPRINT = range(6)
STATE = FIELDS+METRO_FIELDS
SESSION = """magic boots frames late racing course wanted event pro car tune mesh mesh_car kit_car fitted
error""".split()
RECORDS = 256
# What a dedicated build may show otherwise: times in microseconds, and the
# wind streaks, whose generator runs freely from power on.
CLOCKS = {"render_us", "max_us", "sim_us", "wind"}
# These change while a frame is drawn. The totals also hold the last picture of a menu.
DRAWN = {"visible", "reply", "alerts", *(f"{name}_tri" for name in METRO_NAMES)}
TOTALS = {"four_frames", "intersections", "wet_lights", "sidewalks", "returns", *(f"{name}_frames" for name in METRO_NAMES)}
# These count from the start of a program.
STEPS = {"request", "reply", "frame", "tick"}
FIRST = 100000  # The first frame of a program that boots the board, in microseconds.
LEAD = 30000  # From the start of a program to its first frame.
COUNTDOWN = 81  # Frames from a restart to GO.
RACING, RESULTS = 2, (4, 5)  # Phases.
GEARBOX = "nes.mmc5_exram_1k", 0xf0  # The five shift points that front_gears of src/front.h writes.
DRIVES = hub.COURSES+"/drives.json"  # Which courses the drives of courses.py belong to, and how long they are.


def tap(key, times=1):
    """Press and release a key. Every number in a list of steps is a 30 Hz frame."""
    return [(key, 2), (0, 2)]*times


def step(count):
    return tap(RIGHT if count > 0 else LEFT, abs(count))


BOOT = [(0, 15)]
OPEN_RACE = tap(SPACE)
OPEN_GARAGE = tap(DOWN)+tap(SPACE)
LEAVE = tap(PAUSE)+[(0, 4)]+tap(SPACE)+[(0, 4)]  # From a race to its menu page.


def start(events=0, tracks=0, turn=0):
    """From START on the race page: move three choices by some places and start."""
    return tap(UP, 5)+step(events)+tap(DOWN)+step(tracks)+tap(DOWN)+step(turn)+tap(DOWN, 3)+tap(SPACE)


def fit(cars, tunes):
    """From the garage page to the race page with another car, which takes a moment to load."""
    return step(cars)+[(0, 30)]+tap(DOWN)+step(tunes)+tap(DOWN, 3)+tap(SPACE)


def assemble(levels):
    """From the garage page to the race page with a mix of parts for a car that had stock ones."""
    # The smallest bottle of nitrous is always on board.
    counts = levels._replace(nitrous=max(0, levels.nitrous-1))
    return (tap(DOWN, 2)+tap(SPACE)+[press for count in counts for press in tap(RIGHT, count)+tap(DOWN)] +
            [(0, 10)]+tap(PAUSE)+tap(DOWN, 2)+tap(SPACE))


class Game:
    """A v20 package, its disc catalogue and the v19 package that it came from."""
    def __init__(self, package, original=None):
        self.root = Path(package).resolve(strict=True)
        self.manifest = machine.read(self.root/"nsfu.images.json")
        require(self.manifest["board_id"] == machine.BOARD20, "expected a v20 package")
        lock = machine.lock_data(self.root/(machine.BOARD20+".lock.json"), machine.BOARD20)
        self.targets = lock["guest_abi"]["media_targets"]
        self.disc = self.root/self.manifest["media"]["path"]
        self.original = original and Path(original).resolve(strict=True)
        raw = self.read(0, -(-hub.INDEX//hub.SECTOR))
        magic, self.sectors, courses, cars = struct.unpack_from("<4s3I", raw)
        require(magic == b"NHB1" and self.sectors*hub.SECTOR == self.disc.stat().st_size, "invalid disc")

        def loads(blob):
            return [dict(zip(("lba", "sectors", "target", "offset"), row)) for row in struct.iter_unpack("<4I", blob)]

        self.courses, self.cars = [], []
        for i in range(courses):
            name, title, event, metres, _, parts, _ = hub.COURSE.unpack_from(raw, 16+i*hub.COURSE.size)
            self.courses.append(dict(name=name.rstrip(b"\0").decode(), title=title.rstrip(b"\0").decode(),
                                     event=event, metres=metres, parts=loads(parts)))
        for i in range(cars):
            at = 16+hub.MOST["COURSES"]*hub.COURSE.size+i*hub.CAR.size
            name, tunes, *blobs = hub.CAR.unpack_from(raw, at)
            self.cars.append(dict(name=name.rstrip(b"\0").decode(), tunes=tunes,
                                  **{key: loads(blob)[0] for key, blob in zip(("mesh", "kit", "mixes"), blobs)}))

    def read(self, lba, sectors):
        with self.disc.open("rb") as file:
            file.seek(lba*hub.SECTOR)
            return file.read(sectors*hub.SECTOR)

    def windows(self, load, part=""):
        """Places in memory that hold a loaded image, with the bytes that belong there."""
        raw = self.read(load["lba"], load["sectors"])
        if part == "surface.vram":
            # The first 640 columns are the picture. The texture pages lie to the right.
            spans = [(2048*y+1280, 768) for y in range(20, 512, 60)]
        else:
            # A race program changes the variables at its end.
            size = len(raw)*3//4 if part == "race.arm" else len(raw)
            spans = [(size*i//8 & ~255, 1024) for i in range(8)]
        return [(self.targets[load["target"]], load["offset"]+at, raw[at:at+size]) for at, size in spans]

    def scenery(self, course):
        return [w for part, load in zip(hub.PARTS, self.courses[course]["parts"]) for w in self.windows(load, part)]

    def forward(self, event):
        """The courses of a kind of event in the direction that the menu shows first."""
        return [i for i, row in enumerate(self.courses) if row["event"] == event and row["name"][0] == "1"]

    def dedicated(self, course, car=0, tune=0):
        """The manifest of the same race in the v19 package."""
        row = self.courses[course]
        side = hub.SIDES.get(int(row["name"]))
        if side:
            return side+".images.json"
        name = f"{hub.COURSES}/{row['name']}.json"
        return name if (self.original/name).is_file() else f"garage/{self.cars[car]['name']}-{row['name']}-{tune}.json"


class Run:
    """One boot of the board, stopped after its keys."""
    def __init__(self, package, manifest, events, until, folder, expected=(), save=None):
        board_id = machine.read(package/manifest)["board_id"]
        dump(folder/"keys.json", dict(schema_version="boothush.input_replay.v1", events=[
            dict(device_id="board.play_controls", pin="buttons", time_ns=round(1000*us), value=value)
            for us, value in events]))
        inspect = [("3do.dram_2m", 0x180000, 4*len(STATE)), ("3do.dram_2m", 0x18a000, 4096),
                   ("3do.dram_2m", 0x181000, 4096), ("3do.dram_2m", 0x187000, 160), ("3do.dram_2m", 0x1a0000, 4*RECORDS),
                   ("3do.dram_2m", hub.AT["SESSION"], 4*(len(SESSION)+len(hub.PARTS))),
                   *((bank, at, len(raw)) for bank, at, raw in expected)]
        cmd = [package/machine.CLI, "--machine", "custom", "--board", machine.board_file(package, board_id+".lock.json"),
               *machine.strict_args(board_id), "--images", package/manifest, "--input", folder/"keys.json",
               "--ticks", str(round(80*until)+10**7), "--until-us", str(round(until)), "--timeout-ms", "900000",
               "--check-stream", *(["--save-file", save] if save else [])]
        for bank, at, size in inspect:
            cmd += ["--inspect-bank", f"{bank}:0x{at:x}:{size}"]
        began = perf_counter()
        done = subprocess.run(list(map(str, cmd)), cwd=package, capture_output=True, timeout=930, creationflags=NO_WINDOW)
        self.wall = perf_counter()-began
        require(done.returncode == 0, f"BootHush exit {done.returncode}: {(done.stderr or done.stdout)[:400]}")
        self.report = json.loads(done.stdout)
        require(self.report["status"] == "guest_time_limit", f"unexpected end: {self.report['status']}")
        state, stamps, costs, event, records, session, *found = [
            bytes.fromhex(row["bytes"]) for row in self.report["inspections"]]
        self.state = dict(zip(STATE, struct.unpack(f"<{len(STATE)}i", state)))
        self.stamps = [us for us, in struct.iter_unpack("<I", stamps) if us]
        self.costs = [us for us, in struct.iter_unpack("<I", costs) if us]
        self.event = struct.unpack("<40i", event)
        self.records = struct.unpack(f"<{RECORDS}I", records)
        words = struct.unpack(f"<{len(SESSION)+len(hub.PARTS)}I", session)
        self.session = dict(zip(SESSION, words), have=words[len(SESSION):])
        self.missing = [(bank, hex(at)) for (bank, at, raw), seen in zip(expected, found) if raw != seen]
        self.drive = self.report["devices"].get("board.media_drive")
        self.events, self.until = events, until


def moment(frame):
    """When a program that boots the board shows a frame, in microseconds."""
    return FIRST+frame*1e5/3


def schedule(steps, frame=0):
    """Buttons with their times, each just before the frame that reads them, and the frame after the last step."""
    events = []
    for value, frames in steps:
        events.append((moment(frame)-15000, value))
        frame += frames
    return events, frame


def play(game, steps, folder, expected=(), save=None, package=None):
    """Replay steps from power on and stop at the end of the last one, when the frame's work is done."""
    events, frame = schedule(steps)
    folder.mkdir()
    run = Run(package or game.root, "nsfu.images.json", events, moment(frame)+30000, folder, expected, save)
    state, session = run.state, run.session
    require(not state["fault"], f"guest fault {state['fault']}")
    if session["magic"]:
        published = session["frames"]+state["frame"]
        require(run.report["video"]["published_frames"] == published, "a picture is missing")
        require(session["late"] == state["late"] == 0, "a frame came late")
    return run


def recorded(path, began, seconds):
    """A recorded drive as it runs in a race that began at another time."""
    events = [(began+event["time_ns"]/1000-FIRST, event["value"]) for event in json.loads(path.read_bytes())["events"]]
    return [(us, value) for us, value in events if us < began+seconds*1e6]


def started(run):
    """How many frames into its program a running race began, and that moment in microseconds."""
    before = run.state["request"]-COUNTDOWN-run.state["elapsed"]//2
    return before, run.stamps[0]-LEAD+round(before*1e5/3)


def twin(game, run, manifest, folder):
    """The same drive in a dedicated v19 build must give the same race, to the last bit."""
    before, began = started(run)
    held = [value & ~SPACE for us, value in run.events if us <= began]
    events = [(0, held[-1])]+[(us-began+FIRST, value) for us, value in run.events if us > began]
    folder.mkdir()
    other = Run(game.original, manifest, events, run.until-began+FIRST, folder)
    free = CLOCKS | (TOTALS | STEPS if before else set())
    # Behind a load the frames begin at other times, so the run may end while one is drawn. A frame begins 33 ms
    # after the one before, and that one waited LEAD for its place on the screen.
    if run.until-run.stamps[-1] < 1e5/3-LEAD+max(run.costs):
        free = free | DRAWN | TOTALS
    # A hit shakes the camera up on even frames of the program and down on odd ones.
    if before % 2 and run.state["shake"]:
        free = free | {"horizon", "camera_y"}
    wrong = {k: (run.state[k], other.state[k]) for k in STATE if k not in free and run.state[k] != other.state[k]}
    require(not wrong, f"the race differs from {manifest}: {wrong}")
    require(run.event == other.event, f"the event differs from {manifest}")
    return other


def on_course(game, run, course, mode, car=0, tune=0, phases=(RACING,), mix=None):
    """The race belongs to the course, and all of its images are in memory. A mix of parts takes the place of a tune."""
    entry, state = game.courses[course], run.state
    metres = 8*state["count"]
    require(run.missing == [], f"{entry['title']} is not in memory: {run.missing[:4]}")
    # A street that does not come back goes on behind its finish line.
    require(metres > entry["metres"] if mode in (SPRINT, DRAG) else metres == entry["metres"],
            f"{metres} m of street for {entry['title']}")
    require(run.session["course"] == course and state["phase"] in phases and run.event[13] == mode,
            f"not racing on {entry['title']}: {run.session} mode {run.event[13]}")
    fitted = car*hub.MOST["TUNES"]+tune if mix is None else 1 << 31 | car << 18 | mix
    require(run.session["fitted"] == fitted and run.session["mesh_car"] == car and run.session["error"] == 0,
            f"wrong car: {run.session}")
    # The drift tracks have no rivals.
    require(state["distance"] > 10*256 and (mode == DRIFT or all(state[f"{name}_frames"] for name in FIELD_NAMES[:3])),
            f"nobody races on {entry['title']}")
    result = dict(title=entry["title"], frames=state["frame"], metres=state["distance"]//256, place=state["place"],
                  checkpoint=state["checkpoint"], reads=run.drive["reads"], sectors=run.drive["sectors_read"],
                  worst_us=max(run.costs))
    if run.session["boots"] == 1:
        # From the last picture of the first program to the first one of the second.
        result["load_ms"] = round((run.stamps[0]-FIRST)/1000-(run.session["frames"]-1)*100/3)
    return result


def copy(game, folder, change):
    """A second package whose disc was altered by change(bytearray)."""
    out = folder/"copy"
    out.mkdir()
    images = [row["path"] for row in game.manifest["images"]]
    for name in (machine.CLI, machine.MACHINE, machine.BOARD20+".lock.json", *images):
        try:
            os.link(game.root/name, out/name)
        except OSError:
            shutil.copy2(game.root/name, out/name)
    raw = bytearray(game.disc.read_bytes())
    change(raw)
    (out/game.disc.name).write_bytes(raw)
    dump(out/"nsfu.images.json", dict(game.manifest, media=dict(game.manifest["media"], sha256=sha256(raw).hexdigest())))
    return out


# ------------------------------------------------------------------------ cases

def there(game, folder, seconds, other, **moves):
    """Another course with the same car. The moves lead there from the first one."""
    run = play(game, BOOT+OPEN_RACE+start(**moves)+[(GAS, 30*seconds+120)], folder/"run", game.scenery(other))
    result = on_course(game, run, other, game.courses[other]["event"])
    if game.original:
        twin(game, run, game.dedicated(other), folder/"twin")
    return result


def back(game, folder, seconds, other):
    """The other circuit, its pause menu, and the first circuit again."""
    steps = BOOT+OPEN_RACE+start(tracks=other)+[(GAS, 30*seconds+120)]+LEAVE+start(tracks=-other)
    run = play(game, steps+[(GAS, 30*seconds+120)], folder/"run", game.scenery(0))
    require(run.session["boots"] == 2, "expected two loads")
    result = on_course(game, run, 0, CIRCUIT)
    if game.original:
        twin(game, run, game.dedicated(0), folder/"twin")
    return result


def fitted(game, folder, seconds, car=1, tune=2):
    """Another car with a tune, on the circuit that is in memory."""
    entry = game.cars[car]
    kit = game.read(entry["kit"]["lba"], entry["kit"]["sectors"])
    parts = kit[:hub.MOST["BODY_BYTES"]], kit[hub.MOST["BODY_BYTES"]+tune*hub.MOST["TUNE_BYTES"]:][:hub.MOST["TUNE_BYTES"]]
    expected = [(g.DRAM, at, raw[:1024]) for at, raw in zip((g.BODY, g.TUNE), parts)]
    # The new mesh goes behind the colour buffer. The first one stays where it was.
    expected += game.windows(dict(entry["mesh"], offset=0x5a0000))+game.scenery(0)
    gears, = struct.unpack_from("<i", parts[1])
    shifts = struct.unpack_from(f"<{gears-1}i", parts[1], 4*len(g.PARAMS))
    points = *GEARBOX, bytes(1+(kmh*10923 >> 16) for kmh in (*shifts, *[1524]*(6-gears)))
    run = play(game, BOOT+OPEN_GARAGE+fit(car, tune)+start()+[(GAS, 30*seconds+120)], folder/"run",
               [*expected, points])
    require((GEARBOX[0], hex(GEARBOX[1])) not in run.missing, "the gearbox has the shift points of another car")
    result = on_course(game, run, 0, CIRCUIT, car, tune)
    require(run.session["boots"] == 0 and run.state["gear"] >= 2, "the car did not shift up")
    if game.original:
        twin(game, run, game.dedicated(0, car, tune), folder/"twin")
    return dict(result, car=entry["name"], gear=run.state["gear"])


def own_parts(game, folder, seconds):
    """A mix of parts, and one that equals a tune of the garage."""
    raw = game.read(game.cars[0]["mixes"]["lba"], game.cars[0]["mixes"]["sectors"])
    results = {}
    for name, levels in (("mix", Levels(1, 0, 3, 2, 3, 1, 2, 3, 0)), ("tune", Levels(*[2]*9))):
        expected = [(g.DRAM, g.TUNE, parts.fit(raw, levels))]
        run = play(game, BOOT+OPEN_GARAGE+assemble(levels)+start()+[(GAS, 30*seconds+120)], folder/name, expected)
        mix = sum(level << 2*i for i, level in enumerate(levels))
        results[name] = on_course(game, run, 0, CIRCUIT, mix=mix)
    if game.original:
        twin(game, run, game.dedicated(0, 0, 2), folder/"twin")
    return results


def event(game, folder, seconds, mode, tracks=0, turn=0):
    """An event of its own course, or another event on the first circuit."""
    course = (game.forward(mode) or [0])[tracks]
    if turn:
        course = [row["name"] for row in game.courses].index("2"+game.courses[course]["name"][1:])
    # Full throttle from the start blows the engine on the drag strip. Launch late and shift once.
    drive = [(0, 110), (GAS, 55), (GAS | SPACE, 1), (GAS, 45)] if mode == DRAG else [(GAS, 30*seconds+120)]
    run = play(game, BOOT+OPEN_RACE+start(mode, tracks, turn)+drive, folder/"run", game.scenery(course))
    result = on_course(game, run, course, mode)
    if game.original and game.courses[course]["event"] == mode:
        twin(game, run, game.dedicated(course), folder/"twin")
    return result


def kept(game, folder, seconds):
    """Leave the garage, let the drive save, and boot again with the save file."""
    save, car, tune = folder/"Test.sav", 1, 1
    run = play(game, BOOT+OPEN_GARAGE+fit(car, tune)+[(0, 30)], folder/"run", save=save)
    page = struct.pack(f"<{RECORDS}I", *run.records)
    require(run.drive["save_commits"] and page in save.read_bytes(), "the save file lacks the page")
    require(run.records[27:29] == (car+1, tune), f"wrong choice saved: {run.records[27:30]}")
    again = play(game, BOOT+[(0, 45)], folder/"again", save=save)
    require((again.session["car"], again.session["tune"], again.session["mesh_car"], again.session["fitted"]) ==
            (car, tune, car, car*hub.MOST["TUNES"]+tune), f"the car did not come back: {again.session}")
    return dict(car=game.cars[car]["name"], tune=tune)


def one_record(run, name, save):
    """The save file holds a time for this course and for no other."""
    magic, _, _, wins, finishes = run.records[:5]
    # The order of record_index in src/profile.h.
    names = [first+i for first in (1001, 2001, 1102, 2102) for i in range(8)]
    times = dict(zip(names, run.records[6:14]+run.records[30:54]))
    time = times.pop(int(name))
    require(magic == 0x0142484e and time and not any(times.values()) and finishes+wins <= 2,
            f"wrong records {run.records}")
    page = struct.pack(f"<{RECORDS}I", *run.records)
    require(run.drive["save_commits"] >= 1 and page in save.read_bytes(), "the record is not in the save file")
    return dict(best_s=round(time/60, 2), finishes=finishes, wins=wins)


def driven(game, name):
    """The course that a recorded drive of the v19 package belongs to."""
    number = machine.read(game.original/DRIVES)[name]["course"]
    return next(i for i, row in enumerate(game.courses) if row["name"] == number)


def race(game, folder, name, choices, last, then=()):
    """Choose a race, replay a recorded drive to its finish line and go on with more steps to the last course."""
    seconds, steps = machine.read(game.original/DRIVES)[name]["seconds"], BOOT+OPEN_RACE+start(**choices)
    began = play(game, steps+[(0, 45)], folder/"start").stamps[0]-LEAD
    done, (more, frames) = began+1e6*seconds, schedule(then)
    keys = [*schedule(steps)[0], *recorded(game.original/f"{name}.json", began, seconds),
            *((done+us-FIRST, value) for us, value in more)]
    (folder/"run").mkdir()
    run = Run(game.root, "nsfu.images.json", keys, done+frames*1e5/3, folder/"run", game.scenery(last), folder/"Test.sav")
    require(run.session["late"] == run.state["late"] == 0, "a frame came late")
    return run


def finish(game, folder, seconds):
    """The recorded sprint up to its results."""
    course = driven(game, "sprint")
    run = race(game, folder, "sprint", dict(events=-1, tracks=game.forward(SPRINT).index(course)), course)
    result = on_course(game, run, course, SPRINT, phases=RESULTS)
    require(result["metres"] >= game.courses[course]["metres"], f"the race ended after {result['metres']} m")
    return dict(result, **one_record(run, game.courses[course]["name"], folder/"Test.sav"))


def lap(game, folder, seconds):
    """The recorded lap of a circuit in reverse, its results, and a race on the same circuit the other way."""
    names = [row["name"] for row in game.courses]
    course = driven(game, "lap")
    forward = names.index("1"+names[course][1:])
    run = race(game, folder, "lap", dict(tracks=game.forward(CIRCUIT).index(forward), turn=1), forward,
               [(0, 4), *tap(SPACE), (0, 10), *start(turn=1), (GAS, 180)])
    return dict(on_course(game, run, forward, CIRCUIT), **one_record(run, names[course], folder/"Test.sav"))


def damaged(game, folder, seconds):
    """A course and a car that cannot be read, and a disc without its catalogue."""
    past = struct.pack("<I", game.sectors)
    course = 16+hub.COURSE.size+44+16*2                                            # The surface of the second course.
    car = 16+hub.MOST["COURSES"]*hub.COURSE.size+hub.CAR.size+16                   # The mesh of the second car.

    def spoil(at, value):
        def change(raw):
            raw[at:at+4] = value
        return change

    results = {}
    for name, at, value, steps in (("course", course, past, OPEN_RACE+start(tracks=1)+[(0, 45)]),
                                   ("car", car, past, OPEN_GARAGE+step(1)+[(0, 45)]),
                                   ("catalogue", 0, bytes(4), [(GAS, 150)])):
        (folder/name).mkdir()
        package = copy(game, folder/name, spoil(at, value))
        expected = game.scenery(0)
        run = play(game, BOOT+steps, folder/name/"run", expected, package=package)
        require(not run.missing, f"the first circuit is gone: {run.missing[:4]}")
        if name == "catalogue":
            require(run.session["magic"] == 0 and run.state["phase"] == 2 and run.state["late"] == 0,
                    "a disc without a catalogue must leave the race in memory playable")
        else:
            require(run.session["error"] == 2 and run.state["phase"] == 0 and run.session["course"] == 0 and
                    run.session["car"] == run.session["mesh_car"] == 0, f"no way back from a bad {name}: {run.session}")
        results[name] = dict(phase=run.state["phase"], error=run.session["error"], failures=run.drive["failures"])
    return results


def cases(game, other=1):
    """Every case by name. In the menu the events stand to the right of Circuit in the order of their numbers,
    and left of Circuit comes the last one."""
    found = {"another circuit": partial(there, other=other, tracks=other), "back again": partial(back, other=other),
             "another car": fitted, "drift attack": partial(event, mode=ATTACK), "knockout": partial(event, mode=KNOCKOUT),
             "save file": kept, "damaged disc": damaged}
    if game.cars[0]["mixes"]["sectors"]:
        found["own parts"] = own_parts
    for mode, name in ((DRIFT, "drift track"), (DRAG, "drag")):
        if game.forward(mode):
            found[name] = partial(event, mode=mode)
        if len(game.forward(mode)) > 1:
            # One step to the left of the first one is the last one. The strips run both ways.
            found["last "+name] = partial(event, mode=mode, tracks=-1, turn=int(mode == DRAG))
    if game.forward(SPRINT):
        found["sprint"] = partial(there, other=game.forward(SPRINT)[0], events=-1)
    if game.original and (game.original/DRIVES).is_file():
        found.update((case, test) for drive, case, test in (("sprint", "finish line", finish), ("lap", "a lap", lap))
                     if drive in machine.read(game.original/DRIVES))
    for i, row in enumerate(game.courses):
        if row["name"] == "2"+game.courses[0]["name"][1:]:
            found["reverse"] = partial(there, other=i, turn=1)
    return found


def check(game, names, seconds, folder, jobs=2):
    """Run the named cases, or all of them. Yields each name with its result or its error."""
    todo = cases(game)

    def one(name):
        place = folder/name.replace(" ", "-")
        place.mkdir()
        return todo[name](game, place, seconds)

    with ThreadPoolExecutor(jobs) as pool:
        running = {name: pool.submit(one, name) for name in names or todo}
        for name, job in running.items():
            try:
                yield name, job.result()
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                yield name, error


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("--original", type=Path, help="the v19 package, to compare the races with its own")
    parser.add_argument("--seconds", type=int, default=12, help="length of each drive after the countdown")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--case", action="append", help="run only this case. Repeat for more")
    options = parser.parse_args()
    target, failed = Game(options.package, options.original), 0
    with TemporaryDirectory(dir=target.root.parent) as scratch:
        for title, outcome in check(target, options.case, options.seconds, Path(scratch), options.jobs):
            bad = isinstance(outcome, Exception)
            failed += bad
            print("FAIL" if bad else "PASS", title, outcome, flush=True)
    raise SystemExit(f"{failed} cases failed" if failed else 0)
