"""Build independent Windows garage profiles for an existing private NSFU-BH package."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(ROOT / "scripts"))
import convert
from convert import require
import chassis
import powertrain
import workers
import nsfu_machine as machine

BODY = 0x140000
TUNE = 0x144000
DRAM = "3do.dram_2m"
MENU = "Garage-NSFU-BH.cmd"
BOARDS = {f"idea0002-full-v{n}": n for n in range(10, 20)}
TUNES = (0, 1, 2, 3)
PARAMS = ("GEARS", "IDLE", "REDLINE", "RPM_SCALE", "NITRO_SCALE", "STEER_Q8", "DRAG_Q20", "RPM_RATIO")
TABLES = (("shift_kmh", 6), ("spin_q5", 6), ("force_q8", 54), ("nitro_q8", 6))
TARGETS = 7  # The best engine speeds at the start and for up to five upshifts, then the redline.
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def digest(data):
    return sha256(data).hexdigest()


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")


def local(root, name, most=convert.MAX_BYTES):
    """Resolve a fixed game-relative file case-insensitively, without escaping its root."""
    path = root
    for component in name.split("/"):
        matches = [f for f in path.iterdir() if f.name.casefold() == component.casefold()]
        require(len(matches) == 1, f"missing or ambiguous {name}")
        path = matches[0].resolve(strict=True)
        require(path.is_relative_to(root), f"{name} escaped its directory")
    require(path.is_file() and 0 < path.stat().st_size <= most, f"invalid size for {name}")
    return path


def body_image(car, faces):
    require(re.fullmatch("[A-Z0-9_]{1,11}", car) and 0 < len(faces) <= 320, "unexpected garage car")
    return struct.pack("<12sI", car.encode("ascii"), len(faces)) + b"".join(
        struct.pack("<9hH", *xyz, color) for xyz, color in faces)


def tune_image(header):
    """Pack the validated fixed-point output of powertrain.compile_record."""
    values = {key: int(v) for key, v in re.findall(r"^#define NSFU_(\w+) (-?\d+)$", header, re.M)}
    arrays = {key: list(map(int, row.split(","))) for key, row in
              re.findall(r"^static const int drive_(\w+)\[\] = \{([-\d,]+)\};$", header, re.M)}
    require(set(values) == set(PARAMS[:-1]) | set(chassis.FIELDS) | {"DRAG_CLASS"} and 0 < values["GEARS"] <= 6
            and values["REDLINE"] > 0 and 0 <= values["DRAG_CLASS"] <= 3, "unexpected powertrain constants")
    values["RPM_RATIO"] = (60 << 16) // values["REDLINE"]
    words = [values[k] for k in PARAMS]
    for name, capacity in TABLES:
        nums = arrays.get(name, [])
        require(len(nums) == values["GEARS"] * (capacity // 6), f"unexpected {name} count")
        words.extend(nums + [0] * (capacity - len(nums)))
    # The chassis follows the tables and the drag strip's part comes last, so
    # older images are a prefix of new ones.
    words.extend(values[k] for k in chassis.FIELDS)
    targets = arrays.get("target_rpm", [])
    require(len(targets) == values["GEARS"]+1, "unexpected target_rpm count")
    words.extend([values["DRAG_CLASS"], *targets, *targets[-1:]*(TARGETS-len(targets))])
    return struct.pack(f"<{len(words)}i", *words)


def guest_header(road, meta):
    """Course-specific constants plus fixed addresses in the same ARM60 DRAM."""
    lines = ["#pragma once", "#define SEGMENT_M 8", "#define COURSE_FIXTURE 0",
             f'#define COURSE_NAME "{meta["course"]}"', f"#define COURSE_COUNT {len(road)}",
             f"#define COURSE_SPLIT1_Q24 {meta['split1_q24']}",
             f"#define COURSE_SPLIT2_Q24 {meta['split2_q24']}", *convert.extras(meta, road),
             "static const struct Road { short bend,slope,width; unsigned short scenery; } course[] = {"]
    lines.extend("{%d,%d,%d,%d}," % tuple(row) for row in convert.paved(road, meta))
    lines.extend(["};", "struct Face { short xyz[9]; unsigned short color; };",
                  '_Static_assert(sizeof(struct Face)==20,"unexpected car layout");',
                  f"#define CAR_FACES (*(const int *){BODY + 12})", f"#define CAR_NAME ((const char *){BODY})",
                  f"#define car_faces ((const struct Face *){BODY + 16})",
                  f"#define CAR_BODY {BODY}", f"#define CAR_TUNE {TUNE}"])
    address = TUNE
    for key in PARAMS:
        lines.append(f"#define NSFU_{key} (*(const int *){address})")
        address += 4
    for key, count in TABLES:
        lines.append(f"#define drive_{key} ((const int *){address})")
        address += count * 4
    for key in (*chassis.FIELDS, "DRAG_CLASS"):
        lines.append(f"#define NSFU_{key} (*(const int *){address})")
        address += 4
    lines.append(f"#define drive_target_rpm ((const int *){address})")
    address += TARGETS * 4
    require(address < 0x180000, "garage tables overlap guest state")
    # For parts.h, which puts a tune together.
    lines.append(f"#define CAR_TUNE_WORDS {(address-TUNE)//4}")
    lines.append(f"#define CAR_CHASSIS_WORDS {len(chassis.FIELDS)}")
    return "\n".join(lines) + "\n"


def board_flags(abi, crew):
    version = abi["version"]
    require(version in BOARDS.values(), "unsupported board ABI")
    flags = [f"-D{k.upper()}={int(abi[k])}" for k in (
        "ps1_gpu_base", "arm60_timer_us", "arm60_play_controls", "arm60_frame_publish",
        "arm60_genesis_ram_base", "st018_dram_base")]
    flags.extend(machine.raster_flags(abi))
    flags.extend(machine.aux_flags(abi))
    if version >= 11:
        flags.extend([f"-DPVR2_BASE={int(abi['pvr2_base'])}", "-DNATIVE_480"])
    if version >= 12:
        flags.extend(["-DNSFU_TWINS=1", "-DNSFU_GTE=1"])
    if version >= 13:
        require(crew, f"v{version} requires a --crew base package for Jaguar control")
        flags.append("-DNSFU_VECTOR=1")
    if version >= 15:
        import visuals
        flags.extend(visuals.flags(abi))
    if version >= 14:
        mirror = {"sega32x_fb0_base": 0x09000000, "sega32x_fb1_base": 0x09020000,
                  "sega32x_vdp_base": 0x09040000}
        require(abi.get("sega32x_fb_size") == 0x20000 and
                all(abi.get(key) == addr for key, addr in mirror.items()), "unexpected 32X mirror layout")
        flags.append("-DNSFU_MIRROR=1")
        flags.extend(f"-D{key.upper()}=0x{abi[key]:08X}" for key in mirror)
    if crew:
        flags.append("-DNSFU_CREW=1")
    return flags


def compile_guest(tmp, name, flags, end, origin=0):
    """Compile src/<name>.c for the ARM60 into an image that runs at origin."""
    search = os.environ.get("BOOTHUSH_ARM_LLVM_BIN") or os.environ["PATH"]
    clang, linker = (shutil.which(tool, path=search) for tool in ("clang", "ld.lld"))
    require(clang and linker, "set BOOTHUSH_ARM_LLVM_BIN to LLVM-MinGW's bin directory")
    for command in (
        [clang, "--target=arm-none-eabi", "-march=armv4", "-marm", "-O2", "-std=c11",
         "-fomit-frame-pointer", "-ffreestanding", "-fno-builtin", "-fno-unwind-tables",
         "-Wall", "-Wextra", "-Werror", "-I", tmp, *flags, "-c", SRC / f"{name}.c", "-o", f"{name}.o"],
        [linker, "-m", "armelf", "-T", SRC / "guest.ld", f"--defsym=origin={origin}", f"--defsym=budget={end}",
         "--oformat=binary", "-o", f"{name}.arm", f"{name}.o"]):
        done = subprocess.run(command, cwd=tmp, capture_output=True, text=True, timeout=60, creationflags=NO_WINDOW)
        require(not done.returncode, f"{name}.c does not build: {done.stderr.strip()[:2000]}")
    raw = (tmp / f"{name}.arm").read_bytes()
    require(0 < len(raw) < end-origin, f"{name}.arm does not fit its memory")
    return raw


def course_image(tmp, abi, road, meta, inv, crew, records=False, extra=()):
    (tmp / "course.h").write_text(guest_header(road, meta), encoding="ascii")
    (tmp / "inverse.h").write_bytes(inv)
    flags = board_flags(abi, crew)
    require(abi["version"] >= 19 or not {"lanes", "zones"} & set(meta), "drift tracks and drag strips need board v19")
    if abi["version"]>=16:
        flags.append("-DNSFU_PACK")
    if records:
        flags.append("-DNSFU_RECORDS=1")
    if records and abi["version"] >= 19:
        flags.append("-DNSFU_HUB")  # The menu of board v22. It sleeps on v19.
    # Dynamic constants change signedness diagnostics for nonnegative gear counts.
    return compile_guest(tmp, "race", ["-Wno-sign-compare", *flags, *extra], BODY)


def picker(board, cars, tracks, tunes, *, machine_file=False, records=False):
    """Only literal allowlisted names can reach the selected manifest path."""
    require(board in BOARDS, "unsupported board")
    for items, valid in ((cars, convert.CARS), (tracks, convert.TRACKS), (tunes, TUNES)):
        require(items and len(set(items)) == len(items) and set(items) <= set(valid)
                and all(type(x) is type(valid[0]) for x in items), "bad menu")
    require(not machine_file or board in machine.PINS, "wrong machine ABI")
    strict = " --strict-full" if machine.strict_args(board) else ""
    target = machine.MACHINE if machine_file else board + ".lock.json"
    lines = ["@echo off", "setlocal EnableExtensions DisableDelayedExpansion",
             'pushd "%~dp0" || exit /b 2', "setlocal EnableDelayedExpansion", 'set "errorlevel="',
             'set "mode=--play-window --gamepad --dashboard --dashboard-labels dashboard.json --ticks 75000000000 --until-us 1800000000 --timeout-ms 3600000"',
             'if /i "%~1"=="--check" set "mode=--ticks 16000000 --until-us 300000 --timeout-ms 15000 --check-stream"',
             'if "%~1"=="" goto menu', 'if /i "%~1"=="--check" goto args',
             'if /i "%~1"=="--drive" goto args', "goto bad", ":args",
             'set "car=%~2"', 'set "track=%~3"', 'set "tune=%~4"',
             f'if not defined car set "car={cars[0]}"',
             f'if not defined track set "track={tracks[0]}"',
             f'if not defined tune set "tune={tunes[0]}"',
             'if not "%~5"=="" goto bad', "goto select", ":menu",
             "echo.", "echo   NSFU-BH    /    NIGHT GARAGE", "echo   -------------------------------------------",
             "echo   Pick a car, circuit and tune. X exits.", "echo."]
    for var, values, keys in [("car", cars, "ABCDEFGHIJKLMNOPQRST"),
                              ("track", tracks, "".join(str(t-1000) for t in tracks)),
                              ("tune", tunes, "".join(map(str, tunes)))]:
        labels = [f"[{keys[i]}] {v}" for i, v in enumerate(values)]
        if var == "tune":
            labels = [f"[{keys[i]}] " + ("Stock" if not v else f"Level {v}")
                      for i, v in enumerate(values)]
        for i in range(0, len(labels), 4):
            lines.append("echo   " + "".join(label.ljust(14) for label in labels[i:i+4]).rstrip())
        lines.extend([f'"%SystemRoot%\\System32\\choice.exe" /c {keys[:len(values)]}X /n /m "  Choose {var}  "',
                      'set "key=!errorlevel!"', f'if "!key!"=="{len(values)+1}" goto cancel',
                      f'set "{var}="'])
        lines.extend(f'if "!key!"=="{i}" set "{var}={value}"' for i, value in enumerate(values, 1))
        lines += [f'if not defined {var} goto bad', "echo."]
    lines.append(":select")
    for var, values in (("car", cars), ("track", tracks), ("tune", tunes)):
        lines.append('set "ok="')
        lines.append(f'for %%v in ({" ".join(map(str, values))}) do if /i "!{var}!"=="%%v" set "ok=%%v"')
        lines.extend(['if not defined ok goto bad', f'set "{var}=!ok!"'])
    lines.extend(['set "images=garage\\!car!-!track!-!tune!.json"',
                  'if not exist "!images!" goto bad', 'if not exist ".\\boothush.exe" goto bad',
                  'echo   !car!    /    !track!    /    Tune !tune!',
                  'echo   W/S drive   A/D steer   F nitrous   Space recover   E pause   R restart',
                  f'".\\boothush.exe" --machine custom --board {target}{strict} --images "!images!" !mode!',
                  'set "rc=!errorlevel!"', "popd", "exit /b !rc!", ":bad",
                  "echo   Invalid choice or incomplete installation.", "popd", "exit /b 2",
                  ":cancel", "popd", "exit /b 0"])
    if records:
        lines = [line.replace("--play-window ", "--play-window --battery 3do.dram_2m:0x1a0000:1024 --battery-file Circuit.sav ") for line in lines]
    return ("\r\n".join(lines) + "\r\n").encode("ascii")


class Store:
    def __init__(self, directory, base, manifest):
        self.directory = directory
        self.entries = {}
        for image in manifest["images"]:
            name = image["path"]
            require(re.fullmatch(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", name), "unsafe package image name")
            raw = local(base, name).read_bytes()
            require(digest(raw) == image["sha256"], f"damaged base image {name}")
            self.entries[image["sha256"]] = "../" + name

    def put(self, raw):
        key = digest(raw)
        if key not in self.entries:
            name = key + ".bin"
            (self.directory / name).write_bytes(raw)
            self.entries[key] = name
        return dict(path=self.entries[key], sha256=key)


def selection(manifest, program, body, tune, shifts, art=None):
    images = []
    for source in manifest["images"]:
        entry = dict(source, path="../" + source["path"])
        if source["path"] == "race.arm":
            entry.update(program)
        if source["path"] == "gear.bin":
            entry.update(shifts)
        if art and source["path"] in art:
            entry.update(art[source["path"]])
        images.append(entry)
    images.extend([dict(target_id=DRAM, offset=BODY, **body), dict(target_id=DRAM, offset=TUNE, **tune)])
    return dict(manifest, images=images)


def course_profile(assets, package, manifest, race, body, tune, art):
    """Store a course that has its own manifest beside nsfu.images.json."""
    store = Store(assets, package, manifest)
    gear, = (row for row in manifest["images"] if row["path"] == "gear.bin")
    profile = selection(manifest, store.put(race), store.put(body), store.put(tune),
                        dict(path="../gear.bin", sha256=gear["sha256"]),
                        {name: store.put(data) for name, data in art.items()})
    # selection addresses files one level below the package.
    for row in profile["images"]:
        path = row["path"]
        row["path"] = path[3:] if path.startswith("../") else f"{assets.name}/{path}"
    return profile


def gear_image(contract, thresholds):
    """The 2A03's gearbox. Without thresholds it takes them from the menu."""
    job = next(job for job in workers.JOBS if job.name == "gear")
    link = next(m for m in contract["address_maps"] if m["master_id"] == job.cpu
                and m["target_id"] == "board.bridge_m68k_to_nes")
    return workers._mos(job, link["base"] + int(link.get("byte_lane") == "odd"), False, thresholds)


