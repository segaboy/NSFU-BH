# SPDX-License-Identifier: Apache-2.0
"""Add a private stock RX7 14th and Vine Construction drag profile to a v19 game package.

Adapted from Michael Malura's re-nfsu engine/assets/track_data.cpp.
The guest uses distance and lane masks for the two construction barriers.
"""
import argparse
import json
from pathlib import Path
import struct
import subprocess
import tempfile

import build
import garage as g
from garage import convert, digest, local, machine, powertrain, require
import city
import instruments
import nightscape
import visuals
from textures import TextureIndex


TRACK = 1201
ROUTE = "Tracks/TRACKB1201.lzc"
WORLD = "Tracks/STREAML1RB.BUN"
TEXTURES = ["Tracks/TEX1201TRACK.BIN", "Tracks/STREAML1RB_1201.BUN", WORLD, visuals.STREAM]
MANIFEST = "DragCourse.images.json"
FOLDER = "DragCourse"


def closures(raw, points):
    """Find the two inside barrier faces crossing the strip's outside lanes."""
    blocks = [(a,b) for t,a,b in convert.chunks(raw) if t == 0x34132]
    require(len(blocks) == 1, "missing or ambiguous drag collision table")
    a,b = blocks[0]
    require(0 < b-a <= 32*65536 and (b-a)%32 == 0, "invalid drag polygon table")
    axis = points[-1] - points[0]
    require(abs(axis) > 0, "degenerate drag path")
    basis = axis.conjugate() / abs(axis)
    rows = set()
    for flags,_,*coords in struct.iter_unpack("<3xBh2x12h",memoryview(raw)[a:b]):
        if (flags & 10) != 2:
            continue
        size = 4 if flags & 16 else 3
        local = [(complex(coords[i],coords[i+4])/8 - points[0])*basis for i in range(size)]
        lo,hi = min(p.real for p in local),max(p.real for p in local)
        lateral = [-p.imag for p in local]
        # Longitudinal barriers between the inner and outer lane centres.
        if (2.6 <= abs(lateral[0]) <= 5.9 and max(lateral)-min(lateral) < .2 and
                12 < hi-lo < 125 and 0 < lo < hi < 8*len(points)):
            rows.add((round(lo), round(hi), 1 if lateral[0] < 0 else 8))
    result = sorted(rows)
    require(len(result)==2 and result[0][1]<result[1][0] and {r[2] for r in result}=={1,8},
            "expected two distinct outer lane closures")
    return result


def convert_course(root, tmp, package):
    """Convert and verify a private course without launching the compiler or emulator."""
    meta = dict(course=str(TRACK), car="RX7", tune=0, sha256={})

    def read(name):
        data = local(root,name).read_bytes()
        meta["sha256"][name] = digest(data)
        return convert.unpack(data)

    raw = read(ROUTE)
    points = convert.drag_centreline(raw,meta)
    axis = points[1]-points[0]
    direction = [axis/abs(axis)]*len(points)
    heights,_ = convert.ground_and_walls(raw,points,direction,meta)
    scenery = convert.scenery_flags(read(WORLD),points,direction,heights,meta)
    # The fixed four-lane strip retains its full width behind temporary
    # barriers. The guest applies their collision masks at the measured ranges.
    cm = [round(h*100) for h in heights]
    road = [(0,b-a,700,flags) for a,b,flags in zip(cm,cm[1:]+cm[-1:],scenery)]
    require(all(abs(row[1]) <= 32767 for row in road), "invalid drag elevation")
    meta["closures"] = closures(raw,points)
    visuals.headers(root,TRACK,tmp,ta=True)

    # Prefer the local RB materials and use RA for shared skyline textures.
    for name in TEXTURES:
        if name not in meta["sha256"]:
            meta["sha256"][name] = digest(local(root,name).read_bytes())
    index = TextureIndex(root,TEXTURES)
    sky, towers = nightscape._skyline(index,TRACK,True)
    pages, palettes, data = city.bake(root,TRACK,ta=True,urban=True)
    strip = visuals.road(index)
    surface = visuals.surface([strip,*zip(pages,palettes),visuals.effects(index,[]),instruments.bake(root,TRACK)])
    require(len(data)==len(road)*580 and len(sky)==983040 and len(towers)==524288 and
            len(surface)==1048576, "unexpected drag graphics layout")
    counts = [c[0] for c in struct.iter_unpack("<I576x",data)]
    require(0 < max(counts) <= 16, "empty or overflowing drag scenery")
    meta.update(sectors=len(road), panels=sum(counts))
    art = {"surface.vram":surface,"city.bin":data,"night.rgb565":sky,"sky.vdp2":towers}

    base = machine.read(local(package,"diagnostics/course.manifest.json"))
    power = machine.read(local(package,"diagnostics/powertrain.json"))
    model = "Cars/RX7/GEOMETRY.BIN"
    engine = "Global/GLOBALB.BUN"
    body = g.body_image("RX7",convert.car_shell(read(model),{},"RX7"))
    record = powertrain.find_record(read(engine),"RX7")
    tune, shifts = powertrain.compile_record(record,0)
    import drag_tuning
    parameters,meta["drag_tuning"] = drag_tuning.compile_drag(record)
    header = ["#pragma once", "#define NSFU_DRAG_COURSE 1", "static const int drag_closures[2][3] = {"]
    header.extend("{%d,%d,%d}," % row for row in meta["closures"])
    (tmp/"drag_route.h").write_text("\n".join(header+["};",parameters,""]),encoding="ascii")
    require(not base["fixture"] and base["car"]==power["car"]=="RX7" and power["tune"]==0 and
            list(shifts)==power["shifts"] and meta["sha256"][engine]==power["source_sha256"] and
            all(meta["sha256"][p]==base["sha256"][p] for p in (model,visuals.STREAM)),
            "select the stock RX7 package and its original game data")
    return road,meta,art,body,g.tune_image(tune)


