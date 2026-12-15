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
    from .replay import require, run, dump, sha
    from .roster import V15_HASH
else:
    from replay import require, run, dump, sha
    from roster import V15_HASH


def blank(name,raw):
    payload=bytearray(raw)
    if name=="car.vram":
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
        require(name=="night.rgb565","unknown intervention")
        payload=bytearray(len(raw))
    require(len(payload)==len(raw) and payload!=raw,"no preload change")
    return payload


def frame(path):
    raw=sorted((path/"movie"/"frames").glob("*.ppm"))[-1].read_bytes()
    magic,size,depth,pixels=raw.split(b"\n",3)
    require(magic==b"P6" and size==b"640 480" and depth==b"255","unexpected video format")
    return np.frombuffer(pixels,dtype=np.uint8).reshape(480,640,3)


def prove(package,out):
    require(not out.resolve().is_relative_to(package.resolve()),"use a fresh sibling evidence path")
    manifest=json.loads((package/"nsfu.images.json").read_bytes())
    require(manifest["board_lock_sha256"]==V15_HASH,"v15 data package required")
    out.mkdir(parents=True,exist_ok=False)
    def drive(p,stage):
        stats=run(p,out/stage,1.72,"drive","off",True,5)
        require(stats["state"]["phase"]==1 and not stats["late"],"unstable countdown")
        return stats,frame(out/stage)
    base,image=drive(package,"base")
    report=dict(board=V15_HASH,exe=base["host_sha256"],tests={})
    with tempfile.TemporaryDirectory(dir=out) as folder:
        scratch=Path(folder)
        for name in ["boothush.exe","drive.json","idea0002-full-v15.lock.json"]+[i["path"] for i in manifest["images"]]:
            src=(package/name).resolve(strict=True)
            require(src.parent==package.resolve() and src.name==name,"non-local image")
            shutil.copyfile(src,scratch/name)
        for item in manifest["images"]:
            require(sha(scratch/item["path"])==item["sha256"],"input checksum mismatch")
        for name in ("car.vram","city.bin","night.rgb565","surface.vram"):
            item,=[i for i in manifest["images"] if i["path"]==name]
            raw=(package/name).read_bytes()
            old=item["sha256"]
            altered=blank(name,raw)
            (scratch/name).write_bytes(altered)
            item["sha256"]=sha256(altered).hexdigest()
            dump(scratch/"nsfu.images.json",manifest)
            changed,view=drive(scratch,name.split(".")[0])
            for field in ("frames","host_sha256","pcm_sha256"):
                require(base[field]==changed[field],"unrelated change in "+field)
            for field in ("tick","phase","distance","lateral","speed","opponent","keys","countdown"):
                require(base["state"][field]==changed["state"][field],"race changed "+field)
            ys,xs=np.where(np.any(image!=view,axis=2))
            require(len(xs)>100,"no material visual effect for "+name)
            bounds=[int(x) for x in (xs.min(),ys.min(),xs.max(),ys.max())]
            if name=="car.vram":
                require(xs.min()>=221 and xs.max()<419 and ys.min()>=260 and ys.max()<430,
                        "chase view leaked beyond its device rectangle")
            report["tests"][name]=dict(original=old,substitute=item["sha256"],
                                       changed_pixels=len(xs),bounds=bounds)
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
