# SPDX-License-Identifier: Apache-2.0
"""Compile four distant vehicles to a shared set of PowerVR material charts.

Source solids, lamps, plates, geometry transforms and material bindings use
car_art's re-nfsu reader. Output coordinates are in metres (+X forward, +Y
left, +Z up), with separate texture coordinates at panel seams.
"""
from pathlib import Path

import numpy as np
from PIL import Image

if __package__:
    from . import car_art as art, mesh
    from .convert import require
else:
    import car_art as art
    import mesh
    from convert import require

CARS = ("SKYLINE", "ECLIPSE", "SUPRA", "GOLF")
SIZE = 512
FINISHES = ((163,193,226), (123,249,18), (255,91,10), (99,115,131))
# Rear fascia, rear glass, side panels, roof & bonnet. Distinct surface
# projections provide continuous material detail around the body seams.
REGIONS = ((1,1,152,94),(1,97,152,66),(1,165,152,64),(155,1,100,254))


def _finish(model, car, mat, pos, norm, uv):
    """Resolve body colors from source normals and the stock material maps."""
    rgb,_ = mesh._surface_colour(model.images,mat,pos,norm,uv)
    metal = mat==mesh.WHEEL_METAL
    if metal.any():
        # The stock rims use different material IDs. Work from hub-local
        # coordinates for every car and keep the stamped rubber visible.
        rgb[metal] = (rgb[metal]*1.37 + 23).clip(0,225)*[.88,.94,1.]
    paint = mat==art.PAINT
    if paint.any():
        q = pos[paint]
        tint = np.tile(FINISHES[CARS.index(car)], (len(q),1)).astype(float)
        if car=="SKYLINE":
            tint[(abs(q[:,1])<.21) & (abs(q[:,1])>.04) & (q[:,2]>.67)] = [18,78,196]
        rgb[paint] = coat(model.images[art.PAINT],tint,q[:,2],norm[paint],uv[paint])
    windows = np.isin(mat,[art.GLASS,art.BORDER,art.DECAL])
    if windows.any():
        rgb[windows] += panes(norm[windows])
    lamp = (mat==art.LAMP) & (pos[:,0]<0)
    rgb[lamp] = rgb[lamp]*[1.65,1.01,.83]+[52,4,4]
    return rgb.clip(0,255)


def coat(lines,tint,height,norm,uv):
    """Paint of some colors under the street's light, with the panel lines on it."""
    nx,ny,nz = norm.T
    cool = np.array([.45,.75,1.])
    # Keep the factory panel lines. Bright grazing strips separate the
    # shoulder and lip at low resolution, under a single street light.
    shade = (.41+.33*np.clip(nz+.32,0,1)+.15*np.clip(-nx,0,1))
    shade *= np.clip(height*1.9+.45,.45,1.)
    shoulder = np.exp(-((nz-.36)/.18)**2)
    edge = np.exp(-((abs(ny)-.81)/.11)**2)
    sheen = (shoulder*80 + edge*54 + nz.clip(0,1)*34)[:,None]*cool
    pattern = art._sample(lines,uv)
    strength = ((pattern[:,3:4]-58)/190).clip(0,1)
    return (tint*shade[:,None]+sheen)*(1-strength)+(pattern[:,:3]+6)*strength


def panes(norm):
    """What the windows reflect."""
    return (6+26*np.exp(-((abs(norm[:,1])-.37)/.18)**2))[:,None]*[.38,.63,1.]


def _chart(pos, channel, limits):
    """Perpendicular coordinates on the fascia, hatch, door or top chart."""
    tail,nose,width,height = limits
    x,y,z = pos.T
    if channel==0:
        u,v,d = .5-.5*y/width, 1-z/1.11,-x
    elif channel==1:
        u,v,d = .5-.5*y/width,1-(x-tail+.68*(z-.75))/2.46,z-.68*x
    elif channel==2:
        u,v,d = (x-tail)/(nose-tail),1-z/height,y
    else:
        u,v,d = .5-.5*y/width,1-(x-tail)/(nose-tail),z
    return np.column_stack((u,v,d))


