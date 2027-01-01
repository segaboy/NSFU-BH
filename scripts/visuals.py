# SPDX-License-Identifier: Apache-2.0
"""Compile the private board's texture pages, display data and Saturn assets."""
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import tempfile

import numpy as np
import PIL
from PIL import Image

import city
import convert
from convert import require
import nightscape
from textures import TextureIndex

STREAM = "Tracks/STREAML1RA.BUN"
PAGES = [(640,0,500),(768,0,501),(896,0,502),(768,256,503),(640,256,504),(896,256,511)]
DEST = {"sky.vdp2":"saturn.vdp2_vram_512k","mesh.pvr":"dreamcast.vram_8m","night.rgb565":"dreamcast.vram_8m","surface.vram":"ps1.vram_1m",
        "city.bin":"saturn.work_ram_low_1m","car.vram":"saturn.vdp1_vram_512k","pictures.bin":"dreamcast.main_ram_16m"}
OFFSET = {"mesh.pvr":0x100000,"pictures.bin":0x10000}


def flags(abi):
    ta = (["-DNSFU_TA", "-DPVR2_FIFO_BASE="+str(int(abi["pvr2_fifo_base"])),
           "-DPVR2_VRAM_BASE="+str(int(abi["pvr2_vram_base"])),
           "-DPICTURES_BASE="+str(int(abi["st018_scratch_base"])+OFFSET["pictures.bin"])] if abi.get("version",15)>=16 else [])
    if abi.get("version",15)>=17:
        ta += ["-DSATURN_VDP2_BASE="+str(int(abi["saturn_vdp2_base"]))]
    return ta + ["-DNSFU_CITY","-DNSFU_INSTRUMENTS","-DNSFU_RADAR"] + ["-D"+key.upper()+"="+str(int(abi[key]))
        for key in ("saturn_vdp1_vram_base","saturn_vdp1_base","saturn_low_base")]


def pack555(rgb):
    r,g,b = np.asarray(rgb).clip(0,255).astype(np.uint16).T >> 3
    return 0x8000 | r | (g << 5) | (b << 10)


def indexed(picture):
    art = picture.convert("RGB").quantize(255)
    table = np.zeros(256,"<u2")
    rgb = np.array(art.getpalette()).reshape(-1,3)[:255]
    table[1:len(rgb)+1] = pack555(rgb)
    pixels = np.where(np.asarray(picture.convert("RGBA"))[:,:,3] >= 96,
                      np.asarray(art)+1, 0).astype(np.uint8)
    return pixels.tobytes(),table.tobytes()


def asphalt(idx):
    """The road of a drift track, which has no lanes."""
    layer = idx.require("RDP_ROADSTRIP_DRIFT_MA").convert("RGB").resize((256,256),Image.Resampling.LANCZOS)
    return indexed(nightscape._grade(layer,(.73,.79,.89)))


def road(idx):
    # Two lanes per tile. Feather the original worn painted strip into the
    # pavement, with a subdued specular response on the two sets of wheel ruts.
    layer = idx.require("RDP_ROAD_AA").convert("RGB")
    tex = np.asarray(layer.resize((256,256),Image.Resampling.BICUBIC),float)
    # The source has an existing blurred centre stripe at its left edge.
    # Sample clean material before replacing paint at the reduced lane scale.
    tex[:,:26] = tex[:,26:52]
    y,x = np.indices((256,256))
    wear = (np.cos((x+34)*np.pi/32)*.5+.5)**3
    noise = np.random.default_rng(2003).normal(0,1.9,x.shape)
    base = tex*[.76,.8,.88]+(noise-5*wear)[:,:,None]+[1,2,4]
    paint = np.asarray(idx.require("RDP_RD_INTERSECT_MA").convert("L"),float)
    change = (paint[:,:4]+56).clip(70,168)[:,:,None]
    base[76:171,126:130] = change[76:171]*[1.17,1.18,1.14]
    base[:,1:3] = base[:,8:10]*.5+change[:,:2]*[1.13,.96,.54]
    base[:,250:253] = base[:,245:248]*.5+change[:,:3]*[1.08,1.1,1.1]
    return indexed(Image.fromarray(base.clip(0,255).astype(np.uint8)))


