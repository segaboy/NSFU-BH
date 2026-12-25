# SPDX-License-Identifier: Apache-2.0
"""Prove individual display inputs by changing only one private preload per run."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import tempfile

import numpy as np

if __package__:
    from . import nsfu_machine as machine
    from .replay import require, run, dump, sha
    from .roster import V15_HASH, V16_HASH, V17_HASH, V18_HASH, V19_HASH, V20_HASH, V21_HASH, V22_HASH
else:
    import nsfu_machine as machine
    from replay import require, run, dump, sha
    from roster import V15_HASH, V16_HASH, V17_HASH, V18_HASH, V19_HASH, V20_HASH, V21_HASH, V22_HASH


BOARDS = {V15_HASH: 15, V16_HASH: 16, V17_HASH: 17, V18_HASH: 18, V19_HASH: 19, V20_HASH: 20, V21_HASH: 21, V22_HASH: 22}
BODY_BYTES = 1024 * 1024 * 2
LAMP_BYTES = 48 * 24 * 2
RACE_FIELDS = ("tick","phase","distance","lateral","speed","opponent","keys","countdown")


def blank(name,raw,version=15):
    payload=bytearray(raw)
    if name=="fleet.pvr":
        require(len(raw)>0x80000,"truncated field atlas")
        payload[:0x80000]=bytes(0x80000)
    elif name=="mesh.pvr":
        # Preserve metadata and the indexed vertices following the ARGB1555 atlas.
        require(len(payload)>=BODY_BYTES,"truncated body atlas")
        payload[:BODY_BYTES]=bytes(BODY_BYTES)
    elif name=="car.vram" and version>=16:
        # Only the two red tail lamp stamps. Retain mounts, reverse lamps,
        # the intervening padding, exhaust and shadow textures.
        require(len(payload)==524288,"unexpected VDP1 preload size")
        for pos in (0x64000,0x65000):
            payload[pos:pos+LAMP_BYTES]=bytes(LAMP_BYTES)
    elif name=="car.vram":
        # Leave mounts, shadow and brake lights intact.
        size=11*176*104*2
        payload[4096:4096+size]=bytes(size)
    elif name=="surface.vram":
        # Remove only the instrument page. Every palette remains in place.
        for y in range(256,512):
            addr=y*2048+1792
            payload[addr:addr+256]=bytes(256)
    elif name=="city.bin":
        # Keep geometry, workload and command timing fixed. Collapse UVs
        # to one texel per page using only the low work RAM records.
        require(len(payload)%580==0,"unknown sector format")
        for off in range(0,len(payload),580):
            count=int.from_bytes(payload[off:off+4],"little")
            require(count<=16,"invalid panel count")
            for p in range(count):
                for vertex in range(4):
                    uv=off+8+36*p+8*vertex+6
                    payload[uv:uv+2]=bytes(2)
    else:
        require(name in ("night.rgb565","sky.vdp2"),"unknown intervention")
        payload=bytearray(len(raw))
    require(len(payload)==len(raw) and payload!=raw,"no preload change")
    return payload


def frame(path):
    raw=sorted((path/"movie"/"frames").glob("*.ppm"))[-1].read_bytes()
    magic,size,depth,pixels=raw.split(b"\n",3)
    require(magic==b"P6" and size==b"640 480" and depth==b"255","unexpected video format")
    return np.frombuffer(pixels,dtype=np.uint8).reshape(480,640,3)


def check_capture(package,stage,manifest):
    """Check the actual boot segments, including both images in Dreamcast VRAM."""
    capture=json.loads((stage/"movie"/"run_manifest.json").read_bytes())
    version=BOARDS.get(manifest["board_lock_sha256"],0)
    require(capture["lock_sha256"]==manifest["board_lock_sha256"] and version>=16 and capture["input_sha256"]==sha(package/"drive.json"),
            "incorrect board or replay")
    def identity(i):
        return i["target_id"],i.get("offset",0),i["sha256"]
    require(list(map(identity,manifest["images"]))==list(map(identity,capture["guest_image_segments"])),
            "unexpected guest image segment")
    if version>=17:
        sky=capture["devices"]["saturn.vdp2"]
        require(sky["enabled"] and sky["register_writes"] and sky["pixels_read"],"missing VDP2 scanout")
    pvr=capture["devices"]["dreamcast.pvr2_clx2"]
    vdp=capture["devices"]["saturn.vdp1"]
    require(pvr["ta_triangles"] and pvr["ta_texture_reads"] and vdp["sprites"] and vdp["texture_reads"],
            "missing body or lamp texture reads")
    sample=capture["video"]["samples"][-1]
    picture=sorted((stage/"movie"/"frames").glob("*.ppm"))[-1]
    require(picture.name==sample["file"] and sha(picture)==sample["sha256"],"stale captured frame")
    return dict(publication=sample["publication"],frame_sha256=sample["sha256"],
                ta_triangles=pvr["ta_triangles"],vdp1_sprites=vdp["sprites"])


def check_bounds(name,version,bounds):
    x0,y0,x1,y1=bounds
    if version>=16 and name in ("mesh.pvr","car.vram"):
        require(125<=x0<=x1<=515 and 205<=y0<=y1<=460,
                f"{name} changed pixels outside the live car area")
    elif name=="car.vram":
        require(x0>=221 and x1<419 and y0>=260 and y1<430,
                "chase view leaked beyond its device rectangle")


def prove(package,out):
    require(not out.resolve().is_relative_to(package.resolve()),"use a fresh sibling evidence path")
    manifest=json.loads((package/"nsfu.images.json").read_bytes())
    key=manifest["board_lock_sha256"]
    require(key in BOARDS,"v15 through v22 data package required")
    version=BOARDS[key]
    if version>=16:
        locations={row["path"]:(row["target_id"],row.get("offset",0)) for row in manifest["images"]}
        require(locations.get("night.rgb565")==("dreamcast.vram_8m",0)
                and locations.get("mesh.pvr")==("dreamcast.vram_8m",0x100000)
                and locations.get("car.vram")==("saturn.vdp1_vram_512k",0),
                "invalid mesh, skyline or lamp preload")
    out.mkdir(parents=True,exist_ok=False)
    def drive(p,stage):
        stats=run(p,out/stage,1.72,"drive","off",True,5)
        require(stats["state"]["phase"]==1 and not stats["late"],"unstable countdown")
        if version>=16:
            stats["capture"]=check_capture(p,out/stage,manifest)
        return stats,frame(out/stage)
    base,image=drive(package,"base")
    report=dict(board=key,exe=base["host_sha256"],tests={})
    if version>=16:
        report.update(reference=base["capture"],pcm_sha256=base["pcm_sha256"],
                      gameplay={k:base["state"][k] for k in RACE_FIELDS})
    with tempfile.TemporaryDirectory(dir=out) as folder:
        scratch=Path(folder)
        lock=f"idea0002-full-v{version}.lock.json"
        if (package/"diagnostics/metro.json").is_file():
            (scratch/"diagnostics").mkdir()
            shutil.copyfile(package/"diagnostics/metro.json",scratch/"diagnostics/metro.json")
        boards = {lock, machine.board_file(package, lock).name}
        for name in [machine.CLI,"drive.json",*boards]+[i["path"] for i in manifest["images"]]:
            src=(package/name).resolve(strict=True)
            require(src.parent==package.resolve() and src.name==name,"non-local image")
            shutil.copy2(src,scratch/name)
        for item in manifest["images"]:
            require(sha(scratch/item["path"])==item["sha256"],"input checksum mismatch")
        targets=("car.vram","city.bin","night.rgb565","surface.vram")
        if version>=16:
            if version>=17:
                targets=(*targets,"sky.vdp2")
            targets=("mesh.pvr",*targets)
            if "fleet.pvr" in locations:
                require(locations["fleet.pvr"]==("dreamcast.vram_8m",0x380000),"field address mismatch")
                targets=("fleet.pvr",*targets)
        for name in targets:
            item,=[i for i in manifest["images"] if i["path"]==name]
            raw=(package/name).read_bytes()
            old=item["sha256"]
            altered=blank(name,raw,version)
            (scratch/name).write_bytes(altered)
            item["sha256"]=sha256(altered).hexdigest()
            dump(scratch/"nsfu.images.json",manifest)
            changed,view=drive(scratch,name.split(".")[0])
            for field in ("frames","host_sha256","pcm_sha256"):
                require(base[field]==changed[field],"unrelated change in "+field)
            for field in RACE_FIELDS:
                require(base["state"][field]==changed["state"][field],"race changed "+field)
            ys,xs=np.where(np.any(image!=view,axis=2))
            require(len(xs)>100,"no material visual effect for "+name)
            bounds=[int(x) for x in (xs.min(),ys.min(),xs.max(),ys.max())]
            check_bounds(name,version,bounds)
            report["tests"][name]=dict(original=old,substitute=item["sha256"],
                                       changed_pixels=len(xs),bounds=bounds)
            if version>=16:
                require(changed["capture"]["publication"]==base["capture"]["publication"],
                        "different frame sampled")
                report["tests"][name].update(changed["capture"],pcm_sha256=changed["pcm_sha256"])
            print(name,len(xs),bounds,flush=True)
            (scratch/name).write_bytes(raw)
            item["sha256"]=old
    dump(out/"layers.json",report)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package",type=Path)
    parser.add_argument("out",type=Path)
    args=parser.parse_args()
    prove(args.package,args.out)