def audit(package):
    """Hash each shared object once, then check all profile-to-object references."""
    package = Path(package).resolve(strict=True)
    path = package / "garage"
    require(path.resolve().is_relative_to(package), "invalid garage path")
    index = json.loads((path / "index.json").read_bytes())
    board = machine.board_file(package, index["board"]+".lock.json")
    if board.suffix == ".bhm":
        machine.lock_data(package/(index["board"]+".lock.json"), index["board"])
    base_raw = local(package, "nsfu.images.json").read_bytes()
    require(index["base_sha256"] == digest(base_raw)
            and index["launcher_sha256"] == digest((package / MENU).read_bytes()),
            "base manifest or garage launcher has changed")
    base = json.loads(base_raw)
    require(base["board_id"] == index["board"] and
            (index["board"] not in machine.PINS or base["board_lock_sha256"] == machine.PINS[index["board"]]),
            "unexpected garage board")
    slots = [img["path"] for img in base["images"]]
    require(slots.count("race.arm") == slots.count("gear.bin") == 1, "invalid base image map")
    program, shifts = slots.index("race.arm"), slots.index("gear.bin")
    picker(index["board"], index["cars"], index["tracks"], index["tunes"])
    for key, rel in index["images"].items():
        require(re.fullmatch(r"[0-9a-f]{64}", key) and
                (rel == key + ".bin" or re.fullmatch(r"\.\./[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", rel)),
                "unsafe image path")
        image = (path / rel).resolve(strict=True)
        require(image.is_relative_to(package) and image.stat().st_size <= convert.MAX_BYTES and
                digest(image.read_bytes()) == key, f"altered garage image {rel}")
    expected = {f"{c}-{t}-{v}.json" for c in index["cars"] for t in index["tracks"] for v in index["tunes"]}
    require(expected == set(index["profiles"]), "incomplete garage selection")
    for name, key in index["profiles"].items():
        file = path / name
        require(not file.is_symlink() and file.stat().st_size <= 1024*1024, "invalid profile")
        raw = file.read_bytes()
        require(digest(raw) == key, f"altered selection {name}")
        manifest = json.loads(raw)
        images = manifest["images"]
        require(len(images) == len(slots) + 2 and manifest["board_id"] == index["board"] and
                all(index["images"].get(item["sha256"]) == item["path"] for item in images),
                f"wrong board or dangling object in {name}")
        art = None
        if BOARDS[index["board"]] >= 15:
            car, track, _ = name.split("-")
            slot = "mesh.pvr" if BOARDS[index["board"]] >= 16 else "car.vram"
            art = dict(index["courses"][track], **{slot: index["views"][car]})
            require(set(art) == {slot,"city.bin","surface.vram","night.rgb565"} | ({"sky.vdp2"} if BOARDS[index["board"]]>=17 else set())
                    | ({"pictures.bin"} & set(slots))
                    and all(set(i)=={"path","sha256"} for i in art.values()),"bad garage art map")
        # Reconstruct the expected map without trusting any timing or CPU fields.
        refs = [dict(path=images[i]["path"], sha256=images[i]["sha256"])
                for i in (program, -2, -1, shifts)]
        require(manifest == selection(base, *refs, art=art), f"wrong image map or timing in {name}")
    mixes = index.get("parts", {})
    require(not mixes or set(mixes) == set(index["cars"]) and
            all(index["images"].get(item["sha256"]) == item["path"] for item in mixes.values()), "bad table of parts")
    print(f"{len(expected)} choices, {len(index['images'])} unique images including base files")
    return index


