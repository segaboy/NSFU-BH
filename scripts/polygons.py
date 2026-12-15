# SPDX-License-Identifier: Apache-2.0
"""Offline model layout and numeric tables for the ARM60 chase camera."""
import struct
import numpy as np
from convert import require

MODEL, STREAM = 0x200000, 0x240000  # relative to the 1 MiB texture base
MATERIALS = ("other", "paint", "glass", "metal", "lamp", "tire")


def pack(positions, faces, uv, atlas, metadata):
    # The vertex stream starts with immutable UVs and strip commands only.
    # Every x/y/depth and material value is produced by guest code at runtime.
    n, t = len(positions), len(faces)
    require(0 < n <= 2048 and 0 < t <= 2048 and len(atlas) == MODEL, "mesh budget")
    require(positions.shape == (n,3) and faces.shape == (t,3) and uv.shape == (t,3,2)
            and np.issubdtype(faces.dtype, np.integer) and faces.min()>=0 and faces.max()<n
            and np.all((uv>=0) & (uv<=1)), "mesh indices or UV")
    lights, tails = metadata["lights"],metadata["exhaust"]
    require(len(lights)==2 and 1<=len(tails)<=2, "mesh anchors")
    xyz = np.vstack((lights, tails, positions)).astype(float)
    xyz[:,2] -= metadata["ground_z"]
    require(np.isfinite(xyz).all() and np.all(np.abs(xyz) <= [3.3,1.5,2.4]), "chase bounds")
    xyz = np.rint(xyz*1024).astype(int)
    normals = np.asarray(metadata["corner_normals"])
    roles = metadata["materials"]
    require(normals.shape==(t,3,3) and np.isfinite(normals).all() and len(roles)==t,
            "missing material normals")
    azimuth = np.arctan2(normals[:,:,1], -normals[:,:,0])
    sector = np.rint(azimuth*16/np.pi).astype(int)&31
    elevation = np.clip(np.rint(normals[:,:,2]*10+5),0,15).astype(int)
    refs = [[] for _ in range(n)]
    buf = bytearray(STREAM + (t*3+1)*32)
    buf[:MODEL] = atlas
    for i,tri in enumerate(faces):
        material = MATERIALS.index(roles[i])
        for j,p in enumerate(tri):
            row = material*16 + int(elevation[i,j])
            slot = i*3+j
            refs[p].append(slot | ((row*64+int(sector[i,j]))<<16))
            struct.pack_into("<4I2f2I",buf,STREAM+slot*32,0xf0000000 if j==2 else 0xe0000000,
                             0,0,0,*uv[i,j],0,0)
    struct.pack_into("<4I",buf,MODEL,len(xyz),t,len(tails),0)
    off = MODEL+16
    for i,(x,y,z) in enumerate(xyz):
        corners = [] if i < 2+len(tails) else refs[i-2-len(tails)]
        struct.pack_into("<3iI",buf,off,x,y,z,len(corners))
        off += 16
        if corners:
            struct.pack_into(f"<{len(corners)}I",buf,off,*corners)
            off += len(corners)*4
    require(off <= STREAM, "overlapping model and command list")
    info = {k:v for k,v in metadata.items() if k not in ("normals","corner_normals","materials")}
    info.update(list_bytes=len(buf)-STREAM,model_bytes=off-MODEL)
    return bytes(buf), info


def colours():
    # Sweep two street lights and a narrow strip of overhead light through
    # the surface normals. Repeated columns allow a single phase per frame.
    def argb(a, rgb):
        r,g,b = np.clip(np.rint(rgb),0,255).astype(int).T
        return (a<<24)|(r<<16)|(g<<8)|b
    theta = np.arange(64)*np.pi/16
    for paint in ([25,110,255],[255,48,20],[12,222,170],[255,177,39]):
        for material in MATERIALS:
            for level in range(16):
                z = (level-5)/10
                sky = max(0,z)
                rim = np.exp(-((z-.4)/.16)**2)
                cold = ((np.cos(theta-.88)+1)*.5)**18
                warm = ((np.cos(theta+1.15)+1)*.5)**26
                glow = np.maximum(cold,warm)
                shine = (cold[:,None]*[88,113,142] + warm[:,None]*[164,115,68])
                base = np.full((64,3),255.)
                add = np.zeros((64,3))
                if material == "paint":
                    base = np.array(paint)*(.54+.36*sky+.18*glow[:,None]+.22*rim+.34*min(0,z))
                    add = (shine*(.16+.41*sky+.47*rim) + rim*np.array([26,49,67])
                           + sky*np.array([8,19,27]))
                elif material == "glass":
                    add = shine*(.06+.19*sky+.15*rim)+sky*np.array([1,5,11])
                elif material == "metal":
                    base *= .67+.25*sky
                    add = shine*(.75+.26*sky)
                elif material == "lamp":
                    add += [14,1,0]
                elif material == "tire":
                    base *= .64+.29*sky
                yield from zip(argb(255,base),argb(0,add))


def optics(path):
    # ARMv3 has no divide or float instructions. These tables encode scalar
    # functions only, independently of the vehicle, race, screen or viewpoint.
    angles = np.arange(-96,97)*np.pi/720
    depth = np.arange(3072,13312)
    def array(name, values):
        return "static const unsigned "+name+"[]={\n"+ "".join(
            ",".join(map(str,v))+",\n" for v in values)+"};\n"
    path.write_text(array("yaw_cs",np.rint(np.column_stack((np.cos(angles),np.sin(angles)))*16384).astype(int))
        +"#ifdef NSFU_PACK\n"
        +array("lens",zip((400*16*65536)//depth,(1024/depth).astype("<f4").view("<u4")))
        +"#else\n"
        +array("lens",zip((450*16*65536)//depth,(1024/depth).astype("<f4").view("<u4")))
        +"#endif\n"
        +array("pixels",(np.arange(10240)/16).astype("<f4").view("<u4").reshape(-1,16))
        +array("finish_lut",colours()),encoding="ascii")
