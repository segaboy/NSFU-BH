# SPDX-License-Identifier: Apache-2.0
"""Migrate a complete private v16 (0.7) garage into a fresh v17 through v19 package.

Reads only previously converted images. The caller supplies the new visual
layers via art(track). Reject unfamiliar layouts instead of inventing a route.
Where the layers come from the game data, the roads below them do as well,
because only those have the ramps and gaps.
"""
import json
from pathlib import Path
import re
import struct
import tempfile

import chassis
import garage as g
import line
import parts
import powertrain
from garage import digest, encoded, local, require

LAYERS = {"night.rgb565", "surface.vram", "city.bin", "sky.vdp2", "pictures.bin"}


def _unique(raw, needle):
    pos = raw.find(needle)
    require(pos >= 0 and raw.find(needle, pos + 1) == -1, "unrecognized 0.7 table layout")
    return pos


class Converted:
    def __init__(self, old):
        self.old = Path(old).resolve(strict=True)
        self.index = json.loads(local(self.old, "garage/index.json").read_bytes())
        require(self.index["board"] == "idea0002-full-v16", "need a v16 garage")
        base = json.loads(local(self.old, "nsfu.images.json").read_bytes())
        self.slots = [row["path"] for row in base["images"]]
        self.inverse = local(self.old, "diagnostics/inverse.h").read_bytes()
        words = re.search(rb"inverse\[2048\]=\{([\d,\s]+)\}", self.inverse)
        require(words, "missing projection lookup")
        self.lookup = struct.pack("<2048i", *map(int, re.findall(rb"\d+", words[1])))
        # Anchor on the shared pavement bytes. The v16 linker emits the
        # route-specific mirror backdrop before them and the radar after.
        sky = local(self.old, "diagnostics/rear_art.h").read_bytes()
        rear = b"".join(struct.pack("<I", int(v, 16)) for v in re.findall(rb"0x([a-f0-9]+)u", sky))
        require(len(rear) == 4608 + 8192, "unexpected rear surface size")
        self.pavement = rear[4608:]
        header = local(self.old, "diagnostics/radar.h").read_bytes()
        points = b"".join(struct.pack("<BBbb", *map(int, v)) for v in
                          re.findall(rb"\{(\d+),(\d+),(-?\d+),(-?\d+)\}", header))
        sample = self.program(1001)
        road = local(self.old, "diagnostics/course.h").read_bytes()
        expected = b"".join(struct.pack("<hhhH", *map(int, v)) for v in
                            re.findall(rb"\{(-?\d+),(-?\d+),(\d+),(\d+)\}", road))
        require(len(expected) == 2*len(points) and _unique(sample, expected) + len(expected) ==
                _unique(sample, self.lookup), "base road does not match garage")
        anchor = _unique(sample, self.pavement)
        self.sky_offset = _unique(sample, rear[:4608]) - anchor
        self.map_offset = _unique(sample, points) - anchor
        self.tail = len(sample) - anchor - self.map_offset - len(points)
        require(self.sky_offset == -4624 and self.map_offset == 8232, "unknown rear image layout")
        self.base_splits = tuple(map(int, re.findall(rb"COURSE_SPLIT[12]_Q24 (\d+)", road)))

    def read(self, entry):
        key, rel = entry["sha256"], entry["path"]
        require(self.index["images"].get(key) == rel and
                (rel == key+".bin" or re.fullmatch(r"\.\./[\w-]+\.[\w-]+", rel)), "bad image entry")
        path = (self.old / "garage" / rel).resolve(strict=True)
        require(path.is_relative_to(self.old) and path.is_file() and
                0 < path.stat().st_size <= g.convert.MAX_BYTES, "unexpected image")
        data = path.read_bytes()
        require(digest(data) == key, "damaged 0.7 image")
        return data

    def profile(self, car, track, tune):
        name = f"{car}-{track}-{tune}.json"
        require(name in self.index["profiles"] and Path(name).name == name, "missing old profile")
        raw = local(self.old, "garage/"+name).read_bytes()
        require(digest(raw) == self.index["profiles"][name], "damaged 0.7 profile")
        return json.loads(raw)["images"]

    def program(self, track):
        return self.read(self.profile("RX7", track, 0)[self.slots.index("race.arm")])

    def recover(self, track):
        raw = self.program(track)
        city = self.read(self.index["courses"][str(track)]["city.bin"])
        count, remainder = divmod(len(city), 580)
        require(32 <= count <= 4096 and not remainder, "invalid course sector count")
        end = _unique(raw, self.lookup)
        require(end > 8*count, "truncated route")
        rows = list(struct.iter_unpack("<hhhH", raw[end-8*count:end]))
        require(all(90 < w < 5000 and abs(b) <= 2048 and abs(s) <= 2048 for b,s,w,_ in rows),
                "invalid road dimensions")
        # In 0.7 the two Q24 constants form the leading pair in the ARM
        # literal pool after ADC and an unconditional branch. Verify the
        # adjacent pair of writable guest addresses as a second signature.
        pairs = []
        for pos in range(0, end-8*count-24, 4):
            if raw[pos:pos+4] != b"\x02\x00\xa0\xe0":
                continue
            branch, a, b, x, y = struct.unpack_from("<5I", raw, pos+4)
            if (0xea000004 <= branch <= 0xea000006 and 0 < a < b < 1 << 24 and
                    len(raw) < y < x < len(raw) + 1024 and x-y == 5):
                pairs.append((a,b))
        require(len(pairs) == 1 and (track != 1001 or pairs[0] == self.base_splits),
                "ambiguous split positions")
        first, second = pairs[0]
        anchor = _unique(raw, self.pavement)
        start = anchor+self.map_offset
        require(len(raw)-start-4*count == self.tail, "radar length mismatch")
        points = list(struct.iter_unpack("<BBbb", raw[start:start+4*count]))
        require(all(x < 128 and y < 128 and abs(dx) <= 8 and abs(dy) <= 8
                    for x,y,dx,dy in points), "invalid radar points")
        radar = ["static const struct RadarPoint { unsigned char x,y; signed char dx,dy; }",
                 f"radar_nodes[{count}]={{"]
        radar.extend("{%d,%d,%d,%d}," % v for v in points)
        radar.append("};")
        rear = ["#pragma once"]
        for name, h, w, offset in (("rear_city",12,96,anchor+self.sky_offset),
                                   ("rear_pavement",32,64,anchor)):
            rear.append(f"static const uint32_t {name}[{h}][{w}]={{")
            for j in range(h):
                pixels = struct.unpack_from(f"<{w}I", raw, offset+j*w*4)
                rear.append("{" + ",".join(f"0x{p:08x}u" for p in pixels) + "},")
            rear.append("};")
        meta = dict(course=str(track), split1_q24=first, split2_q24=second)
        return rows, meta, "\n".join(radar)+"\n", "\n".join(rear)+"\n"