def prepare(package,data,boothush,convert_only=False):
    pkg,root = (Path(p).resolve(strict=True) for p in (package,data))
    require(not pkg.is_relative_to(root) and not any((p/".git").exists() for p in (pkg,*pkg.parents))
            and any(p.name=="org.segaboy.nsfu-bh" and p.parent.name=="Builds" for p in pkg.parents),
            "keep the package under Builds/org.segaboy.nsfu-bh outside Git and original media")
    board = machine.BOARD19
    lock = machine.lock_data(local(pkg,board+".lock.json"),board)
    manifest = machine.read(local(pkg,"nsfu.images.json"))
    require(manifest["board_id"]==board and manifest["board_lock_sha256"]==lock["lock_sha256"],
            "expected the pinned v19 machine")
    if not convert_only:
        for name in (MANIFEST,FOLDER,"Drag-NSFU-BH.cmd","drag.json"):
            require(not (pkg/name).exists() and not (pkg/name).is_symlink(), "use a fresh profile destination")
    with tempfile.TemporaryDirectory(dir=pkg.parent if convert_only else pkg) as scratch:
        tmp = Path(scratch)
        road,meta,art,body,tune = convert_course(root,tmp,pkg)
        if not convert_only:
            contract = machine.contract(boothush.resolve(strict=True),board)
            require(contract["board_lock_sha256"]==lock["lock_sha256"] and
                    contract["guest_abi"]==lock["guest_abi"], "v19 contract mismatch")
            inv = local(pkg,"diagnostics/inverse.h").read_bytes()
            race = g.course_image(tmp,contract["guest_abi"],road,meta,inv,True,
                                  records=(pkg/"diagnostics/records.json").is_file(),drag=True)
            assets = tmp/FOLDER
            assets.mkdir()
            store = g.Store(assets,pkg,manifest)
            sources = {row["path"]:row for row in manifest["images"]}
            require(art.keys() <= sources.keys() and {"race.arm","gear.bin","damage.bin"} <= sources.keys(),
                    "missing v19 game images")
            profile = g.selection(manifest,store.put(race),store.put(body),store.put(tune),
                                  dict(path="../gear.bin",sha256=sources["gear.bin"]["sha256"]),
                                  {name:store.put(data) for name,data in art.items()})
            # garage.selection addresses files one level below the package.
            # Here the manifest lives beside the base images instead.
            for row in profile["images"]:
                path = row["path"]
                row["path"] = path[3:] if path.startswith("../") else FOLDER+"/"+path
            (assets/"course.json").write_bytes(g.encoded(meta))
            (tmp/MANIFEST).write_bytes(g.encoded(profile))
            if (pkg/"Play-NSFU-BH.cmd").is_file():
                launcher=(pkg/"Play-NSFU-BH.cmd").read_text(encoding="ascii")
                launcher=launcher.replace("nsfu.images.json",MANIFEST).replace(
                    "--check-stream","--check-stream --inspect-bank 3do.dram_2m:0x187000:160")
                controls = ("echo NSFU-BH Drag   W gas   S brake   A/D lane   Space shift up   "
                            "S+Space shift down   F nitrous   E pause   R retry")
                launcher = "\n".join(controls if line.startswith("echo NSFU-BH ") else line
                                     for line in launcher.splitlines())+"\n"
                (tmp/"Drag-NSFU-BH.cmd").write_text(launcher,encoding="ascii",newline="\r\n")
            # Launch, four manual upshifts, nitrous and two lane taps.
            # The replay carries switch edges only. All outcomes are guest decisions.
            run = [(0,29),(1,40),(513,1),(1,16),(129,4),(641,1),(129,17),
                         (513,1),(1,66),(513,1),(1,56),(5,2),(1,80),(9,2),(1,290)]
            build.dump(tmp/"drag.json",build.schedule(run))
            assets.rename(pkg/FOLDER)
            (tmp/MANIFEST).rename(pkg/MANIFEST)
            (tmp/"drag.json").rename(pkg/"drag.json")
            if (tmp/"Drag-NSFU-BH.cmd").exists():
                (tmp/"Drag-NSFU-BH.cmd").rename(pkg/"Drag-NSFU-BH.cmd")
            build.checksums(pkg)
    return dict(course=TRACK, sectors=meta["sectors"], panels=meta["panels"], closures=meta["closures"],
                manifest=None if convert_only else str(pkg/MANIFEST))


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package",required=True,type=Path)
    parser.add_argument("--data",required=True,type=Path)
    parser.add_argument("--boothush",type=Path,default=machine.default_root())
    parser.add_argument("--convert-only",action="store_true")
    args = parser.parse_args()
    try:
        print(json.dumps(prepare(args.package,args.data,args.boothush,args.convert_only),indent=2))
    except (OSError,KeyError,ValueError,struct.error,subprocess.SubprocessError) as exc:
        parser.error(str(exc))
