# SPDX-License-Identifier: Apache-2.0
"""Pack a car as blocks: its body, and ten parts that the garage can exchange one by one.

A block has all that it takes to draw one part: points, triangle strips over them and a texture. The faces
that a race shows come first. The ones that only the showroom sees follow. Each of the two has a list of the
points that it needs, in the order of their uses. The paint is the first of the former and the last of the
latter, and has a second set of coordinates. They belong to the picture that a car with vinyls has on all of
its paint, see skins.py. The body also has a place for a sticker on either window. That is a strip of its own,
with a part of the texture that the guest can draw again. A wide body is another block for the body. It has its own
bumpers and skirts, so those of the car are not drawn beside it. src/shape.h draws the blocks.
Nothing in here knows a file of the PC game, so demo.py uses it too.
"""
from math import log2
import struct

import numpy as np

import mesh
import polygons
import stickers
from convert import require

# The texture of each block, and the room in the memory of the PowerVR2 for all of it. There are two such rows
# of places, so that the next part or the next car can load while the last one is on the screen.
PAGES = {"body": (1024, 512), "front bumper": (256, 128), "rear bumper": (256, 128), "skirts": (256, 64), "hood": (256, 128),
         "roof scoop": (128, 128), "spoiler": (128, 128), "headlights": (256, 64), "taillights": (256, 64), "rims": (128, 128),
         "exhaust": (64, 64)}
ROOM = {"body": 0x130000, "front bumper": 0x18000, "rear bumper": 0x18000, "skirts": 0x10000, "hood": 0x18000,
        "roof scoop": 0xc000, "spoiler": 0x10000, "headlights": 0x10000, "taillights": 0x10000, "rims": 0x14000, "exhaust": 0x6000}
BLOCKS = tuple(PAGES)
OWN = "front bumper", "rear bumper", "skirts"  # What a wide body has in its own block.
MAGIC = 0x3242434e                # NCB2
USES, POINTS = 8, 1024            # Uses of a point in one place of the list, and points of a block at most.
HEAD = struct.Struct(f"<I4H5I6i2I{2*USES}H2HI")
DIRECTIONS = 128                  # Of a normal around the car.
SURFACE = 0x2091a0c0              # The TSP word of src/chase.h without the size of the texture.
PAINT = polygons.MATERIALS.index("paint")
GUARD = 2                         # Texels around a chart that repeat its rim.
FINE = 2                          # Samples of the source per texel, along each axis.
FLAT, SMOOTH = .55, .8            # The least cosine between a face and its chart, and between the normals of two faces on a chart.
# How fine a material is drawn in comparison with paint.
DETAIL = {mesh.art.PLATE: 2.6, mesh.art.BADGE: 2., mesh.art.DECAL: 1.6, mesh.art.LAMP: 1.6, mesh.art.TIRE: .7, mesh.art.UNDER: .5}
FAR = .8                          # The same for what no race shows.
COLUMNS = 7                       # Points along the upper and along the lower edge of a sticker on a window.
GLASS = .006                      # Metres between such a sticker and the window below it.
# From where a car is seen: degrees around it from behind, metres above the road and from its middle.
CHASE = tuple((angle, height, 7.8) for angle, height in mesh.CHASE)
ROUND = tuple((angle, height, 6.6) for angle in range(0, 360, 20) for height in (1.2, 1.9))


def _camera(points, angle, height, distance):
    """Shows points as car_art needs them: pixels of a picture that all of these fit into, and one over their depth."""
    c, s = np.cos(np.radians(angle)), np.sin(np.radians(angle))
    z = height+points[:, 2].min()
    pitch = np.arctan2(z-.48, distance)
    basis = np.array([[s, -c*np.sin(pitch), c*np.cos(pitch)], [-c, -s*np.sin(pitch), s*np.cos(pitch)], [0, -np.cos(pitch), -np.sin(pitch)]])
    eye = np.array([-distance*c, -distance*s, z])

    def look(places):
        seen = (places-eye) @ basis
        require(np.all(seen[:, 2] > 1), "a part outside the car")
        return np.column_stack((seen[:, :2]/seen[:, 2:], seen[:, 2]))

    flat = look(points)[:, :2]
    low, size = flat.min(0), np.ptp(flat, axis=0)
    scale = np.min((np.array([mesh.art.WIDTH, mesh.art.HEIGHT])-4)/size)
    return lambda places: (look(places)-[*low, 0])*[scale, scale, 1]+[2, 2, 0]


