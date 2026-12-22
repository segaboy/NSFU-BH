# SPDX-License-Identifier: Apache-2.0
"""Add a private stock RX7 Drift Track 2 profile to a v19 game package.

Adapted from Michael Malura's re-nfsu engine/assets/track_data.cpp.
The guest uses route crossings in place of full world-space zone polygons.
"""
import argparse
import json
from pathlib import Path
import struct
import subprocess
import tempfile

from PIL import Image

import build
import garage as g
from garage import convert, digest, local, machine, powertrain, require
import city
import instruments
import line
import markers
import nightscape
import visuals
from textures import TextureIndex


TRACK = 1302
ROUTE = "Tracks/TRACKB1302.lzc"
WORLD = "Tracks/STREAML1RB.BUN"
TEXTURES = ["Tracks/TEX1302TRACK.BIN", WORLD, "Tracks/STREAML1RB_1302.BUN", visuals.STREAM]
MANIFEST = "DriftCourse.images.json"
FOLDER = "DriftCourse"


def zones(raw, points):
    """Project forward, type-6 polygon centres onto the rotated guest path."""
    blocks = [(a,b) for t,a,b in convert.chunks(raw,recursive=True) if t==0x3414a]
    require(len(blocks)==1 and 32 <= len(points) <= 4096, "missing or ambiguous zone table")
    start, end = blocks[0]
    require(0 < end-start <= 180*256 and (end-start)%180==0, "invalid track zone count")
    distances = [8*i for i in range(len(points)+1)]
    rows = []
    for pos in range(start,end,180):
        kind, selector = struct.unpack_from("<i20xi",raw,pos)
        if kind!=6 or selector>0:
            continue
        count, = struct.unpack_from("<i",raw,pos+0x38)
        require(3 <= count <= 8, "invalid drift polygon")
        vertices = [complex(*struct.unpack_from("<ff",raw,pos+0x3c+i*8)) for i in range(count)]
        require(all(abs(v.real)<=4096 and abs(v.imag)<=4096 for v in vertices), "invalid drift vertex")
        centre = sum(vertices)/count
        require(min(abs(centre-p) for p in points)<32, "drift zone off route")
        distance = round(256*markers.project(centre,points,distances))
        first, later = struct.unpack_from("<i12xi",raw,pos+0x94)
        require(0 < distance < distances[-1]*256 and 0 <= first <= 100000 and 0 <= later <= 100000,
                "invalid drift scoring zone")
        rows.append((distance, first, later))
    require(len(rows)==4 and len({r[0] for r in rows})==4, "expected four forward zones on Drift Track 2")
    return sorted(rows)