def cloud(size, seed):
    """How thick a cloud of smoke is, from 0 to 1. It has billows of all sizes and ends within the picture."""
    rng = np.random.default_rng(seed)
    f = np.hypot(np.fft.fftfreq(size)[:,None],np.fft.fftfreq(size))*size
    billow = np.fft.ifft2(np.fft.fft2(rng.normal(size=(size,size)))/np.maximum(f,1.5)**1.9).real
    billow = ((billow-billow.mean())/billow.std()).clip(-2,2)/4+.5
    y,x = np.mgrid[-1:1:size*1j,-1:1:size*1j]
    fall = (1-np.hypot(x,y)/.98).clip(0,1)
    return ((fall*2.1).clip(0,1)*(.35+billow)-(1-fall)*.3).clip(0,1)


def grain(size, seed):
    """From 0 to 1, how thick a cloud must be to have a dot in each place. Neighbours differ most, so the dots of a thin cloud
    keep away from each other without a pattern."""
    f = np.hypot(np.fft.fftfreq(size)[:,None],np.fft.fftfreq(size))
    order = np.random.default_rng(seed).random((size,size))
    for _ in range(12):
        order = np.fft.ifft2(np.fft.fft2(order)*(1-np.exp(-(f/.3)**2))).real
        order = order.ravel().argsort().argsort().reshape(size,size)/size**2
    return order


def effects(idx, vehicles):
    # Additive headlight and sodium-lamp falloff. The anisotropic reflection
    # is broken up with the real road's luminance before 8-bit quantization.
    y,x = np.mgrid[-1:1:128j,-1:1:128j]
    rng = np.random.default_rng(2003)
    def mono(l,threshold=6):
        pic = Image.fromarray(l.clip(0,255).astype(np.uint8)).convert("RGBA")
        pic.putalpha(Image.fromarray(np.where(l>threshold,255,0).astype(np.uint8)))
        return pic
    page = Image.new("RGBA",(256,256))
    distance = np.sqrt(x*x+y*y)
    halo = (np.exp(-distance*4.8)*.72+np.exp(-distance*distance*80)*.36+
            np.exp(-abs(y)*68-abs(x)*3)*.32)
    # Narrow the outer fringe where keyed display pixels have no PS1
    # background to blend against. The lower half is used for reflections.
    page.paste(mono(halo*285,17+rng.uniform(0,25,x.shape)),(0,0))
    rough = np.asarray(idx.require("RDP_ROAD_BA").convert("L").resize((128,128)),float)
    ripples = rng.normal(size=(128,1))*0.36 + rng.normal(size=x.shape)*.12
    streak = np.exp(-np.abs(x)*4.9-y*y*2.4)*(rough*3+120)*(1+ripples)
    page.paste(mono(streak),(128,0))
    page.paste(idx.require("WAL_GUARDRAILOLD").convert("RGB").resize((128,64)),(0,128))
    page.paste(idx.require("RDP_WATERFRONTPAVEMENT").convert("RGB").resize((128,64)),(0,192))
    for j,raw in enumerate(vehicles):
        body = np.frombuffer(raw,dtype="<u2",count=176*104,offset=4096+5*176*104*2).reshape(104,176)
        r,g,b = [(body >> shift & 31).astype(float)*8 for shift in (0,5,10)]
        body_color = b>r+20
        tone = [b,g*.76,r*.45] if not j else [b*.83,b*.87,b*.95]
        pix = np.stack([np.where(body_color,t,c) for t,c in zip(tone,[r,g,b])]+
                       [np.where(body,255,0)],axis=-1).astype(np.uint8)
        art = Image.fromarray(pix)
        page.paste(art.crop(art.getbbox()).resize((128,64),Image.Resampling.LANCZOS),(128,128+64*j))
    pixels,table = indexed(page)
    if not vehicles:
        # The smoke of the tyres has 32 steps of light, and the palette of the mist in spray.h.
        art = np.frombuffer(pixels,np.uint8).reshape(256,256).copy()
        art[128:,128:] = np.round(cloud(128,7)*31)
        pixels = art.tobytes()
    return pixels,table