def prepare(package, data, boothush, cars, tracks, tunes, crew=False):
    import line  # They need this module.
    import parts
    package, data, boothush = (Path(p).resolve(strict=True) for p in (package, data, boothush))
    require(not package.is_relative_to(data) and (not package.is_relative_to(ROOT)
            or package.is_relative_to(ROOT / "out")), "choose a separate private build")
    require(not (package / MENU).exists() and not (package / "garage").exists(),
            "use a fresh package with no existing garage")
    base = local(package, "nsfu.images.json").read_bytes()
    manifest = json.loads(base)
    board = manifest["board_id"]
    records = (package/"diagnostics"/"records.json").is_file()
    menu = picker(board, cars, tracks, tunes,
                    machine_file=machine.board_file(package, board+".lock.json").suffix == ".bhm",
                    records=records)
    contract = machine.contract(boothush, board)
    require(BOARDS[board] == contract["guest_abi"]["version"], "board ABI mismatch")
    require(contract["board_lock_sha256"] == manifest["board_lock_sha256"]
            == json.loads(local(package, board + ".lock.json").read_bytes())["lock_sha256"],
            "package and BootHush disagree")
    names = [img["path"] for img in manifest["images"]]
    require(names.count("race.arm") == names.count("gear.bin") == 1, "missing race or shift ROM")
    has_crew = "damage.bin" in names
    require(not crew or has_crew, "the requested crew is absent from the base package")
    crew = has_crew
    require(all(img["target_id"] != DRAM or img["path"] == "race.arm" for img in manifest["images"]),
            "unexpected ARM memory image")
    base_meta = json.loads(local(package, "diagnostics/course.manifest.json").read_bytes())
    require(not base_meta["fixture"], "garage requires a real data build")
    power_meta = json.loads(local(package, "diagnostics/powertrain.json").read_bytes())
    inv = local(package, "diagnostics/inverse.h").read_bytes()
    index = dict(version=1, board=board, crew=crew, base_sha256=digest(base), launcher_sha256=digest(menu),
                 cars=cars, tracks=tracks, tunes=tunes, inputs={}, profiles={})
    index["source"] = {
        file.relative_to(ROOT).as_posix(): digest(file.read_bytes())
        for file in [Path(__file__).resolve(), Path(convert.__file__).resolve(),
                     Path(powertrain.__file__).resolve(), Path(chassis.__file__).resolve(),
                     Path(parts.__file__).resolve(), Path(workers.__file__).resolve(),
                     Path(convert.__file__).with_name("markers.py").resolve(),
                     SRC / "guest.ld", SRC / "race.c", *sorted(SRC.glob("*.h"))]
    }

    def read(name):
        raw = local(data, name).read_bytes()
        index["inputs"][name] = digest(raw)
        return convert.unpack(raw)

    stream = read("Tracks/STREAML1RA.BUN")
    engine = read("Global/GLOBALB.BUN")
    mixes = parts.every({car: powertrain.find_record(engine, car) for car in cars})
    require(index["inputs"]["Tracks/STREAML1RA.BUN"] == base_meta["sha256"]["Tracks/STREAML1RA.BUN"]
            and index["inputs"]["Global/GLOBALB.BUN"] == power_meta["source_sha256"],
            "select the game data used for the base build")
    with tempfile.TemporaryDirectory(dir=package) as scratch:
        tmp = Path(scratch)
        garage = tmp / "garage"
        garage.mkdir()
        store = Store(garage, package, manifest)
        programs, drivers, courses = {}, {}, {}
        if BOARDS[board] >= 15:
            import visuals
            ta = BOARDS[board] >= 16
            slot = "mesh.pvr" if ta else "car.vram"
            library = visuals.Library(data,package.parent/"art-cache",ta=ta,vdp2=BOARDS[board]>=17)
            import instruments
            index.update(courses={}, views={}, version=2,
                         titles={str(track): instruments.title(data, track) for track in tracks})
        for track in tracks:
            if BOARDS[board] >= 15:
                visuals.headers(data,track,tmp,ta=ta)
                index["courses"][str(track)]={k:store.put(v) for k,v in library.course(track).items()}
            meta = {"course": str(track)}
            road = convert.road_geometry(read(f"Tracks/TRACKB{track}.lzc"), stream, meta)
            courses[track] = meta
            programs[track] = store.put(course_image(tmp, contract["guest_abi"], road, meta, inv, crew, records))
            if records:
                drivers[track] = course_image(tmp, contract["guest_abi"], road, meta, inv, crew, records, line.driver_flags())
        index["parts"] = {car: store.put(raw) for car, raw in mixes.items()}
        for car in cars:
            mesh = convert.car_shell(read(f"Cars/{car}/GEOMETRY.BIN"), {}, car)
            body = store.put(body_image(car, mesh))
            if BOARDS[board] >= 15:
                index["views"][car] = store.put(library.model(car) if ta else library.vehicle(car))
            record = powertrain.find_record(engine, car)
            for level in tunes:
                header, thresholds = powertrain.compile_record(record, level)
                require(all(6 <= x < 372 for x in thresholds) and
                        all(x // 6 < y // 6 for x, y in zip(thresholds, thresholds[1:])), "shift overflow")
                tune = store.put(tune_image(header))
                gear = store.put(gear_image(contract, thresholds))
                for track in tracks:
                    name = f"{car}-{track}-{level}.json"
                    art = None
                    if BOARDS[board] >= 15:
                        art = dict(index["courses"][str(track)], **{slot:index["views"][car]})
                    raw = encoded(selection(manifest, programs[track], body, tune, gear, art))
                    (garage / name).write_bytes(raw)
                    index["profiles"][name] = digest(raw)
        if BOARDS[board] >= 15:
            index["art_sources"] = library.dependencies
        index["images"] = store.entries
        (garage / "index.json").write_bytes(encoded(index))
        (tmp / MENU).write_bytes(menu)
        garage.rename(package / "garage")
        (tmp / MENU).rename(package / MENU)
        line.keep(package, drivers)
        print(json.dumps(line.tell(package, courses)))
    return audit(package)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--data", type=Path)
    mode.add_argument("--reuse", type=Path, help="use an existing trusted 0.7 garage for v17 through v19")
    mode.add_argument("--audit", action="store_true", help="verify all stored profiles without rebuilding")
    mode.add_argument("--demo", action="store_true", help="add made-up streets and cars to a --demo package")
    parser.add_argument("--chassis", type=Path,
                        help="game data to read each car's weight, tyres and brakes from, with --reuse")
    parser.add_argument("--scenery", type=Path, help="game data to convert the streets from again, with --reuse")
    parser.add_argument("--crew", action="store_true", help="use with a --crew base package")
    parser.add_argument("--boothush", type=Path, default=machine.default_root())
    parser.add_argument("--cars", nargs="+", choices=convert.CARS, default=convert.CARS)
    parser.add_argument("--tracks", nargs="+", type=int, choices=convert.TRACKS, default=convert.TRACKS)
    parser.add_argument("--tunes", nargs="+", type=int, choices=TUNES, default=TUNES)
    args = parser.parse_args()
    if (args.chassis or args.scenery) and not args.reuse:
        parser.error("--chassis and --scenery belong to --reuse, --data already reads them")
    try:
        if args.reuse:
            import converted, reuse_garage, visuals
            cache = args.package.resolve().parent/"art-cache"
            if args.scenery:
                visuals.fill(args.scenery,cache,convert.TRACKS)
            old = converted.Previous(args.reuse,args.scenery,cache)
            reuse_garage.prepare(args.reuse,args.package,args.boothush,old.course,args.chassis,args.scenery)
            return
        if args.audit:
            audit(args.package)
            return
        if args.demo:
            import demo
            demo.garage(args.package, args.boothush)
            return
        cars = list(dict.fromkeys(args.cars))
        if "RX7" in cars:
            cars = ["RX7"] + [car for car in cars if car != "RX7"]
        prepare(args.package, args.data, args.boothush, cars,
                sorted(set(args.tracks)), sorted(set(args.tunes)), args.crew)
    except (OSError, KeyError, ValueError, struct.error, subprocess.SubprocessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