def tuning(image, record, level):
    """Append what a 0.7 tune image lacks. It has the engine only."""
    require(len(image) == 4*(len(g.PARAMS)+sum(n for _,n in g.TABLES)), "unrecognized 0.7 tune image")
    if record is None:
        # The synthetic chassis, and for the drag strip a middling class with
        # the automatic upshifts and a launch at half of the engine's range.
        gears, idle, redline = struct.unpack_from("<3i", image)
        tables = struct.unpack_from("<12i", image, 4*len(g.PARAMS))
        rpm = [round(kmh*spin/32/3.6) for kmh, spin in zip(tables[:gears-1], tables[6:])]
        targets = [(idle+redline)//2, *rpm]+[redline]*(g.TARGETS-gears)
        values = chassis.synthetic()
        return image + struct.pack(f"<{len(chassis.FIELDS)+1+g.TARGETS}i", *(values[k] for k in chassis.FIELDS),
                                   2, *targets)
    fresh = g.tune_image(powertrain.compile_record(record, level)[0])
    require(fresh.startswith(image), "the game data does not match the cache")
    return fresh


def moved(before, rows, meta):
    """How many sectors of a road are not what they were, apart from those around a jump."""
    near = {i for ramp, _, land, _ in meta.get("jumps", ()) for i in range(ramp-1, land+9)}
    pairs = enumerate(zip(g.convert.paved(before, {}), g.convert.paved(rows, meta)))
    return abs(len(before)-len(rows))+sum(i not in near and tuple(a) != tuple(b) for i, (a, b) in pairs)


def prepare(old: Path, package: Path, boothush: Path, art, data=None, scenery=None):
    """Recompile eight courses, retaining the converted cars, tunes and gears.

    Without the game data every car keeps its own engine on the synthetic chassis, and without the scenery the roads
    stay as they are in the old package.
    """
    old, package, boothush = (Path(p).resolve(strict=True) for p in (old, package, boothush))
    require(not package.is_relative_to(old) and not package.is_relative_to(g.ROOT)
            and not (package/g.MENU).exists() and not (package/"garage").exists(),
            "use a fresh private package")
    previous = g.audit(old)
    src = Converted(old)
    engine = None
    if data:
        name = "Global/GLOBALB.BUN"
        engine = local(Path(data).resolve(strict=True), name).read_bytes()
        require(digest(engine) == previous["inputs"][name], "the game data does not match the cache")
        engine = g.convert.unpack(engine)
    cars, tracks, tunes = (previous[key] for key in ("cars","tracks","tunes"))
    require(len(cars) == 20 and len(tracks) == 8 and len(tunes) == 4, "need a full 0.7 garage")
    base = local(package,"nsfu.images.json").read_bytes()
    manifest = json.loads(base)
    board = manifest["board_id"]
    require(board in g.machine.PINS, "need a v17 through v19 destination")
    contract = g.machine.contract(boothush, board)
    abi = contract["guest_abi"]
    require(abi["version"] == g.BOARDS[board] and contract["board_lock_sha256"] == manifest["board_lock_sha256"]
            == g.machine.PINS[board]
            == json.loads(local(package, board+".lock.json").read_bytes())["lock_sha256"],
            "board contract mismatch")
    slots = [img["path"] for img in manifest["images"]]
    require(all(slots.count(name)==1 for name in LAYERS | {"race.arm","gear.bin","mesh.pvr","damage.bin"}),
            "incomplete v17 through v19 base")
    records = (package/"diagnostics"/"records.json").is_file()
    menu = g.picker(board, cars, tracks, tunes,
                    machine_file=g.machine.board_file(package, board+".lock.json").suffix == ".bhm",
                    records=records)
    index = dict(version=2, board=board, crew=True, base_sha256=digest(base), launcher_sha256=digest(menu),
                 cars=cars, tracks=tracks, tunes=tunes, profiles={}, courses={}, views={},
                 inputs=previous["inputs"], art_sources=previous["art_sources"],
                 converted_from=digest(local(old,"garage/index.json").read_bytes()),
                 source={p.relative_to(g.ROOT).as_posix(): digest(p.read_bytes()) for p in
                         [Path(__file__).resolve(),Path(g.__file__).resolve(),
                          Path(powertrain.__file__).resolve(),Path(chassis.__file__).resolve(),
                          Path(parts.__file__).resolve(),g.SRC/"race.c",
                          g.SRC/"guest.ld",*sorted(g.SRC.glob("*.h"))]})
    if data:
        import instruments
        index["titles"] = {str(track): instruments.title(data, track) for track in tracks}
        index["parts"] = {}
    mixes = parts.every({car: powertrain.find_record(engine,car) for car in cars} if engine else {})
    with tempfile.TemporaryDirectory(dir=package) as scratch:
        tmp = Path(scratch)
        folder = tmp/"garage"
        folder.mkdir()
        store = g.Store(folder, package, manifest)
        programs, drivers, courses = {}, {}, {}
        inv = local(package,"diagnostics/inverse.h").read_bytes()
        (tmp/"optics.h").write_bytes(local(package,"diagnostics/optics.h").read_bytes())
        for track in tracks:
            rows, meta, radar, rear = src.recover(track)
            if scenery:
                import visuals
                before = rows
                rows, meta = visuals.route(scenery, track, tmp)
                print(f"{track}: {moved(before, rows, meta)} of {len(rows)} sectors differ from the old road away from a jump")
            else:
                (tmp/"radar.h").write_text(radar,encoding="ascii")
                (tmp/"rear_art.h").write_text(rear,encoding="ascii")
            courses[track] = meta
            programs[track] = store.put(g.course_image(tmp,abi,rows,meta,inv,True,records))
            if records:
                drivers[track] = g.course_image(tmp,abi,rows,meta,inv,True,records,line.driver_flags())
            layers = art(track)
            require(set(layers)==LAYERS and len(layers["city.bin"])==580*len(rows),
                    "course art and geometry disagree")
            index["courses"][str(track)] = {k:store.put(v) for k,v in layers.items()}
        for car in cars:
            mesh = store.put(src.read(previous["views"][car]))
            index["views"][car] = mesh
            record = engine and powertrain.find_record(engine,car)
            if record:
                index["parts"][car] = store.put(mixes[car])
            for tune in tunes:
                old_images = src.profile(car,1001,tune)
                body, gear = [store.put(src.read(old_images[i])) for i in (-2,src.slots.index("gear.bin"))]
                power = store.put(tuning(src.read(old_images[-1]),record,tune))
                for track in tracks:
                    name = f"{car}-{track}-{tune}.json"
                    layers = dict(index["courses"][str(track)], **{"mesh.pvr":mesh})
                    raw = encoded(g.selection(manifest,programs[track],body,power,gear,art=layers))
                    (folder/name).write_bytes(raw)
                    index["profiles"][name] = digest(raw)
        index["images"] = store.entries
        (folder/"index.json").write_bytes(encoded(index))
        (tmp/g.MENU).write_bytes(menu)
        folder.rename(package/"garage")
        (tmp/g.MENU).rename(package/g.MENU)
        line.keep(package, drivers)
        print(json.dumps(line.tell(package, courses)))
    return g.audit(package)