def convert_course(root, tmp, package):
    """Convert and verify a private course without launching the compiler or emulator."""
    meta = dict(course=str(TRACK), car="RX7", tune=0, sha256={})

    def read(name):
        data = local(root,name).read_bytes()
        meta["sha256"][name] = digest(data)
        return convert.unpack(data)

    raw = read(ROUTE)
    road = convert.road_geometry(raw,read(WORLD),meta)
    require(32<=len(road)<=4096 and meta["projected_gates"]>=1 and
            0 < meta["split1_q24"] < meta["split2_q24"] < 1<<24, "invalid drift route")
    # Only the start marker exists here. The two intermediate timing gates use
    # the converter's standard 33% and 66% fallback. Scoring is independent.
    points = convert.centreline(raw,{})
    meta["zones"] = zones(raw,points)
    header = ["#pragma once", "#define NSFU_DRIFT_COURSE 1",
              f"#define DRIFT_ZONES {len(meta['zones'])}", "static const int drift_zones[][3]={"]
    header.extend("{%d,%d,%d}," % row for row in meta["zones"])
    (tmp/"drift_zones.h").write_text("\n".join(header+["};",""]),encoding="ascii")
    visuals.headers(root,TRACK,tmp,ta=True)

    # Use RB's own geometry and shoulder materials, the track's sky, map and
    # unmarked drift asphalt, and shared RA materials for the distant skyline.
    for name in TEXTURES:
        if name not in meta["sha256"]:
            meta["sha256"][name] = digest(local(root,name).read_bytes())
    index = TextureIndex(root,TEXTURES)
    sky, towers = nightscape._skyline(index,TRACK,True)
    pages, palettes, data = city.bake(root,TRACK,ta=True,urban=True)
    asphalt = index.require("RDP_ROADSTRIP_DRIFT_MA").convert("RGB")
    asphalt = asphalt.resize((256,256),Image.Resampling.LANCZOS)
    strip = visuals.indexed(nightscape._grade(asphalt,(.73,.79,.89)))
    surface = visuals.surface([strip,*zip(pages,palettes),visuals.effects(index,[]),instruments.bake(root,TRACK)])
    require(len(data)==len(road)*580 and len(sky)==983040 and len(towers)==524288 and
            len(surface)==1048576, "unexpected drift graphics layout")
    counts = [c[0] for c in struct.iter_unpack("<I576x",data)]
    require(0 < max(counts) <= 16, "empty or overflowing drift scenery")
    meta.update(sectors=len(road), panels=sum(counts))
    art = {"surface.vram":surface,"city.bin":data,"night.rgb565":sky,"sky.vdp2":towers}

    base = machine.read(local(package,"diagnostics/course.manifest.json"))
    power = machine.read(local(package,"diagnostics/powertrain.json"))
    model = "Cars/RX7/GEOMETRY.BIN"
    engine = "Global/GLOBALB.BUN"
    body = g.body_image("RX7",convert.car_shell(read(model),{},"RX7"))
    tune, shifts = powertrain.compile_record(powertrain.find_record(read(engine),"RX7"),0)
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
        for name in (MANIFEST,FOLDER,"Drift-Track-NSFU-BH.cmd","drift-track.json"):
            require(not (pkg/name).exists() and not (pkg/name).is_symlink(), "use a fresh profile destination")
    with tempfile.TemporaryDirectory(dir=pkg.parent if convert_only else pkg) as scratch:
        tmp = Path(scratch)
        road,meta,art,body,tune = convert_course(root,tmp,pkg)
        if not convert_only:
            contract = machine.contract(boothush.resolve(strict=True),board)
            require(contract["board_lock_sha256"]==lock["lock_sha256"] and
                    contract["guest_abi"]==lock["guest_abi"], "v19 contract mismatch")
            inv = local(pkg,"diagnostics/inverse.h").read_bytes()
            def program(*extra):
                return g.course_image(tmp,contract["guest_abi"],road,meta,inv,True,
                                      records=(pkg/"diagnostics/records.json").is_file(),drift=True,extra=extra)
            race = program()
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
                    "--check-stream","--check-stream --inspect-bank 3do.dram_2m:0x187000:100")
                (tmp/"Drift-Track-NSFU-BH.cmd").write_text(launcher,encoding="ascii",newline="\r\n")
            # The test driver slides through one lap of this very build.
            played = {row["path"]:(tmp if row["path"].startswith(FOLDER+"/") else pkg)/row["path"]
                      for row in profile["images"]}
            slot, = (row["path"] for row in profile["images"] if row["sha256"]==digest(race))
            played[slot] = tmp/"driver.arm"
            played[slot].write_bytes(program(*line.driver_flags()))
            (tmp/"lap").mkdir()
            presses, state = line.play(pkg,profile,played,line.CLUB,line.TRACK_S,tmp/"lap")
            require(state["phase"] in (4,5), "the test driver did not finish its lap")
            build.dump(tmp/"drift-track.json",line.replay(presses))
            assets.rename(pkg/FOLDER)
            (tmp/MANIFEST).rename(pkg/MANIFEST)
            (tmp/"drift-track.json").rename(pkg/"drift-track.json")
            if (tmp/"Drift-Track-NSFU-BH.cmd").exists():
                (tmp/"Drift-Track-NSFU-BH.cmd").rename(pkg/"Drift-Track-NSFU-BH.cmd")
            build.checksums(pkg)
    return dict(course=TRACK, sectors=meta["sectors"], panels=meta["panels"], zones=len(meta["zones"]),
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
