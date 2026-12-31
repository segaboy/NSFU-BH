# SPDX-License-Identifier: Apache-2.0
"""Offline model layout and numeric tables for the ARM60 chase camera."""
import struct
import numpy as np
from convert import require

MODEL, STREAM = 0x200000, 0x240000  # relative to the 1 MiB texture base
MATERIALS = ("other", "paint", "glass", "metal", "lamp", "tire", "spoiler", "pipe")  # The last two can have a paint of their own.
PAINTS = (25,110,255), (255,48,20), (12,222,170), (255,177,39)  # Without the ones of the PC game.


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


def lamps():
    """What the two street lights beside the car do to a surface in each of 32 directions: how bright it
    gets, and the red, green and blue of their reflection. A strip of light overhead moves with the slope."""
    theta = np.arange(32)*np.pi/16
    cold = ((np.cos(theta-.88)+1)*.5)**18
    warm = ((np.cos(theta+1.15)+1)*.5)**26
    return np.maximum(cold,warm), cold[:,None]*[88,113,142]+warm[:,None]*[164,115,68]


def surface(material):
    """For each of 16 slopes: the share of its own colour that a material shows, how much the lamps add to
    that, the share of their reflection, and the light from above."""
    z = (np.arange(16)-5)/10
    sky = np.maximum(0,z)
    rim = np.exp(-((z-.4)/.16)**2)
    none = np.zeros(16)
    own, glow, shine, sheen = none+1, none, none, np.zeros((16,3))
    if material in ("paint", "spoiler"):
        own, glow = .54+.36*sky+.22*rim+.34*np.minimum(0,z), none+.18
        shine = .16+.41*sky+.47*rim
        sheen = rim[:,None]*[26,49,67]+sky[:,None]*[8,19,27]
    elif material == "glass":
        shine, sheen = .06+.19*sky+.15*rim, sky[:,None]*[1,5,11]
    elif material == "metal":
        # A rim is one picture on a disc that is nearly flat. A strong reflection on top would make its spokes and the dark between
        # them look the same, so most of the light only brightens the picture.
        own, glow, shine = .65+.2*sky, none+.35, .25+.1*sky
    elif material == "pipe":
        own, shine = .67+.25*sky, .75+.26*sky
    elif material == "lamp":
        sheen = sheen+[14,1,0]
    elif material == "tire":
        own = .64+.29*sky
    return own, glow, shine, sheen


def satin():
    """How bright neutral paint is on each of the 16 slopes. The textures of mesh.py have this in them. The picture
    for a car with vinyls does not, so there the table of light has it."""
    z = (np.arange(16)-5)/10
    return (182+42*z+32*np.exp(-((z-.35)/.14)**2))/255


def colours(paint=PAINTS[0], skin=False):
    """The colour and the highlight of every material, slope and direction. The directions come twice, so
    one phase per frame moves the lamps along the car. With skin, the picture on the paint has its colour.

    The board shows the street where a pixel of a car is black. So every highlight has the least of green that
    a picture with six bits for it can show.
    """
    def argb(a, rgb):
        r,g,b = np.clip(np.rint(rgb),0,255).astype(int).T
        return (a<<24)|(r<<16)|(g<<8)|b
    bright, both = lamps()
    grey = both.mean(1, keepdims=True)
    for material in MATERIALS:
        rows, painted = zip(*surface(material)), material == "spoiler" or (material == "paint" and not skin)
        # With the full colour of a street light a rim would look like brass.
        light = grey+.25*(both-grey) if material == "metal" else both
        for share, (own,glow,shine,sheen) in zip(satin() if skin and material == "paint" else np.ones(16), rows):
            base = np.multiply.outer(own+glow*bright, paint if painted else (255*share,)*3)
            yield from [*zip(argb(255,base),argb(0,np.maximum(light*shine+sheen,[0,4,0])))]*2


def looks():
    """The same weights as whole numbers, 256 for one, so that the guest can mix paint, glass and pipes of
    other colours. See src/looks.h. The last weight is how far a paint turns into its second colour, or how
    much of a tint the glass shows."""
    z = (np.arange(16)-5)/10
    more = dict(paint=np.clip((z+.2)/.6,0,1), glass=.14+.2*np.maximum(0,z)+.12*np.exp(-((z-.4)/.16)**2), pipe=0*z)
    levels = []
    for material, share in more.items():
        own, glow, shine, sheen = surface(material)
        levels += np.rint(np.column_stack((own*256,glow*256,shine*256,sheen,share*256))).astype(int).tolist()
    bright, light = lamps()
    return levels, np.rint(np.column_stack((bright*255,light))).astype(int).tolist()


def optics(path):
    # ARMv3 has no divide or float instructions. These tables encode scalar
    # functions only, independently of the vehicle, race, screen or viewpoint.
    angles = np.arange(-96,97)*np.pi/720
    depth = np.arange(3072,13312)
    def array(name, values, kind="const unsigned"):
        return "static "+kind+" "+name+"={\n"+ "".join(
            ",".join(map(str,v))+",\n" for v in values)+"};\n"
    levels, lights = looks()
    path.write_text(array("yaw_cs[]",np.rint(np.column_stack((np.cos(angles),np.sin(angles)))*16384).astype(int))
        +"#ifdef NSFU_PACK\n"
        +array("lens[]",zip((400*16*65536)//depth,(1024/depth).astype("<f4").view("<u4")))
        +"#else\n"
        +array("lens[]",zip((450*16*65536)//depth,(1024/depth).astype("<f4").view("<u4")))
        +"#endif\n"
        +array("pixels[]",(np.arange(10240)/16).astype("<f4").view("<u4").reshape(-1,16))
        +array("finish_lut[]",colours(),"unsigned")  # The guest mixes other colours into it.
        +array("look_basic[][3]",[["{%d,%d,%d}"%paint] for paint in PAINTS],"const unsigned char")
        +array("look_satin[]",[np.rint(255*satin()).astype(int)],"const unsigned char")
        +array("look_level[][7]",[["{"+",".join(map(str,row))+"}"] for row in levels],"const short")
        +array("look_light[][4]",[["{"+",".join(map(str,row))+"}"] for row in lights],"const unsigned char"),
        encoding="ascii")