def visible(choices, views, least=1, groups=({},)):
    """The faces of every part that show in at least one view with at least one choice of the other parts.

    choices has the surfaces to choose from for each kind of part. None is a choice too, and hides nothing.
    A face needs so many samples, or a third of all that it has. groups says what one car can have together: each
    has the numbers of its choices for some kinds. A kind that it does not name has all of them.
    """
    art = mesh.art
    parts = [(kind, number, surface) for kind, surfaces in choices.items() for number, surface in enumerate(surfaces) if surface is not None]
    points = np.concatenate([surface.xyz for *_, surface in parts])
    # One can look through the holes of a badge and past the edge of a tyre.
    solid = [~np.isin(surface.mat, (art.BADGE, art.TIRE, art.DECAL)) for *_, surface in parts]
    found = [np.zeros(len(surface.faces), bool) for *_, surface in parts]
    groups = [{kind: list(group.get(kind, range(len(surfaces)))) for kind, surfaces in choices.items()} for group in groups]
    for view in views:
        look, drawn = _camera(points, *view), []
        for (*_, surface), hides in zip(parts, solid):
            pixel, face, _, depth = art._fragments(look(surface.xyz), surface.faces)
            near = np.zeros(art.WIDTH*art.HEIGHT*art.SAMPLES**2, np.float32)
            np.maximum.at(near, pixel[hides[face]], depth[hides[face]])
            drawn.append((pixel, face, depth, near))
        for group in groups:
            # Each kind hides what lies behind all of its choices.
            walls = {}
            for (kind, number, _), (*_, near) in zip(parts, drawn):
                if number in group[kind]:
                    walls[kind] = np.minimum(walls[kind], near) if kind in walls else near
            walls = {kind: wall for kind, wall in walls.items() if not any(choices[kind][number] is None for number in group[kind])}
            before = {}
            for kind in choices:
                others = [wall for other, wall in walls.items() if other != kind]
                before[kind] = np.maximum.reduce(others) if others else np.zeros_like(near)
            for (kind, number, _), mine, (pixel, face, depth, near) in zip(parts, found, drawn):
                if number not in group[kind]:
                    continue
                shown = np.bincount(face[depth+3e-5 >= np.maximum(near[pixel], before[kind][pixel])], minlength=len(mine))
                mine |= (shown > 0) & (shown >= np.minimum(least, np.bincount(face, minlength=len(mine))/3))
    masks = iter(found)
    return {kind: [None if surface is None else next(masks) for surface in surfaces] for kind, surfaces in choices.items()}


def only(surface, keep):
    """The surface without the other faces."""
    return mesh._compact(mesh.Surface(surface.xyz, *(getattr(surface, name)[keep] for name in ("faces", "mat", "uv", "normals"))))


def charts(surface):
    """Cut a surface into pieces that lie flat without folds. Returns the number of each face's piece."""
    faces, mat, count = surface.faces, surface.mat, len(surface.faces)
    cross = mesh._cross(surface.xyz[faces])
    area, flat = mesh._length(cross), mesh._unit(cross)
    corners = mesh._unit(surface.normals)
    # Winding is not reliable in the source, its normals are.
    flat *= np.where(np.einsum("nij,nj->n", corners, flat) < 0, -1, 1)[:, None]
    edges = mesh._edges(faces)
    order = np.lexsort(edges.T)
    same = np.flatnonzero((edges[order[1:]] == edges[order[:-1]]).all(1))
    beside = [[] for _ in range(count)]
    for a, b in zip(order[same], order[same+1]):
        i, j = a//3, b//3
        if mat[i] != mat[j] or i == j:
            continue
        # Both ends of the edge need about the same normal on either face.
        ends = [[int(np.flatnonzero(faces[f] == p)[0]) for p in edges[a]] for f in (i, j)]
        if all(corners[i, m] @ corners[j, n] > SMOOTH for m, n in zip(*ends)):
            beside[i].append(j)
            beside[j].append(i)
    label, pieces = np.full(count, -1), 0
    for seed in np.argsort(-area, kind="stable"):
        if label[seed] >= 0:
            continue
        label[seed] = pieces
        axis, todo = flat[seed].copy(), [seed]
        while todo:
            i = todo.pop(0)
            for j in beside[i]:
                if label[j] < 0 and flat[j] @ axis > FLAT:
                    label[j] = pieces
                    todo.append(j)
        pieces += 1
    return label, flat*area[:, None]


def unfold(points, axis):
    """Lay points of a chart flat along its axis, turned so that they need the smallest rectangle."""
    axis = mesh._unit(axis)
    side = np.cross(axis, [0, 0, 1] if abs(axis[2]) < .9 else [1, 0, 0])
    side = mesh._unit(side)
    flat = points @ np.column_stack((side, np.cross(axis, side)))
    best = None
    for angle in np.arange(12)*np.pi/24:
        c, s = np.cos(angle), np.sin(angle)
        turned = flat @ np.array([[c, -s], [s, c]])
        turned -= turned.min(0)
        size = turned.max(0)
        if best is None or size[0]*size[1] < best[0]-1e-9:
            best = size[0]*size[1], turned if size[0] >= size[1] else turned[:, ::-1]
    return best[1]


