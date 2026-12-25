# SPDX-License-Identifier: Apache-2.0
"""Compile six indexed vehicle lists for the ST018 and the v16 TA window."""
from hashlib import sha256
import json
import struct

import numpy as np
from convert import require

BASE = 0x380000
ATLAS = 512*512*2
STRIDE = 65536
HEADER = 8192-32
TABLE = ATLAS+4*STRIDE
# Two additional traffic instances use the same stock hatchback atlas,
# each with its own modulated material, corner stream and depth values.
EXTRA = ((255,98,112), (76,208,206))


def listed(positions,faces,uv,colors,mode,texture,extra=(0,0),limits=(3.5,1.6,2.6)):
    """One vehicle for the ST018: its positions in centimetres, each with the corners
    that it moves, and the commands for the TA. mode and texture say where its picture lies."""
    n,t = len(positions),len(faces)
    require(3<=n<=240 and 1<=t<=256 and positions.shape==(n,3)
            and (np.abs(positions)<=limits).all(),"field geometry limits")
    require(faces.shape==(t,3) and np.issubdtype(faces.dtype,np.integer)
            and faces.min()>=0 and faces.max()<n and colors.shape==(t,3)
            and uv.shape==(t,3,2) and np.all((uv>=0)&(uv<=1)),"field corner bounds")
    data = bytearray(8192+96*t)
    struct.pack_into("<4I",data,0,n,t,*extra)
    # The command templates have no projected coordinates. Each 32-byte
    # header starts a fresh strip group. The player list owns the terminator.
    struct.pack_into("<4I",data,HEADER,0x8484000e,0xc2000000,mode,texture)
    refs = [[] for _ in range(n)]
    for face,indices in enumerate(faces):
        for j,v in enumerate(indices):
            k = face*3+j
            refs[v].append(k)
            struct.pack_into("<4I2f2I",data,8192+32*k,0xf0000000 if j==2 else 0xe0000000,
                             0,0,0,*uv[face,j],int(colors[face,j]),0)
    pos = 16
    for xyz,jobs in zip(np.rint(positions*100).astype(int),refs):
        struct.pack_into(f"<3iI{len(jobs)}I",data,pos,*xyz,len(jobs),*jobs)
        pos += 16+4*len(jobs)
    require(pos<=HEADER and len(data)<=STRIDE,"field list overlap")
    return bytes(data)


def pack(models,atlas):
    require(len(models)==4 and len(atlas)==ATLAS,"invalid shared field atlas or count")
    data = bytearray(TABLE)
    data[:ATLAS] = atlas
    counts = []
    for i, model in enumerate(models):
        start = ATLAS+i*STRIDE
        raw = listed(*model,0x2091a0f6,0x04070000)
        data[start:start+len(raw)] = raw
        counts.append(dict(vertices=len(model[0]),triangles=len(model[1]),header=start+HEADER+BASE))
    # Generic 400 px pinhole projection. Inputs are centimetres, outputs
    # are Q3 pixels and IEEE reciprocal metres. Model and view stay separate.
    # Only the camera at the bumper comes as close as one metre.
    z = np.maximum(np.arange(16384),100)
    data += np.column_stack(((400*8*65536)//z,(100/z).astype("<f4").view("<u4"))).astype("<u4").tobytes()
    data += (np.arange(-4096,12288)/8).astype("<f4").tobytes()
    angle = np.arange(-40,41)*np.pi/180
    data += np.rint(np.column_stack((np.cos(angle),np.sin(angle)))*4096).astype("<i4").tobytes()
    # Foreground key mattes. Only submit on a near pass. At the closest
    # depth, black RGB565 keeps the underlying PS1 instrument visible.
    data.extend(bytes(TABLE+0x30800-len(data)))
    data.extend(struct.pack("<8I",0x84840002,0xc0000000,0x20800000,0,0,0,0,0))
    def triangle(a,b,c):
        for j,(x,y) in enumerate((a,b,c)):
            data.extend(struct.pack("<I5f2I",0xf0000000 if j==2 else 0xe0000000,
                                    x,y,1.,0.,0.,0xff000000,0))
    for cx,cy,r in ((70,410,55),(558,406,69)):
        angles=np.arange(21)*np.pi/10
        edge=list(zip(cx+np.cos(angles)*r,cy+np.sin(angles)*r))
        for a,b in zip(edge,edge[1:]):
            triangle((cx,cy),a,b)
    triangle((480,340),(518,340),(460,425))
    triangle((518,340),(518,425),(460,425))
    require(BASE+len(data)<=0x480000,"instrument mask crosses traffic pages")
    return traffic_lists(data,counts)


def traffic_lists(data,counts):
    require(len(counts)==4 and TABLE<=len(data)<=0x480000-BASE,"unexpected initial field")
    data.extend(bytes(0x480000-BASE-len(data)))
    source = ATLAS + 3*STRIDE
    golf = counts[3]
    for tint in EXTRA:
        start = len(data)
        data.extend(data[source:source+STRIDE])
        for k in range(golf["triangles"]*3):
            address = start+8192+32*k+24
            for channel,level in enumerate(reversed(tint)):
                data[address+channel]=(data[address+channel]*level+127)//255
        counts.append(dict(golf,header=start+HEADER+BASE,modulation=list(tint)))
    require(BASE+len(data)<=0x500000,"field data overlaps color buffer")
    return bytes(data),counts


def install(data,out,tmp,manifest):
    import fleet, visuals
    lib = visuals.Library(data,out.parent/"art-cache",ta=True)
    key = lib.key(["grid.py","fleet.py","mesh.py","car_art.py","Cars/TEXTURES.BIN","Cars/PLATES/GEOMETRY.BIN",
                   "Global/GLOBALB.BUN",*(f"Cars/{c}/{n}.BIN" for c in fleet.CARS
                                         for n in ("GEOMETRY","TEXTURES"))])
    def bake():
        models,atlas,info = fleet.bake(lib.root)
        bank,counts = pack(models,atlas)
        return bank,dict(models=counts,cars=list(fleet.CARS)+[fleet.CARS[3]]*len(EXTRA),source=info)
    raw=lib.cached("field",key,bake)
    report=dict(inputs=lib.dependencies,**lib.metadata["field"])
    (tmp/"fleet.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    (out/"fleet.pvr").write_bytes(raw)
    manifest["images"].append(dict(target_id="dreamcast.vram_8m",offset=BASE,path="fleet.pvr",
                                   data_only=True,sha256=sha256(raw).hexdigest()))
    print("TA field",[(c,m["triangles"]) for c,m in zip(report["cars"],report["models"])])