def _texture(model, car, channel, limits, faces, ground):
    """Transfer fine stock material charts onto sparse shell geometry.

    Rasterize in *surface* space. A flat provisional depth in _fragments
    gives affine weights, used to interpolate each real surface's depth,
    UVs and normals. Each chart takes only its own part of the exterior.
    """
    _,_,w,h = REGIONS[channel]
    swap = h>w
    screen = _chart(model.vertices["p"]-[0,0,ground],channel,limits)
    span = np.array([w,h])
    projected = (screen[:,:2]*(span-5)+2.5)*2/art.SAMPLES
    if swap:
        projected = projected[:,::-1]
        w,h = h,w
    require(w*2<=art.WIDTH*art.SAMPLES and h*2<=art.HEIGHT*art.SAMPLES,"chart size")
    # Only surfaces facing the plane or grazing its boundary are needed.
    inside = (projected[faces[:,:3]].max(1)>=0).all(1)
    inside &= (projected[faces[:,:3]].min(1)<(np.array([w,h])*2/art.SAMPLES)).all(1)
    faces = faces[inside]
    pix,f,wt,_ = art._fragments(np.column_stack((projected,np.ones(len(screen)))),faces[:,:3])
    y,x = np.divmod(pix,art.WIDTH*art.SAMPLES)
    take = (y<h*2) & (x<w*2)
    pix,f,wt = (y[take]*(w*2)+x[take]),f[take],wt[take]
    tri = faces[f,:3]
    mat = faces[f,3]
    depth = np.einsum("ij,ij->i",screen[tri,2],wt)
    def attr(name,mask):
        return np.einsum("ijk,ij->ik",model.vertices[name][tri[mask]],wt[mask])
    for kind in (art.BADGE,art.TIRE):
        use = mat==kind
        if use.any():
            alpha = art._sample(model.images[kind],attr("uv",use))[:,3]
            depth[use] = np.where(alpha>=107,depth[use]+.003,-99)
    depth[mat==art.DECAL] += .005
    depth[mat==art.PLATE] += .008
    require(len(depth) and np.isfinite(depth).all(),"empty or invalid fleet chart")
    front = np.full(w*h*4,-98.)
    np.maximum.at(front,pix,depth)
    win = front[pix]==depth
    require(win.any(),"empty fleet material")
    rgb = _finish(model,car,mat[win],attr("p",win),art._unit(attr("n",win)),attr("uv",win))
    tex = np.zeros((w*h*4,4),np.uint8)
    tex[pix[win],:3] = rgb
    tex[pix[win],3] = 255
    rgb = spread(tex.reshape(h*2,w*2,4))
    return rgb.transpose(1,0,2) if swap else rgb


