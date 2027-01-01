# SPDX-License-Identifier: Apache-2.0
"""Incremental build from a trusted local 0.7 package and existing converted scenery.
This path never opens an installer, retail data, a save or an executable from the source.
"""
from hashlib import sha256
import json
from pathlib import Path
import struct

import city
import convert
import grid
import polygons
import powertrain
import visuals
from convert import require


def _looks(old):
    """In an older city a panel has only the number of its page. Say where the GPU finds the page and its palette."""
    result=bytearray(old)
    for at in range(0,len(old),city.STRIDE):
        count=min(struct.unpack_from("<I",old,at)[0],city.DRAWN[0][0])  # The street program never drew more.
        end=at+4+count*city.QUAD.size
        result[end:at+city.STRIDE]=bytes(at+city.STRIDE-end)
        struct.pack_into("<I",result,at,count)
        looks=[]
        for i in range(count):
            word,=struct.unpack_from("<I",old,at+4+i*city.QUAD.size)
            window=word>>24==0xe2
            page=word>>20&15 if window else word
            require(page<3,"unknown texture page")
            x,y,row=visuals.PAGES[1+page]
            struct.pack_into("<I",result,at+4+i*city.QUAD.size,word if window else 0xe2000000)
            looks.append(row<<22|0x80|y//256<<4|x//64)
        city.describe(result,at,count,looks)
    return bytes(result)


class Previous:
    def __init__(self,root,data=None,cache=None):
        """With game data, the streets are converted again and kept in the folder cache."""
        self.root=Path(root).resolve(strict=True)
        self.data,self.cache=data,cache
        self.checks=json.loads((self.root/"checksums.json").read_bytes())
        self.index=json.loads((self.root/"garage/index.json").read_bytes())
        require(self.index["board"]=="idea0002-full-v16","need a complete local v16 garage")
        self.catalog={}
        for f in [] if data else (self.root.parent/"art-cache").glob("*.dat"):
            if f.is_symlink() or not 2555904<f.stat().st_size<3605000:
                continue
            blob=f.read_bytes()
            if sha256(f.stem.encode()+blob[32:]).digest()!=blob[:32]:
                continue
            n=struct.unpack_from("<I",blob,32)[0]
            if n>512:
                continue
            meta=json.loads(blob[36:36+n])
            if "sectors" in meta and len(blob)==36+n+2555904+580*meta["sectors"]:
                self.catalog.setdefault((meta["sectors"],meta["panels"]),[]).append(f)

    def read(self,path,expected):
        f=(self.root/path).resolve(strict=True)
        require(f.is_relative_to(self.root) and f.stat().st_size<4000000,"invalid converted object")
        raw=f.read_bytes()
        require(sha256(raw).hexdigest()==expected,"changed converted object")
        return raw

    def headers(self,tmp,data=None):
        """Copy the converted headers. With game data, add the car's chassis. If the streets come from there as well, so does the
        road, because only that one has the ramps and gaps."""
        src=self.root/"diagnostics"
        for name in ("course.h","car.h","course.manifest.json","powertrain.json","radar.h","rear_art.h","art.json"):
            p=(src/name).resolve(strict=True)
            require(p.is_relative_to(src) and p.stat().st_size<2000000,"invalid local diagnostic")
            (tmp/name).write_bytes(p.read_bytes())
        if self.data:
            convert.convert(tmp/"course.h",self.data)
            visuals.headers(self.data,1001,tmp,ta=True)
        if data:
            # A 0.7 package has no chassis. Convert its car again and require
            # the same source and the same engine.
            car=(tmp/"car.h").read_bytes()
            old=json.loads((tmp/"powertrain.json").read_bytes())
            new=powertrain.bake(data,tmp/"car.h",old["car"],old["tune"])
            require(all(new[k]==old[k] for k in ("source_sha256","shifts")) and
                    (tmp/"car.h").read_bytes().startswith(car),"the game data does not match the cache")
            (tmp/"powertrain.json").write_text(json.dumps(new),encoding="utf-8")
        polygons.optics(tmp/"optics.h")

    def course(self,track):
        if self.data:
            return visuals.Library(self.data,self.cache,ta=True,vdp2=True).course(track)
        def old(name):
            item=self.index["courses"][str(track)][name]
            return self.read(Path("garage")/item["path"],item["sha256"])
        panels=old("city.bin")
        key=(len(panels)//580,sum(r[0] for r in struct.iter_unpack("<I576x",panels)))
        possible=self.catalog.get(key,[])
        require(len(possible)<=1,"ambiguous local scene, rebuild from original source")
        if not possible:
            # Retain the old PVR2 composite and legacy walls without inventing
            # unverified buildings. Transparent Saturn plane on these routes.
            return {"night.rgb565":old("night.rgb565"),"surface.vram":old("surface.vram"),
                    "city.bin":_looks(panels),"sky.vdp2":bytes(524288),"pictures.bin":bytes(4)}
        f=possible[0]
        raw=f.read_bytes()
        require(sha256(f.stem.encode()+raw[32:]).digest()==raw[:32],"changed cache")
        data=raw[36+struct.unpack_from("<I",raw,32)[0]:]
        # Check unchanged per-sector counts and corresponding instrument map.
        prior=old("surface.vram")
        surface=data[983040:2031616]
        require(all(panels[i:i+4]==data[2555904+i:2555908+i] for i in range(0,len(panels),580))
                and all(prior[i:i+256]==surface[i:i+256] for i in range(256*2048+1792,1048576,2048)),
                "local route signature mismatch")
        return {"night.rgb565":data[:983040],"surface.vram":surface,
                "sky.vdp2":data[2031616:2555904],"city.bin":_looks(data[2555904:2555904+len(panels)]),
                "pictures.bin":data[2555904+len(panels):] or bytes(4)}

    def images(self,tmp):
        blobs=self.course(1001)
        blobs["car.vram"]=visuals.saturn()  # Lamps, flame and shadow. Nothing converted.
        blobs["mesh.pvr"]=self.read("mesh.pvr",self.checks["mesh.pvr"])
        meta=json.loads((tmp/"art.json").read_bytes())
        meta["converted_images"]={k:sha256(v).hexdigest() for k,v in blobs.items()}
        (tmp/"art.json").write_text(json.dumps(meta,indent=2),encoding="utf-8")
        return list(blobs.items())

    def field(self,out,tmp,manifest):
        data=self.read("fleet.pvr",self.checks["fleet.pvr"])
        meta=json.loads((self.root/"diagnostics/fleet.json").read_bytes())
        require(len(data)==989152 and meta["models"][3]["triangles"]==114,"unexpected field layout")
        raw,counts=grid.traffic_lists(bytearray(data),meta["models"])
        meta["models"]=counts
        meta["cars"]+=["GOLF","GOLF"]
        (tmp/"fleet.json").write_text(json.dumps(meta,indent=2),encoding="utf-8")
        (out/"fleet.pvr").write_bytes(raw)
        manifest["images"].append(dict(target_id="dreamcast.vram_8m",offset=grid.BASE,path="fleet.pvr",
                                       data_only=True,sha256=sha256(raw).hexdigest()))