def surface(atlases,below=b""):
    """The memory of the PS1's GPU. below has rows of 640 halfwords from city.TOP on, under the picture."""
    require(len(atlases)==len(PAGES),"expected six pages")
    buf = bytearray(1<<20)
    for row in range(len(below)//1280):
        off = 2048*(city.TOP+row)
        buf[off:off+1280] = below[1280*row:1280*row+1280]
    for (x,y,c),(page,pal) in zip(PAGES,atlases):
        require(len(page)==65536 and len(pal) in (0,512),"bad texture page")
        for row in range(256):
            off = 2048*(y+row)+2*x
            buf[off:off+256] = page[row*256:row*256+256]
        buf[c*2048:c*2048+len(pal)] = pal
    return bytes(buf)


def image(name,raw):
    """An entry of the image list. The board takes main RAM without a program as plain data."""
    entry = dict(target_id=DEST[name],offset=OFFSET.get(name,0),path=name,sha256=sha256(raw).hexdigest())
    return entry if name=="pictures.bin" else dict(entry,data_only=True)


def saturn(frames=None,info=None):
    if frames is None:
        frames,info = b"",{"views":[]}
    else:
        require(len(frames)==11*176*104*2 and len(info["views"])==11,"bad chase views")
    mem = bytearray(524288)
    mem[4096:4096+len(frames)] = frames
    for i,view in enumerate(info["views"]):
        points = view["lights"][:2]+view["exhaust"][:2]
        require(len(points) in (3,4) and len(view["lights"])==2,"missing body anchors")
        if len(points)==3:
            points.append([-256,-256])
        struct.pack_into("<8h",mem,2048+i*16,*(n for pt in points for n in pt))
    def stamp(offset,rgb,mask):
        tex = np.where(mask,pack555(rgb.reshape(-1,3)).reshape(mask.shape),0).astype("<u2")
        require(offset>=4096+len(frames) and offset+tex.nbytes<=len(mem),"tail atlas overflow")
        mem[offset:offset+tex.nbytes] = tex.tobytes()
    # VDP1 cannot add light, and half of a dark pixel would darken the picture.
    # So every pixel of a glow is bright, and its edge thins out in dots.
    dots = np.array([[0,8,2,10],[12,4,14,6],[3,11,1,9],[15,7,13,5]])/16+1/32
    def glow(offset,power,color,core):
        color,core = np.array(color),np.array(core)
        rgb = color+(core-color)*((power-.6)/.6).clip(0,1)[:,:,None]
        stamp(offset,rgb,(power-.1)/.5>np.tile(dots,(power.shape[0]//4,power.shape[1]//4)))
    y,x = np.mgrid[-1:1:24j,-1:1:48j]
    lamp = np.exp(-np.hypot(x,y)*3.4)*1.3+np.exp(-abs(y)*9-abs(x)*2.6)*.4
    glow(0x64000,lamp,[165,12,6],[215,38,20])      # Tail
    glow(0x65000,lamp,[255,50,16],[255,190,150])   # Brake
    glow(0x66000,lamp,[190,200,215],[255,255,255]) # Reverse
    # The nitrous flame.
    y,x = np.mgrid[0:1:48j,-1:1:32j]
    width = .3+.42*np.sqrt(np.minimum(y*5,1))*(1-y)**.8
    heat = np.exp(-(x/width)**2*1.1)*(1-y)**.55*np.sqrt(np.minimum(y*14,1))
    glow(0x67000,heat*1.3,[30,110,255],[232,246,255])
    y,x = np.mgrid[-1:1:44j,-1:1:128j]
    stamp(0x68000,np.zeros((*x.shape,3)),x**4+y**4<1)
    # The smoke on the car: two clouds, each in three densities. The VDP1 leaves out every other pixel of the first two.
    for shape in range(2):
        thick = cloud(64,11+shape)
        order = grain(64,shape)*.92+.04
        for look in range(3):
            stamp(0x70000+0x2000*(2*look+shape),120+70*thick[:,:,None]*[1,1,1],thick*(.6,1.2,1)[look]>order)
    return bytes(mem)


class Library:
    """Immutable per-input cache. Never deserialize programs or object graphs."""
    def __init__(self,data,cache,ta=False,vdp2=False):
        self.vdp2=vdp2
        self.ta=ta
        self.root = Path(data).resolve(strict=True)
        self.cache = Path(cache)
        self.cache.mkdir(exist_ok=True,parents=True)
        require(self.cache.resolve().parent==self.cache.parent.resolve(),"unsafe cache path")
        self.dependencies = {}
        self.metadata = {}
        self.common = None

    def key(self,files):
        stamp = sha256((np.__version__+"/"+PIL.__version__).encode())
        for name in ["visuals.py","textures.py","convert.py",*files]:
            if name not in self.dependencies:
                base = Path(__file__).resolve().parent if name.endswith(".py") else self.root
                p = base
                for part in name.split("/"):
                    found = [f for f in p.iterdir() if f.name.casefold()==part.casefold()]
                    require(len(found)==1,"missing or ambiguous "+name)
                    p = found[0].resolve(strict=True)
                    require(p.is_relative_to(base),"unsafe asset "+name)
                require(p.is_file() and 0<p.stat().st_size<=convert.MAX_BYTES,"invalid asset "+name)
                self.dependencies[name] = sha256(p.read_bytes()).hexdigest()
            stamp.update((name+"="+self.dependencies[name]).encode())
        return stamp.hexdigest()

    def cached(self,label,key,generate,most=5000000):
        path = self.cache/(key+".dat")
        if path.is_file() and not path.is_symlink() and 38<=path.stat().st_size<most:
            blob = path.read_bytes()
            if sha256(key.encode()+blob[32:]).digest()==blob[:32]:
                n = struct.unpack_from("<I",blob,32)[0]
                self.metadata[label] = json.loads(blob[36:36+n])
                return blob[36+n:]
        data,info = generate()
        self.metadata[label] = info
        header = json.dumps(info,sort_keys=True).encode()
        blob = struct.pack("<I",len(header))+header+data
        with tempfile.NamedTemporaryFile(dir=self.cache,delete=False) as output:
            output.write(sha256(key.encode()+blob).digest()+blob)
        Path(output.name).replace(path)
        return data

    def vehicle(self,car):
        require(car in convert.CARS,"unrecognized car")
        key = self.key(["car_art.py","Cars/TEXTURES.BIN","Cars/PLATES/GEOMETRY.BIN","Global/GLOBALB.BUN",
                        f"Cars/{car}/GEOMETRY.BIN",f"Cars/{car}/TEXTURES.BIN"])
        def build():
            import car_art
            frames,info = car_art.bake(self.root,car)
            return saturn(frames,info),info
        return self.cached(car,key,build)

    def model(self,car):
        require(car in convert.CARS,"unrecognized car")
        key = self.key(["mesh.py","polygons.py","car_art.py","Cars/TEXTURES.BIN",
                        "Cars/PLATES/GEOMETRY.BIN","Global/GLOBALB.BUN",
                        f"Cars/{car}/GEOMETRY.BIN",f"Cars/{car}/TEXTURES.BIN"])
        def build():
            import polygons, mesh
            return polygons.pack(*mesh.bake(self.root,car))
        return self.cached("mesh-"+car,key,build)

    def course(self,track):
        require(track in convert.COURSES,"unrecognized course")
        if self.common is None:
            variants = [] if self.ta else [self.vehicle(c) for c in ("SKYLINE","GOLF")]
            self.common = self.key(["rear.py","city.py","nightscape.py","instruments.py","markers.py",
                STREAM,"Global/INGAMEB.BUN","Languages/LanguageTextures.bin","Languages/English.bin"])
            self.common += ("vdp2" if self.vdp2 else "")+("urban" if self.ta else "")+"".join(sha256(v).hexdigest() for v in variants)
            self.variants = variants
        number,backward = convert.source(track)
        files = convert.textures(number)
        key = sha256((self.common+self.key(["strip.py",f"Tracks/TRACKB{number}.lzc",*files])
                      +"backward"*backward).encode()).hexdigest()
        def build():
            import instruments
            # The road of the circuits and sprints comes from their part of the city alone.
            idx = TextureIndex(self.root,files if number in convert.REGIONS else [STREAM])
            pages,palettes,data,store = city.bake(self.root,track,ta=self.ta,urban=self.ta)
            require(0<len(data)<=1048576 and not len(data)%580 and len(store)<=city.STORE,"invalid city size")
            walls = [(page,b"") for page in pages] if self.ta else zip(pages,palettes)
            video = surface([asphalt(idx) if number in convert.DRIFTS else road(idx),*walls,
                             effects(idx,self.variants),instruments.bake(self.root,track)],palettes if self.ta else b"")
            if self.vdp2:
                back,sky = nightscape.split_planes(self.root,track)
                require(len(sky)==524288,"invalid skyline bank")
            else:
                back,sky = nightscape.panorama(self.root,track),b""
            require(len(back)==983040,"invalid panorama size")
            counts = [c[0] for c in struct.iter_unpack("<I576x",data)]
            require(max(counts)<=16,"invalid geometry count")
            return back+video+sky+data+store,dict(sectors=len(counts),panels=sum(counts),populated=sum(map(bool,counts)))
        result = self.cached(str(track),key,build)
        blobs = {"night.rgb565":result[:983040],"surface.vram":result[983040:2031616]}
        if self.vdp2:
            blobs["sky.vdp2"]=result[2031616:2555904]
        start = 2555904 if self.vdp2 else 2031616
        end = start+580*self.metadata[str(track)]["sectors"]
        blobs["city.bin"]=result[start:end]
        if self.ta:
            blobs["pictures.bin"]=result[end:]
        return blobs


def _fill(data,cache,track):
    Library(data,cache,ta=True,vdp2=True).course(track)


def fill(data,cache,tracks):
    """Convert the scenery of some courses into the cache. Each one takes a while and has its own process."""
    with ProcessPoolExecutor(min(6,os.cpu_count())) as pool:
        list(pool.map(partial(_fill,data,cache),tracks))


def headers(data,track,diagnostics,ta=False):
    if ta:
        import polygons
        polygons.optics(diagnostics/"optics.h")
    import instruments, rear
    instruments.radar(data,track,diagnostics/"radar.h")
    rear.bake(data,track,diagnostics/"rear_art.h")


def route(data,number,diagnostics):
    """The road of a course from the game's files, and what the converter says about it. Writes the headers above as well."""
    from garage import local
    data,track=Path(data).resolve(strict=True),convert.source(number)[0]
    raw,stream=(convert.unpack(local(data,name).read_bytes()) for name in (f"Tracks/TRACKB{track}.lzc",convert.world(track)[0]))
    meta=dict(course=str(number))
    rows=convert.road_geometry(raw,stream,meta,number)
    headers(data,number,diagnostics,ta=True)
    return rows,meta


def images(data,track,car,cache,diagnostics,ta=False,vdp2=False):
    headers(data,track,diagnostics,ta=ta)
    library = Library(data,cache,ta=ta,vdp2=vdp2)
    body = saturn() if ta else library.vehicle(car)
    blobs = library.course(track)
    blobs["car.vram"] = body
    if ta:
        blobs["mesh.pvr"] = library.model(car)
    meta = dict(inputs=library.dependencies,assets=library.metadata,layout=PAGES)
    (diagnostics/"art.json").write_text(json.dumps(meta,indent=2)+"\n")
    return list(blobs.items())