def shelves(sizes, width, height):
    """Places for rectangles on a page, or None if it is too small."""
    places, rows, bottom = np.empty((len(sizes), 2), int), [], 0
    for i in np.lexsort((-sizes[:, 0], -sizes[:, 1])):
        w, h = sizes[i]
        fits = [row for row in rows if row[2]+w <= width and h <= row[1]]
        if fits:
            row = min(fits, key=lambda row: row[1])
        else:
            if bottom+h > height or w > width:
                return None
            row = [bottom, h, 0]
            rows.append(row)
            bottom += h
        places[i] = row[2], row[0]
        row[2] += w
    return places


def layout(extents, detail, width, height):
    """The place of each chart and its texels per metre, as large as the page allows."""
    def sizes(density):
        return np.ceil(extents*(detail*density)[:, None]).astype(int)+1+2*GUARD

    low, high = 0., 4096.
    for _ in range(18):
        middle = (low+high)/2
        if shelves(sizes(middle), width, height) is None:
            high = middle
        else:
            low = middle
    require(low > 4, "too many pieces for the texture of a block")
    return shelves(sizes(low), width, height), detail*low


def _inside(corners, rim=.02):
    """The samples in a triangle of the page and their weights. Some lie just outside, so that no seam stays open."""
    low = np.floor(corners.min(0)).astype(int)
    high = np.ceil(corners.max(0)).astype(int)
    x, y = np.meshgrid(np.arange(low[0], high[0]+1), np.arange(low[1], high[1]+1))
    x, y = x.ravel(), y.ravel()
    a, b, c = corners
    area = (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    if abs(area) < 1e-9:
        return x[:0], y[:0], np.empty((0, 3))
    v = ((x-a[0])*(c[1]-a[1])-(y-a[1])*(c[0]-a[0]))/area
    w = ((b[0]-a[0])*(y-a[1])-(b[1]-a[1])*(x-a[0]))/area
    weights = np.column_stack((1-v-w, v, w))
    keep = weights.min(1) > -rim
    return x[keep], y[keep], np.maximum(weights[keep], 0)


def _drawn(surface, places, colour, width, height):
    """The page in red, green and blue, and where it is opaque. places has the corners of every face on it, in texels."""
    fine = np.zeros((height*FINE, width*FINE, 4))
    found = [_inside(corners) for corners in places*FINE-.5]
    owner = np.repeat(np.arange(len(found)), [len(x) for x, _, _ in found])
    x, y, weights = (np.concatenate([row[k] for row in found]) for k in range(3))
    keep = (x >= 0) & (y >= 0) & (x < width*FINE) & (y < height*FINE)
    x, y, weights, owner = x[keep], y[keep], weights[keep], owner[keep]
    weights /= weights.sum(1, keepdims=True)

    def blend(values):
        return np.einsum("ni,nij->nj", weights, values[owner])

    rgb, opaque = colour(surface.mat[owner], blend(surface.xyz[surface.faces]), mesh._unit(blend(surface.normals)), blend(surface.uv))
    fine[y, x, :3], fine[y, x, 3] = rgb*opaque[:, None], opaque
    drawn = np.zeros(fine.shape[:2])
    drawn[y, x] = 1

    def halve(values):
        return values.reshape(height, FINE, width, FINE, -1).sum((1, 3))

    page, there = halve(fine), halve(drawn)[:, :, 0]
    rgb = page[:, :, :3]/np.maximum(page[:, :, 3:], 1e-9)
    alpha, known = page[:, :, 3] >= .5*np.maximum(there, 1), there > 0
    rgb[known & (page[:, :, 3] == 0)] = 0
    for _ in range(GUARD+1):
        # The rim of a chart goes on for some texels, for the samples between two of them.
        near = [(np.roll(known, step, axis), np.roll(alpha, step, axis), np.roll(rgb, step, axis))
                for axis in (0, 1) for step in (1, -1)]
        total = sum(k.astype(float) for k, _, _ in near)
        grow = ~known & (total > 0)
        rgb[grow] = sum(k[:, :, None]*c for k, _, c in near)[grow]/total[grow][:, None]
        alpha[grow] = (sum(k*a for k, a, _ in near)[grow]/total[grow]) >= .5
        known = known | grow
    return np.clip(rgb, 0, 255), alpha


def paint(surface, places, colour, width, height):
    """Draw the texture, as the board has it."""
    rgb, alpha = _drawn(surface, places, colour, width, height)
    return mesh._encode(rgb.reshape(-1, 3), alpha.ravel()).reshape(height, width)


def shares(rims, brakes):
    """How much of each texel takes the colour of the rims and how much the colour of the brakes, from 0 to 1. Four bits for each."""
    rims, brakes = (np.rint(15*np.clip(of, 0, 1)).astype(np.uint8) for of in (rims, brakes))
    return rims | np.minimum(brakes, 15-rims) << 4


def tinted(texels, shares, rims=None, brakes=None):
    """What src/shares.h makes of a texture with these shares(): one colour is mixed into what is there, and the other one covers
    it. None leaves the texels as they are. The whole numbers are the guest's."""
    rgb = np.stack([texels >> shift & 31 for shift in (10, 5, 0)], -1).astype(int)
    for paint, share, cover in ((rims, shares & 15, False), (brakes, shares >> 4, True)):
        if paint is not None:
            paint, share = np.array(paint), ((share.astype(int)*273+8) >> 4)[..., None]
            keep = 256-share+(0 if cover else (share*(paint+(paint >> 7))+128) >> 8)
            rgb = (rgb*keep+128+((share*paint*31+128) >> 8 if cover else 0)) >> 8
    return np.where(shares > 0, 0x8000 | rgb @ [1024, 32, 1], texels).astype(np.uint16)


def strips(faces):
    """Cover triangles with strips: each corner makes one more triangle with the two before it."""
    beside, left = {}, set(range(len(faces)))
    for i, face in enumerate(faces):
        for k in range(3):
            beside.setdefault(frozenset((face[k], face[k-1])), []).append(i)

    def onward(first, a, b, c):
        """Go on over the edge between the last two corners for as long as there is a triangle left."""
        used, path = {first}, [a, b, c]
        while True:
            free = [i for i in beside[frozenset(path[-2:])] if i in left and i not in used]
            if not free:
                return path, used
            used.add(free[0])
            path.append(next(p for p in faces[free[0]] if p not in path[-2:]))

    result = []
    while left:
        # Begin where the fewest others are near, so that no single triangle stays behind.
        first = min(left, key=lambda i: (sum(j in left for k in range(3) for j in beside[frozenset((faces[i][k], faces[i][k-1]))]), i))
        a, b, c = faces[first]
        path, used = max((onward(first, *turn) for turn in ((a, b, c), (b, c, a), (c, a, b), (b, a, c), (c, b, a), (a, c, b))),
                         key=lambda row: len(row[0]))
        result.append(path)
        left -= used
    return result


def _corners(surface, label):
    """One corner for each point of a chart, which all faces of the chart share. Returns the charts and the points of
    the corners, and the corners of each face."""
    corner, index = np.unique(label[:, None]*len(surface.xyz)+surface.faces, return_inverse=True)
    return *np.divmod(corner, len(surface.xyz)), index.reshape(-1, 3)


# --------------------------------------------- stickers on the windows

def pane(points, spots, surface):
    """A place for a sticker: COLUMNS by two points a little above the surface, from the upper left to the lower right corner.

    points are some places on the sticker, and spots says where on it each of them lies, from 0 to 1.
    """
    def terms(spots):
        u, v = 2*np.asarray(spots, float).T-1
        return np.stack([u**i*v**j for j in (0, 1) for i in range(5)], 1)

    bend = np.linalg.lstsq(terms(spots), points, rcond=1e-4)[0]
    grid = np.stack(np.meshgrid(np.arange(COLUMNS)/(COLUMNS-1), (0, 1), indexing="ij"), -1)
    found = (terms(grid.reshape(-1, 2)) @ bend).reshape(COLUMNS, 2, 3)
    out = mesh._unit(np.cross(found[-1]-found[0], found[0, 1]-found[0, 0]).sum(0))
    corners = surface.xyz[surface.faces]
    middle = found.mean((0, 1))
    # The normals of the source say which side of the glass is outside.
    beside = mesh._length(corners.mean(1)-middle) < .5
    if (surface.normals[beside].mean((0, 1)) @ out if beside.any() else out[2]) < 0:
        out = -out
    normal = mesh._cross(corners)
    faces = np.flatnonzero(abs(normal @ out) > .2*mesh._length(normal))
    lift = np.full(COLUMNS, -np.inf)
    for cell in range(COLUMNS-1):
        for s in np.linspace(0, 1, 9):
            for t in np.linspace(0, 1, 7):
                place = (1-s)*((1-t)*found[cell, 0]+t*found[cell, 1])+s*((1-t)*found[cell+1, 0]+t*found[cell+1, 1])
                high = _over(place, out, corners[faces], normal[faces])
                lift[cell:cell+2] = np.maximum(lift[cell:cell+2], high)
    lift = np.where(np.isfinite(lift), lift+GLASS, max(lift.max(), 0)+GLASS)
    return found+lift[:, None, None]*out


def _over(place, way, corners, normal):
    """How far some triangles lie above a place, as the most of all that are near. It is negative if they lie below."""
    high = np.einsum("ij,ij->i", corners[:, 0]-place, normal)/(normal @ way)
    hit = place+high[:, None]*way
    sides = np.stack([np.einsum("ij,ij->i", np.cross(corners[:, (i+1) % 3]-corners[:, i], hit-corners[:, i]), normal) for i in range(3)])
    # The most detailed mesh of a car goes on below the glass.
    inside = (sides >= -1e-9).all(0) & (abs(high) < .08)
    return high[inside].max() if inside.any() else -np.inf


def _glazed(surface, near, label, spots, role, panes, height):
    """Add the places for stickers to a part. panes has the points of each, or None. The windshield never shows in a race."""
    faces = np.concatenate([np.stack(row, 1) for row in ((np.arange(0, 2*COLUMNS-2, 2), np.arange(1, 2*COLUMNS-1, 2), np.arange(2, 2*COLUMNS, 2)),
                                                         (np.arange(1, 2*COLUMNS-2, 2), np.arange(2, 2*COLUMNS-1, 2), np.arange(3, 2*COLUMNS, 2)))])
    for i, points in enumerate(panes):
        if points is None:
            continue
        out = mesh._unit(np.cross(points[-1]-points[0], points[0, 1]-points[0, 0]).sum(0))
        out = out if out[2] > 0 else -out
        spot = np.stack(np.meshgrid(i*stickers.WIDE+.5+np.arange(COLUMNS)*(stickers.WIDE-1)/(COLUMNS-1),
                                    (height-stickers.HIGH+.5, height-.5), indexing="ij"), -1).reshape(-1, 2)
        count = len(faces)
        surface = mesh.Surface(np.vstack((surface.xyz, points.reshape(-1, 3))), np.vstack((surface.faces, faces+len(surface.xyz))),
                               np.r_[surface.mat, np.full(count, mesh.art.DECAL)], np.vstack((surface.uv, np.zeros((count, 3, 2)))),
                               np.vstack((surface.normals, np.tile(out, (count, 3, 1)))))
        near, label = np.r_[near, np.full(count, i > 0)], np.r_[label, np.full(count, label.max()+1)]
        spots, role = np.vstack((spots, spot[faces])), np.r_[role, np.zeros(count, int)]
    return surface, near, label, spots, role


def glazed(part, number, texels):
    """An unpacked block with another sticker on one of its windows."""
    page = part["page"].copy()
    page[-stickers.HIGH:, number*stickers.WIDE:(number+1)*stickers.WIDE] = texels
    return dict(part, page=page)


def block(surface, near, colour, size, panes=None, role=None, accent=None, **more):
    """Cut one part into charts, draw its texture with the colours of its materials, and pack it.

    Returns its bytes and what they hold. near marks the faces that a race shows. panes has a place for a sticker on the
    windshield and on the rear window, each as its points and its texels, or None for one that the car lacks. accent works
    like colour and says how much of rims takes a colour of its own: red for the rims, green for the brakes. The rest goes
    to pack().
    """
    width, height = size
    require(len(near) == len(surface.faces) > 0 and (not panes or (len(panes) == 2 and width >= 2*stickers.WIDE)), "unsupported block")
    label, flat = charts(surface)
    count = label.max()+1
    owner, point, index = _corners(surface, label)
    spot, extents, detail = np.empty((len(owner), 2)), np.empty((count, 2)), np.empty(count)
    for i in range(count):
        mine, own = owner == i, label == i
        spot[mine] = unfold(surface.xyz[point[mine]], flat[own].sum(0))
        extents[i] = spot[mine].max(0)
        detail[i] = DETAIL.get(int(surface.mat[own][0]), 1.)*(1 if near[own].any() else FAR)
    places, density = layout(extents, detail, width, height-(stickers.HIGH if panes else 0))
    spots = (places[owner]+GUARD+.5+spot*density[owner][:, None])[index]
    texture, role = paint(surface, spots, colour, width, height), mesh._roles(surface.mat) if role is None else role
    if accent:
        more["accents"] = shares(*np.moveaxis(_drawn(surface, spots, accent, width, height)[0][:, :, :2]/255, 2, 0))
    if panes:
        texture[-stickers.HIGH:] = 0
        for i, pane in enumerate(panes):
            if pane is not None:
                texture[-stickers.HIGH:, i*stickers.WIDE:(i+1)*stickers.WIDE] = pane[1]
        surface, near, label, spots, role = _glazed(surface, near, label, spots, role, [pane and pane[0] for pane in panes], height)
        more["panes"] = [pane is not None for pane in panes]
    raw, facts = pack(surface, near, label, spots, texture, role=role, **more)
    return raw, dict(facts, charts=int(count), density=round(float(density.min())))


def pack(surface, near, label, spots, texture, mounts=(), copies=1, pipes=(), ground=0., role=None, panes=(False, False), accents=None):
    """Pack one part whose texture is ready. Returns its bytes and what they hold.

    label has the chart of every face, and spots the place of its corners on the texture, in texels. mounts
    are places that the guest needs in the picture, like the two brake lights. The only one of a wide body says how
    much further out its front and its rear wheels stand. An exhaust has one copy of its list for each pipe, and pipes
    says where a rear bumper or a wide body has them. role says how each face takes the light,
    if its material does not. The paint of a part with one copy can wear the picture of the whole car, where
    the surface itself says its places. panes says which windows have a place for a sticker, at the end of the texture.
    accents are the shares() of its texels, for rims.
    """
    height, width = texture.shape
    require(len(near) == len(label) == len(surface.faces) > 0 and len(mounts) <= 2 and len(pipes) <= 2 and copies in (1, 2),
            "unsupported block")
    require(all(8 <= side <= 1024 and log2(side) % 1 == 0 for side in (width, height)), "a texture needs a power of two")
    owner, point, index = _corners(surface, label)
    spot, normal = np.empty((len(owner), 2)), np.zeros((len(owner), 3))
    spot[index] = spots
    require(abs(spot[index]-spots).max() < 1e-6 and (spots >= 0).all() and (spots <= (width, height)).all(), "bad places on a texture")
    size = np.sqrt(mesh._length(mesh._cross(surface.xyz[surface.faces])))
    np.add.at(normal, index.ravel(), (mesh._unit(surface.normals)*size[:, None, None]).reshape(-1, 3))
    normal, role = mesh._unit(normal), mesh._roles(surface.mat) if role is None else role

    row = role[np.unique(label, return_index=True)[1]][owner]*16+np.clip(np.rint(normal[:, 2]*10+5), 0, 15).astype(int)
    turn = np.rint(np.arctan2(normal[:, 1], -normal[:, 0])*DIRECTIONS/2/np.pi).astype(int) % DIRECTIONS
    # On the picture of the whole car, a chart can have seams. A strip does not go on over them.
    painted = (role == PAINT) & (copies == 1)
    skin = np.where(painted[:, None, None], surface.uv, 0).reshape(-1, 2)
    split, first, which = np.unique(np.column_stack((index.ravel(), np.rint(skin*4096))), axis=0, return_index=True, return_inverse=True)
    corner, skin, which = split[:, 0].astype(int), skin[first], which.reshape(-1, 3)
    records, words, others, seen = [], [[[], []] for _ in range(len(surface.xyz))], [], []
    for part, group in ((0, near & painted), (0, near & ~painted), (1, ~near & ~painted), (1, ~near & painted)):
        for i in np.unique(label[group]):
            for strip in strips(which[(label == i) & group].tolist()):
                for k, at in enumerate(strip):
                    c = corner[at]
                    words[point[c]][part].append(len(records) << 20 | int(row[c])*256+int(turn[c]))
                    records.append((0xf0000000 if k == len(strip)-1 else 0xe0000000, 0, 0, 0,
                                    spot[c, 0]/width, spot[c, 1]/height, 0, 0))
                    others.append(skin[at])
        seen.append(len(records))
    seen, painted = (seen[1], seen[3]), (seen[0], seen[3]-seen[2])
    model, points, uses = b"".join(struct.pack("<3i", *_place(p, ground)) for p in mounts), [], []
    for lists in ([refs[0] for refs in words], [refs[0]+refs[1] for refs in words]):
        # A point with very many uses comes more than once.
        some = [(i, refs[k:k+USES]) for i, refs in enumerate(lists) for k in range(0, len(refs), USES)]
        some.sort(key=lambda row: (len(row[1]), row[0]))
        model += b"".join(struct.pack("<3i", *_place(surface.xyz[i], ground)) for i, _ in some)
        model += b"".join(struct.pack(f"<{len(refs)}I", *refs) for _, refs in some)
        points.append(len(some))
        uses.append([sum(len(refs) == n+1 for _, refs in some) for n in range(USES)])
    require(len(records) <= 4096 and max(points) <= POINTS and row.max() < 128, "a block is too large")
    before = HEAD.size+len(model)
    model += np.array(others[:painted[0]]+others[len(others)-painted[1]:], "<f4").tobytes()
    model += bytes(-(HEAD.size+len(model)) % 32)
    listed = b"".join(struct.pack("<4I2f2I", *record) for record in records)
    first = HEAD.size+len(model)
    sizes = int(log2(width))-3 << 3 | int(log2(height))-3
    head = HEAD.pack(MAGIC, *points, *seen, len(mounts), first, first+copies*len(listed), SURFACE | sizes, len(listed),
                     *(v for p in [*pipes, *[(0, 0, ground)]*(2-len(pipes))] for v in _place(p, ground)), len(pipes),
                     copies | panes[0] << 16 | panes[1] << 17 | (accents is not None) << 18,
                     *(n for pair in zip(*uses) for n in pair), *painted, before)
    require(accents is None or accents.shape == texture.shape, "the shares of another texture")
    raw = head+model+copies*listed+texture.astype("<u2").tobytes()+(b"" if accents is None else accents.tobytes())
    return raw, dict(near_points=points[0], points=points[1], near_faces=int(near.sum()),
                     faces=len(surface.faces), near_records=seen[0], records=seen[1], painted=painted[0], bytes=len(raw))


def _place(point, ground):
    """A point in the units of the guest, 1024 to the metre."""
    x, y, z = point
    require(abs(x) <= 3.3 and abs(y) <= 1.5 and abs(z-ground) <= 2.4, "a part outside the car")
    return tuple(round(1024*v) for v in (x, y, z-ground))


def about(raw):
    """What a block says about itself. Used by the tests and by hub.py."""
    names = "magic near_points points near_records records mounts list texture surface stride".split()
    head = HEAD.unpack_from(raw)
    found = dict(zip(names, head), copies=head[17] & 65535, panes=[bool(head[17] >> bit & 1) for bit in (16, 17)], accents=head[17] >> 18 & 1,
                 pipes=[head[10+3*i:13+3*i] for i in range(head[16])],
                 near_uses=head[18:34:2], uses=head[19:34:2], painted=head[34:36], skin=head[36])
    width, height = (8 << (found["surface"] >> shift & 7) for shift in (3, 0))
    require(found["magic"] == MAGIC and found["near_points"] <= found["points"] and found["near_records"] <= found["records"] and
            found["list"] % 32 == found["texture"] % 32 == 0 and found["stride"] == 32*found["records"] and
            found["texture"] == found["list"]+found["copies"]*found["stride"] and
            len(raw) == found["texture"]+(2+found["accents"])*width*height and
            found["painted"][0] <= found["near_records"] and found["painted"][1] <= found["records"]-found["near_records"] and
            HEAD.size <= found["skin"] <= found["list"]-8*sum(found["painted"]) and (found["copies"] == 1 or not any(found["painted"])) and
            (sum(found["uses"]), sum(found["near_uses"])) == (found["points"], found["near_points"]), "not a block of a car")
    return dict(found, width=width, height=height)


def alone(raw):
    """A block from a disc without the rest of its last sector."""
    texture, surface, more = (HEAD.unpack_from(raw)[at] for at in (7, 8, 17))
    return raw[:texture+(2+(more >> 18 & 1) << 6+(surface & 7)+(surface >> 3 & 7))]


def unpack(raw):
    """The triangles of a block as the guest draws them: places, texture coordinates, and rows and directions of the table of light.
    skin has the coordinates on the picture of the whole car, for the corners that paint names. shares are None without colours
    for single parts."""
    head = about(raw)
    records = np.frombuffer(raw, "<u4", 8*head["records"], head["list"]).reshape(-1, 8)
    uv = np.frombuffer(raw, "<f4", 8*head["records"], head["list"]).reshape(-1, 8)[:, 4:6]
    place, light = np.zeros((len(records), 3)), np.zeros((len(records), 2), int)
    at = HEAD.size+12*head["mounts"]+12*head["near_points"]+4*head["near_records"]  # The points of the showroom have them all.
    points = np.frombuffer(raw, "<i4", 3*head["points"], at).reshape(-1, 3)/1024
    words = np.frombuffer(raw, "<u4", head["records"], at+12*head["points"])
    place[words >> 20] = np.repeat(points, np.repeat(np.arange(USES)+1, head["uses"]), axis=0)
    light[words >> 20] = np.column_stack((words >> 8 & 127, words & 127))
    ends = np.flatnonzero(records[:, 0] == 0xf0000000)
    faces = np.concatenate([np.arange(a, b-1)[:, None]+[0, 1, 2] for a, b in zip([0, *ends[:-1]+1], ends)])
    size = head["height"], head["width"]
    page = np.frombuffer(raw, "<u2", size[0]*size[1], head["texture"]).reshape(size)
    accents = np.frombuffer(raw, np.uint8, offset=head["texture"]+page.nbytes).reshape(size) if head["accents"] else None
    paint, skin = np.zeros(len(records), bool), np.zeros((len(records), 2))
    paint[:head["painted"][0]] = paint[len(records)-head["painted"][1]:] = True
    skin[paint] = np.frombuffer(raw, "<f4", 2*paint.sum(), head["skin"]).reshape(-1, 2)
    return dict(head, place=place, light=light, uv=uv, faces=faces, page=page, shares=accents, paint=paint, skin=skin,
                mount=[np.array(struct.unpack_from("<3i", raw, HEAD.size+12*i))/1024 for i in range(head["mounts"])])


def worn(parts):
    """The blocks that one sees of a car. parts has an unpacked one for each kind, or None. A wide body is there instead of
    the bumpers and skirts, and its mount says how much further out the front and the rear wheels stand."""
    body, rims = parts["body"], parts.get("rims")
    if body["mount"]:
        parts = {kind: part for kind, part in parts.items() if kind not in OWN}
        if rims is not None:
            place, (front, rear, _) = rims["place"].copy(), body["mount"][0]
            place[:, 1] += np.sign(place[:, 1])*np.where(place[:, 0] > 0, front, rear)
            parts["rims"] = dict(rims, place=place)
    return [part for part in parts.values() if part is not None]


def picture(raws, turn=0., size=(640, 360), eye=1.55, lens=6.6, zoom=1., paint=None, race=False, skin=None):
    """Draw blocks, packed or not, like the board: seen from behind and turned by some degrees. For looking at parts without the game.
    skin has the texels of skins.mixed(), for a car that wears a picture."""
    width, height = size
    colours = np.array(list(polygons.colours(paint or polygons.PAINTS[0], skin is not None)), np.uint32).reshape(-1, 64, 2)
    parts = [raw if isinstance(raw, dict) else unpack(raw) for raw in raws]
    pipes = next((part["pipes"] for part in parts if part["pipes"]), [])
    image, near = np.zeros((height, width, 3)), np.zeros(width*height)
    c, s = np.cos(np.radians(turn)), np.sin(np.radians(turn))
    for part in parts:
        faces = part["faces"][part["faces"][:, 2] < part["near_records"]] if race else part["faces"]
        for shift in (np.array(pipes)/1024 if part["copies"] == 2 else [np.zeros(3)]):
            x, y, z = (part["place"]+shift).T
            depth = lens+c*x+s*y
            scale = 400*zoom*width/640/depth
            screen = np.column_stack((width/2+(s*x-c*y)*scale, height*.42+(eye-z)*scale, depth))
            for a, b, d in faces:
                corners = screen[[a, b, d]]
                px, py, w = _inside(corners[:, :2], 1e-6)
                keep = (px >= 0) & (py >= 0) & (px < width) & (py < height)
                w = w[keep]/corners[:, 2]
                inverse = w.sum(1)
                at = py[keep]*width+px[keep]
                front = inverse >= near[at]
                at, inverse, w = at[front], inverse[front], w[front]/inverse[front][:, None]
                if skin is not None and part["paint"][a]:
                    u, v = (w @ part["skin"][[a, b, d]] % 1).T
                    texel = skin[(v*len(skin)).astype(int), (u*len(skin)).astype(int)].astype(int)
                    own = np.column_stack(((texel >> 11)*255/31, (texel >> 5 & 63)*255/63, (texel & 31)*255/31))
                else:
                    u, v = (w @ part["uv"][[a, b, d]]).T
                    texel = part["page"][np.minimum((v*part["height"]).astype(int), part["height"]-1),
                                         np.minimum((u*part["width"]).astype(int), part["width"]-1)]
                    shown = texel >= 0x8000
                    at, texel, w, inverse = at[shown], texel[shown], w[shown], inverse[shown]
                    own = np.column_stack([(texel >> bit & 31)*255/31 for bit in (10, 5, 0)])
                near[at] = inverse
                row, side = part["light"][[a, b, d]].T
                light = colours[row, ((side+int(turn*DIRECTIONS/360)) % DIRECTIONS)//4]
                rgb = [[(light[:, k] >> bit & 255).astype(float) for bit in (16, 8, 0)] for k in (0, 1)]
                base, more = (w @ np.array(values).T for values in rgb)
                image.reshape(-1, 3)[at] = own*base/255+more
    return image.clip(0, 255).astype(np.uint8)