def spread(tex):
    """A picture at half the size, whose colors reach a few texels beyond its borders."""
    height,width = tex.shape[:2]
    image = Image.fromarray(tex).resize((width//2,height//2),Image.Resampling.LANCZOS)
    result = np.array(image)
    # Extend material colors a few texels across chart seams.
    valid = result[:,:,3]>=100
    for _ in range(4):
        valid0 = valid.copy()
        for axis,sign in ((0,-1),(0,1),(1,-1),(1,1)):
            sample = np.roll(valid0,sign,axis)
            if axis:
                sample[:,0 if sign>0 else -1]=False
            else:
                sample[0 if sign>0 else -1]=False
            use = sample & ~valid
            result[use] = np.roll(result,sign,axis)[use]
            valid |= sample
    result[~valid,:3] = [11,15,23]
    return result[:,:,:3]


def _source(data,car):
    model = art._assemble(data,car)
    root = art.source(data, f"Cars/{car}/GEOMETRY.BIN")
    names = {p:f"{car}_KIT00_{p}_A" for p in art.PARTS}
    names["BASE"] = f"{car}_BASE_A"
    parts = art._solids(root,names)
    wheels = art._wheel_mounts(art.source(data,"Global/GLOBALB.BUN"),car)
    ground = float(model.vertices["p"][:,2].min())
    shift = [0.,0.,ground]
    def box(part):
        p = parts[part].vertices["p"]-shift
        return p.min(0),p.max(0)
    tail = box("REAR_BUMPER")[0][0]
    nose = box("FRONT_BUMPER")[1][0]
    width = box("BODY")[1][1]
    height = box("ROOF")[1][2]
    limits = (tail,nose,width,height)
    require(-3<tail<-1.5 and 1.5<nose<3 and .72<width<1.1 and 1.<height<1.7,"invalid vehicle limits")
    # Separate the wing from the hatch and mirrors from the side surface.
    keep = model.faces[:,3]!=art.LENS
    cursor = 0
    for name in sorted(parts.keys()-{"WHEEL","EXHAUST","PLATE"}):
        end = cursor + len(parts[name].vertices)
        if name in ("SPOILER","LEFT_SIDE_MIRROR","RIGHT_SIDE_MIRROR"):
            keep &= (model.faces[:,0]<cursor) | (model.faces[:,0]>=end)
        cursor = end
    # Normalize the different wheel materials before transferring the door
    # chart. Wheel chart UVs span the mechanical parts of each mounted rim.
    blur = art.TextureIndex(data,[f"Cars/{car}/TEXTURES.BIN"]).get(car+"_KIT00_WHEEL_BLUR")
    if blur is not None:
        model.images[mesh.WHEEL_METAL] = np.asarray(blur)
    step = len(parts["WHEEL"].vertices)
    for wheel in wheels:
        rim = ((model.faces[:,0]>=cursor) & (model.faces[:,0]<cursor+step)
               & (model.faces[:,3]!=art.TIRE))
        model.faces[rim,3] = mesh.WHEEL_METAL
        vertices = np.unique(model.faces[rim,:3])
        if len(vertices):
            pos = model.vertices["p"][vertices][:,[0,2]]-wheel[[0,2]]
            radius = np.linalg.norm(pos,axis=1).max()
            model.vertices["uv"][vertices] = .5+pos*[1,-1]*(.48/max(.1,radius))
        cursor += step
    wing = box("SPOILER") if "SPOILER" in parts else None
    return model,model.faces[keep],limits,ground,wing,wheels


def _body(car, limits, wing, wheels, tile):
    """Trace a closed faceted shell from rear fascia to bonnet."""
    tail,nose,b,h = limits
    xyz,indices,uv,colors = [],[],[],[]
    def add(x,y,z):
        xyz.append((x,y,z))
        return len(xyz)-1

    # Longitudinal stations from each car's assembled roof and body.
    # (hatch sill, rear and front ends of roof, windshield sill, deck height,
    # shoulder, rear bumper arc, roof half-width, minimum sill clearance).
    start,back,front,hood,deck,belt,arc,half,skirt = {
        "SKYLINE": (-1.67,-.87,.20,.85,1.01,.90,.18,.56,.225),
        "ECLIPSE": (-1.65,-.72,.08,.93,.92,.80,.29,.48,.147),
        "SUPRA": (-1.71,-.82,.07,.72,.985,.87,.30,.53,.196),
        "GOLF": (-1.97,-1.61,.13,.92,.936,.88,.16,.566,.174),
    }[car]
    # The first two stations wrap around the bumper. The hatchback's sill
    # sits higher on the rear glass and its cabin extends to the back axle.
    stations = (
        (tail,.57,belt-.165,.56,deck-.046,.52,deck),
        (tail+arc,.9,belt-.16,.917,deck-.09,.83,deck-.042),
        (start,1.,belt,.979,deck,.80,deck+.035),
        (back,.988,belt+.02,.977,h-.060,half/b,h-.017),
        (front,.978,belt-.01,.967,h-.04,half/b,h),
        (hood,.987,belt-.12,.979,belt-.01,.81,belt+.033),
        (nose,.766,belt-.38,.827,belt-.28,.75,belt-.223))
    rings = []
    for i,(x,low,mid,wide,high,rail,top) in enumerate(stations):
        xlow = x-.28 if i==6 else x
        ylow = (1.17 if i==6 else .96)*low*b
        xmid = x+.032 if i<2 else x-.18 if i==6 else x
        xhi = x+.085 if i<2 else x-.24 if i==6 else x
        z0 = skirt+(.035 if i<2 else 0)
        rings.append([add(xlow,ylow,z0),add(xmid,wide*b,mid),
                      add(xhi,rail*b,high),add(xhi,0.,top),
                      add(xhi,-rail*b,high),add(xmid,-wide*b,mid),
                      add(xlow,-ylow,z0)])

    def tri(a,b,c,channel,shade=255):
        face = (a,b,c)
        indices.append(face)
        if channel>=0:
            x,y,w,h = REGIONS[channel]
            st = _chart(np.asarray([xyz[p] for p in face]),channel,limits)[:,:2].clip(0,1)
            st = st*[w-5,h-5]+[x+2.5,y+2.5]
        else:
            # Solid texel patches, each with its own bilinear sampling guard.
            st = np.tile([6.5-10*channel,241.5],(3,1))
        uv.append((st+tile)/SIZE)
        colors.append([0xff000000 | (shade*0x010101)]*3)

    def quad(a,b,c,d,channel,shade=255):
        tri(a,b,c,channel,shade)
        tri(a,c,d,channel,shade)

    for i,(a,d) in enumerate(zip(rings,rings[1:])):
        for j in range(6):
            if i==0:
                channel = 0
            elif j in (2,3):
                channel = 1 if i<=2 else 3
            elif i==1 and j in (1,4):
                channel = 1
            else:
                channel = 2
            quad(a[j],a[j+1],d[j+1],d[j],channel)
        quad(a[0],a[6],d[6],d[0],-1)
    for i,channel in ((0,0),(6,-3)):
        a,b0,c,d,e,f,g = rings[i]
        quad(a,b0,f,g,channel)
        quad(b0,c,e,f,channel)
        tri(c,d,e,channel)

    # Tread thickness under the skirt keeps the four contact patches on the
    # ground through a turn. The high-resolution door chart supplies rims.
    for mount in wheels:
        x,side,_,_,radius,tread = mount[:6]
        sign = 1 if side>0 else -1
        y = (b*.946)*sign
        yi = y-sign*tread
        u = add(x-.68*radius,y,skirt+.066)
        v = add(x-.405*radius,y,0.)
        z = add(x+.405*radius,y,0.)
        t = add(x+.68*radius,y,skirt+.066)
        p = add(x-.405*radius,yi,0.)
        q = add(x-.68*radius,yi,skirt+.066)
        quad(u,v,z,t,2)
        quad(u,q,p,v,-1)
        tri(p,z,v,-1)
    if wing is not None:
        low,high = wing
        x,y,z = low[0], high[1], high[2]
        blade = []
        for side in (1,-1):
            y0 = side*y
            blade.append((add(x,y0,z),add(x+.197,y0,z-.039),
                          add(x+.027,y0,z-.053),add(x+.156,.85*y0,deck-.045),
                          add(x+.067,.85*y0,deck-.045)))
        a,b0,c,d,e = blade[0]
        f,g,k,j,right = blade[1]
        quad(a,b0,g,f,-2)
        quad(a,c,k,f,-2,200)
        quad(c,b0,d,e,-2,164)
        quad(k,g,j,right,-2,164)
        tri(a,b0,c,-2)
        tri(f,g,k,-2)
    require(len(xyz)<=88 and len(indices)<=145,"fleet geometry budget exceeded")
    xyz = np.asarray(xyz,float)
    indices = np.asarray(indices,int)
    require((abs(xyz)<=[3.5,1.6,2.6]).all() and xyz[:,2].min()==0,"fleet geometry outside projection")
    # The guest quantizes positions to whole centimetres. Reject a bad
    # source mount if that would collapse any corner or triangle.
    cm = np.rint(xyz*100).astype(int)
    require(len(np.unique(cm,axis=0))==len(cm) and (mesh._cross(cm[indices])!=0).any(1).all(),
            "degenerate fleet geometry")
    return xyz,indices,np.asarray(uv,float),np.asarray(colors,"<u4")


def bake(data: Path):
    """Return four indexed meshes, the 512-square ARGB1555 atlas and counts."""
    models,info = [],dict(cars=[],width=SIZE,height=SIZE,format="ARGB1555")
    atlas = np.zeros((SIZE,SIZE,3),np.uint8)
    for i,car in enumerate(CARS):
        x,y = (i%2)*256,(i//2)*256
        page = atlas[y:y+256,x:x+256]
        model,faces,limits,ground,wing,wheels = _source(data,car)
        for j,(left,top,w,h) in enumerate(REGIONS):
            image = _texture(model,car,j,limits,faces,ground)
            page[top:top+h,left:left+w] = image
        for j,rgb in enumerate(([10,11,16],FINISHES[i],[15,22,32]),1):
            page[237:246,2+10*j:11+10*j] = rgb
        xyz,indices,uv,colors = _body(car,limits,wing,wheels,np.array([x,y]))
        models.append((xyz,indices,uv,colors))
        info["cars"].append(dict(car=car,vertices=len(xyz),faces=len(indices),
                                 source_faces=len(model.faces),paint=list(FINISHES[i])))
    r,g,b = (atlas.astype("<u2")>>3).transpose(2,0,1)
    packed = (0x8000|(r<<10)|(g<<5)|b).astype("<u2")
    return models,packed.tobytes(),info
