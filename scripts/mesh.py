# SPDX-License-Identifier: Apache-2.0
"""Compile indexed, object-space car surfaces for live PowerVR rendering.

Reads the stock solids through car_art and convert. Format reference is
Michael Malura's re-nfsu, Apache-2.0. No image of the car is stored or used
as a texture. The only projection here bounds offline triangle visibility.
"""
from dataclasses import dataclass
import math
from pathlib import Path

import numpy as np

if __package__:
    from . import car_art as art
    from .convert import require
else:
    import car_art as art
    from convert import require


SIZE = 1024
VERTEX_TARGET = 645
FACE_TARGET = 1150
MATERIALS = ("other", "paint", "glass", "metal", "lamp", "tire")
# Only the wheel's mechanical components use the rim material. Several
# car-specific rim hashes occur in the same stock part.
WHEEL_METAL = -1
HEADLAMP = -2
# Views of the chase camera around the rear, with the steering and the suspension: degrees and metres.
CHASE = ((-27, 2.5), (-23, 3.), (-15, 2.65), (-7, 2.95), (0, 2.45), (0, 3.1), (7, 2.95), (15, 2.65), (23, 3.), (27, 2.5))


def _length(x):
    return np.linalg.norm(x, axis=-1)


def _dot(x, y):
    return np.einsum("...i,...i->...", x, y)


def _unit(x):
    return x / np.maximum(_length(x)[..., None], 1.e-12)


def _cross(tri):
    return np.cross(tri[:, 1]-tri[:, 0], tri[:, 2]-tri[:, 0])


def _project(points, angle, height, distance=7.8):
    """Normalized visibility sample around the car, for pruning only. Angle zero is behind it."""
    rad = math.radians(angle)
    c, s = math.cos(rad), math.sin(rad)
    z = height + points[:, 2].min()
    pitch = math.atan2(z-.48, distance)
    cp, sp = math.cos(pitch), math.sin(pitch)
    basis = np.array([[s, -c*sp, c*cp], [-c, -s*sp, s*cp], [0, -cp, -sp]])
    eye = np.array([-distance*c, -distance*s, z])
    xyz = (points-eye) @ basis
    require(np.all(xyz[:, 2] > 1), "car geometry outside the chase envelope")
    xy = xyz[:, :2]
    xy /= xyz[:, 2:]
    low = xy.min(0)
    size = np.ptp(xy, axis=0)
    require(np.all(size > .01), "empty exterior geometry")
    xy -= low
    xy *= np.min((np.array([art.WIDTH, art.HEIGHT])-4) / size)
    xy += 2
    return xyz


def _visible_faces(model):
    """Keep surfaces visible across the steering and suspension envelope.

    The z buffer contains inverse depth only. Keep a small depth tolerance
    and the underlayers of cutouts so the simplified shell has backing.
    """
    faces = model.faces[model.faces[:, 3] != art.LENS]
    survive = np.zeros(len(faces), bool)
    for angle, height in CHASE:
        screen = _project(model.vertices["p"], angle, height)
        pixel, f, bary, depth = art._fragments(screen, faces[:, :3])
        near = np.zeros(art.WIDTH*art.HEIGHT*art.SAMPLES**2)
        opaque = faces[f, 3] != art.BADGE
        tires = faces[f, 3] == art.TIRE
        if tires.any():
            uv = model.vertices["uv"][faces[f[tires], :3]]
            tex = art._sample(model.images[art.TIRE], np.einsum("nij,ni->nj", uv, bary[tires]))
            opaque[tires] = tex[:, 3] >= 107
        np.maximum.at(near, pixel[opaque], depth[opaque])
        survive[f[depth+.000017 >= near[pixel]]] = True
    require(survive.any(), "no visible exterior surfaces")
    return faces[survive]


@dataclass
class Surface:
    xyz: np.ndarray
    faces: np.ndarray
    mat: np.ndarray
    uv: np.ndarray
    normals: np.ndarray


def _exterior(data, car, model):
    raw = art.source(data, f"Cars/{car}/GEOMETRY.BIN")
    extras = art._solids(raw, {part: f"{car}_KIT00_{part}_A" for part in ("WHEEL", "EXHAUST")})
    plate = art._solids(art.source(data, "Cars/PLATES/GEOMETRY.BIN"), {"PLATE": "LICENSE_PLATE_STYLE01_A"})
    # car_art mounts four wheels after the main shell, followed by the
    # exhaust instance(s) and plate. Resolve the wheels as distinct parts.
    tail_count = len(model.exhaust)*len(extras["EXHAUST"].vertices) + len(plate["PLATE"].vertices)
    end = len(model.vertices) - tail_count
    start = end - 4*len(extras["WHEEL"].vertices)
    require(0 < start < end, "missing mounted wheels")
    visible = _visible_faces(model)
    mat = visible[:, 3].copy()
    wheels = (visible[:, 0] >= start) & (visible[:, 0] < end)
    mat[wheels & (mat != art.TIRE)] = WHEEL_METAL
    corners = model.vertices[visible[:, :3]]
    # Coplanar badges would fight for depth with the reduced body below.
    # Give adhesive and plate surfaces a small outward offset in metres.
    for material, separation in ((art.BADGE, .006), (art.PLATE, .009)):
        group = mat == material
        corners["p"][group] += corners["n"][group]*separation
    # The axle-aligned wheel charts are independent of camera and steering.
    blurred = art.TextureIndex(data, [f"Cars/{car}/TEXTURES.BIN"]).get(car+"_KIT00_WHEEL_BLUR")
    if blurred is not None:
        model.images[WHEEL_METAL] = np.asarray(blurred)
        stride = len(extras["WHEEL"].vertices)
        for i in range(4):
            base = start + i*stride
            group = (visible[:, 0] >= base) & (visible[:, 0] < base+stride) & (mat == WHEEL_METAL)
            if not group.any():
                continue
            rim = corners["p"][group][:, :, [0, 2]]
            wheel = model.vertices["p"][base:base+stride, [0, 2]]
            mid = (wheel.max(0)+wheel.min(0))*.5
            radius = max(.1, _length(rim-mid).max())
            corners["uv"][group] = .5+(rim-mid)*[1, -1]*(.48/radius)
    return _weld(corners, mat)


def _weld(corners, mat):
    """A surface from the corners of its faces."""
    # Weld positions across duplicate material charts. Keep corner UVs and
    # normals independent, including hard panel seams and mirrored charts.
    positions = corners["p"].reshape(-1, 3).astype(float)
    _, idx, inv = np.unique(np.rint(positions*4000).astype(int), axis=0,
                            return_index=True, return_inverse=True)
    return _compact(Surface(positions[idx], inv.reshape(-1, 3), mat,
                            corners["uv"].astype(float), corners["n"].astype(float)))


def _compact(surface):
    f = surface.faces
    keep = _length(_cross(surface.xyz[f])) > 1.e-9
    require(keep.any(), "empty reduced mesh")
    used, inv = np.unique(f[keep], return_inverse=True)
    return Surface(surface.xyz[used], inv.reshape(-1, 3), surface.mat[keep],
                   surface.uv[keep], surface.normals[keep])


def _edges(f):
    edges = np.stack([f, np.roll(f, -1, axis=1)], axis=-1).reshape(-1, 2)
    return np.sort(edges, axis=1)


def _chase_cost(surface):
    """How much the shape of each face counts from behind the car."""
    mat = surface.mat
    cost = np.ones(len(mat))
    cost[mat == WHEEL_METAL] = .018
    cost[mat == art.TIRE] = .29
    cost[np.isin(mat, [art.BADGE, art.PLATE, art.DECAL])] = 28
    cost[mat == art.LAMP] = 9
    cost[mat == art.CHROME] = 12
    cost[mat == art.MIRROR] = 2
    # Contours around the tail, license recess and lights are prominent.
    # Reduce the cost of invisible backing pieces and the distant nose.
    cost[~np.isin(mat, [art.PAINT, art.GLASS, art.DECAL, art.BADGE, art.PLATE,
                        art.LAMP, art.CHROME, art.MIRROR, art.TIRE, WHEEL_METAL])] = .14
    centre_x = surface.xyz[surface.faces][:, :, 0].mean(1)
    cost[(centre_x < -1.65) & (mat == art.PAINT)] *= 3
    cost[centre_x > .65] *= .28
    return cost


def _quadrics(surface, cost, rims=1.8):
    """Accumulate weighted plane errors, including silhouette and chart rims. rims is their weight, or one for each edge of each face."""
    xyz, f, mat = surface.xyz, surface.faces, surface.mat
    tri = xyz[f]
    n = _unit(_cross(tri))
    planes = np.column_stack((n, -_dot(n, tri[:, 0])))
    q = np.zeros((len(xyz), 4, 4))
    penalty = planes[:, :, None]*planes[:, None, :]*cost[:, None, None]
    for i in range(3):
        np.add.at(q, f[:, i], penalty)

    # Add a perpendicular plane at each open edge or material discontinuity.
    pairs = np.column_stack((_edges(f), np.repeat(mat, 3)))
    _, first, counts = np.unique(pairs, axis=0, return_index=True, return_counts=True)
    rim = first[counts == 1]
    a, b = pairs[rim, :2].T
    perp = _unit(np.cross(xyz[a]-xyz[b], n[rim//3]))
    planes = np.column_stack((perp, -_dot(perp, xyz[a])))
    penalty = planes[:, :, None]*planes[:, None, :]*cost[rim//3, None, None]*np.broadcast_to(rims, len(pairs))[rim, None, None]
    np.add.at(q, a, penalty)
    np.add.at(q, b, penalty)
    return q


def _collapse(surface, quadrics, target):
    """Collapse independent pairs toward original source vertices."""
    xyz, f, mat = surface.xyz, surface.faces, surface.mat
    # Compare both collapse directions. The quadric error for
    # moving source to destination preserves original silhouette corners.
    edges = _edges(f)
    a, b = edges.T
    p = np.column_stack((xyz, np.ones(len(xyz))))
    error_a = np.einsum("ni,nij,nj->n", p[b], quadrics[a], p[b])
    error_b = np.einsum("ni,nij,nj->n", p[a], quadrics[b], p[a])
    src = np.where(error_a <= error_b, a, b)
    dst = np.where(error_a <= error_b, b, a)
    length2 = _dot(xyz[a]-xyz[b], xyz[a]-xyz[b])
    scores = np.minimum(error_a, error_b).clip(0) + length2*.018
    limit = min(target, max(8, len(np.unique(f))//6))
    occupied = np.zeros(len(xyz), bool)
    redirect = np.arange(len(xyz))
    count = 0
    for edge in np.argsort(scores, kind="stable"):
        u, v = src[edge], dst[edge]
        if occupied[u] or occupied[v]:
            continue
        occupied[u] = occupied[v] = True
        redirect[u] = v
        count += 1
        if count == limit:
            break
    # Prevent accidental face flips on the remaining shell.
    nf = redirect[f]
    original, changed = _cross(xyz[f]), _cross(xyz[nf])
    folded = _dot(original, changed) < -1.e-11
    if np.any(folded):
        revert = np.unique(f[folded])
        redirect[revert] = revert
        nf = redirect[f]
    keep = (nf[:, 0] != nf[:, 1]) & (nf[:, 1] != nf[:, 2]) & (nf[:, 2] != nf[:, 0])
    if keep.all():
        return False
    # Move texture coordinates and normals across the same chart when an
    # endpoint disappears. Independent UV copies remain at chart boundaries.
    uv, normals = surface.uv, surface.normals
    for side in (1, -1):
        endpoint = np.roll(f, -side, axis=1)
        move = (nf == endpoint) & (f != nf)
        if not np.any(move):
            continue
        row, slot = np.nonzero(move)
        other = (slot+side) % 3
        source = f[row, slot]
        target_uv = uv[row, other]
        target_n = normals[row, other]
        moved = np.where(nf != f)
        # Small local lookup by welded position, then test for a shared
        # material and matching UVs before propagating the endpoint.
        refs = np.full(len(xyz), -1, int)
        refs[source] = np.arange(len(source))
        hit = refs[f[moved]]
        ok = ((hit >= 0) & (mat[moved[0]] == mat[row[hit]])
              & (_length(uv[moved]-uv[row[hit], slot[hit]]) < 1.e-4))
        where = moved[0][ok], moved[1][ok]
        same = _dot(normals[where], normals[row[hit[ok]], slot[hit[ok]]]) > .8
        uv[where] = target_uv[hit[ok]]
        normals[where[0][same], where[1][same]] = target_n[hit[ok][same]]

    source = np.flatnonzero(redirect != np.arange(len(xyz)))
    quadrics[redirect[source]] += quadrics[source]
    surface.faces = nf[keep]
    surface.mat = mat[keep]
    surface.uv = uv[keep]
    surface.normals = normals[keep]
    return True


def _reduce(surface, quadrics, points, faces):
    """Collapse edges until a surface has at most so many points and faces, or as few as it can."""
    for _ in range(40):
        remaining = len(np.unique(surface.faces)) - points
        budget = max(remaining, (len(surface.faces)-faces+1)//2)
        if budget <= 0 or not _collapse(surface, quadrics, budget):
            break
    return _compact(surface)


def _simplify(surface):
    result = _reduce(surface, _quadrics(surface, _chase_cost(surface)), VERTEX_TARGET, FACE_TARGET)
    require(len(result.xyz) <= 768 and len(result.faces) <= 1200, "reduced mesh outside device budget")
    return result


def _roles(mat):
    roles = np.zeros(len(mat), int)
    roles[mat == art.PAINT] = 1
    roles[np.isin(mat, [art.GLASS, art.DECAL, art.BORDER])] = 2
    roles[np.isin(mat, [art.CHROME, art.MIRROR, art.RIM, WHEEL_METAL, HEADLAMP])] = 3
    roles[mat == art.LAMP] = 4
    roles[mat == art.TIRE] = 5
    return roles


def _normals(surface):
    t = surface.xyz[surface.faces]
    cross = _cross(t)
    geometric = _unit(cross)
    corners = _unit(surface.normals)
    corner_len = _length(corners)
    corners = np.where((corner_len < .01)[..., None], geometric[:, None, :], corners)
    # Preserve the dominant panel at welded seams. Corner normals stay split.
    weight = np.sqrt(_length(cross))
    total = np.zeros_like(surface.xyz)
    for col in range(3):
        np.add.at(total, surface.faces[:, col], weight[:, None]*corners[:, col])
    weak = _length(total) < 1.e-9
    if weak.any():
        fallback = np.zeros_like(total)
        fallback[surface.faces] = corners
        total[weak] = fallback[weak]
    return _unit(total), corners


def _layout(surface):
    """Allocate square charts by physical area and texture detail."""
    area = _length(_cross(surface.xyz[surface.faces])) * .5
    priority = np.ones(len(area))
    mat = surface.mat
    priority[mat == art.TIRE] = .88
    priority[np.isin(mat, [art.BADGE, art.DECAL, art.LAMP])] = 2.4
    priority[mat == art.PLATE] = 4.4
    priority[mat == WHEEL_METAL] = .62
    scale = priority * np.maximum(area, .00001)**.34
    order = np.argsort(-scale, kind="stable")
    target = SIZE * .92 / _length(scale)
    for _ in range(16):
        side = np.clip(np.rint(scale*target/4).astype(int)*4, 12, 192)
        x = y = row = 0
        offset = np.empty((len(side), 2), int)
        for i in order:
            if x+side[i] > SIZE:
                x = 0
                y += row
                row = 0
            offset[i] = (x, y)
            x += side[i]
            row = max(row, side[i])
        if y+row <= SIZE:
            return offset, side
        target *= .96
    raise ValueError("surface atlas would overflow")


def _surface_colour(images, mat, p, n, uv):
    """Local materials only. The guest supplies the current view and light."""
    rgb = np.full(p.shape, 14., dtype=float)
    alpha = np.ones(len(mat), bool)
    height = np.clip((p[:, 2]+.1)*3.4, 0, 1)
    up = n[:, 2]
    # Use a neutral satin substrate. Keep bottom lips dark and let the
    # highlights at panel shoulders survive subsequent paint modulation.
    paint = mat == art.PAINT
    tex = art._sample(images[art.PAINT], uv[paint])
    mask = np.clip((tex[:, 3:4]-58)/190, 0, 1)
    intensity = (160+42*up+22*height+32*np.exp(-((up-.35)/.14)**2))
    intensity *= .78+.22*height
    rgb[paint] = (1-mask)*intensity[paint, None] + mask*(tex[:, :3]*.91+6)
    glass = np.isin(mat, [art.GLASS, art.DECAL, art.BORDER])
    rgb[glass] = np.array([10, 17, 30]) + 9*np.maximum(up[glass, None], 0)
    decal = mat == art.DECAL
    if decal.any():
        st = (uv[decal]-[.5, .205])/[.68, .185]+.5
        inside = np.all((st >= 0) & (st <= 1), axis=1)
        logo = art._sample(images[art.DECAL], st)
        amount = logo[:, 3:4]/255 * inside[:, None] * .93
        rgb[decal] = (1-amount)*rgb[decal] + amount*logo[:, :3]
    metal = np.isin(mat, [art.CHROME, art.MIRROR, art.RIM, WHEEL_METAL])
    rgb[metal] = (132+65*up[metal, None])*np.array([.86, .95, 1.])
    if WHEEL_METAL in images:
        rim = mat == WHEEL_METAL
        tex = art._sample(images[WHEEL_METAL], uv[rim])
        rgb[rim] = 8 + tex[:, :3]*.98
    for item in (art.TIRE, art.BADGE, art.LAMP, art.UNDER, art.PLATE, HEADLAMP):
        use = mat == item
        if not use.any():
            continue
        tex = art._sample(images[item], uv[use])
        value = tex[:, :3]
        if item in (art.TIRE, art.BADGE):
            alpha[use] = tex[:, 3] >= 107
        if item == art.TIRE:
            value = 7+value*.26
        elif item == art.LAMP:
            value = value*[1.68, .43, .41]+(value[:, :1]/255)**3*[95, 93, 71]
        elif item == art.UNDER:
            value = 5+value*.22
        elif item == HEADLAMP:
            value = 12+value*1.1
        rgb[use] = value
    return np.clip(rgb, 0, 255), alpha


def _encode(rgb, opaque):
    r, g, b = (rgb.astype(np.uint16) >> 3).T
    return np.where(opaque, 0x8000 | (r << 10) | (g << 5) | b, 0).astype("<u2")


def _atlas(surface, images, normals):
    """Rasterize original texture charts in barycentric surface coordinates."""
    starts, side = _layout(surface)
    atlas = np.zeros((SIZE, SIZE), "<u2")
    # Centre every UV endpoint on a texel, with a two-texel sampling guard.
    uv = np.repeat(starts[:, None, :], 3, axis=1).astype(float) + 2.5
    uv[:, 1, 0] += side-5
    uv[:, 2, 1] += side-5
    tri = surface.xyz[surface.faces]
    for length in np.unique(side):
        # The square's guard texels repeat its nearest triangle edge. Offsets
        # and normalized UVs therefore work with nearest or bilinear sampling.
        row, col = np.indices((length, length)).reshape(2, -1)
        v = (row-2)/(length-5)
        u = (col-2)/(length-5)
        bary = np.maximum(np.column_stack((1-u-v, u, v)), 0)
        bary /= bary.sum(1, keepdims=True)
        charts = np.flatnonzero(side == length)
        batch = max(1, 65536 // (length*length))
        for begin in range(0, len(charts), batch):
            ids = charts[begin:begin+batch]

            def interp(attr):
                return (bary @ attr[ids]).reshape(-1, attr.shape[-1])

            pixels = np.repeat(surface.mat[ids], len(bary))
            rgb, alpha = _surface_colour(images, pixels, interp(tri),
                                         _unit(interp(normals)), interp(surface.uv))
            x, y = starts[ids].T
            atlas[y[:, None]+row, x[:, None]+col] = _encode(rgb, alpha).reshape(len(ids), -1)
    return uv/SIZE, atlas.tobytes()


def bake(data: Path, car="RX7"):
    """Return metres, indexed triangles, normalized corner UVs, ARGB1555 and metadata."""
    model = art._assemble(data, car)
    exterior = _exterior(data, car, model)
    visible_faces = len(exterior.faces)
    reduced = _simplify(exterior)
    normals, corner_normals = _normals(reduced)
    uv, atlas = _atlas(reduced, model.images, corner_normals)
    metadata = {
        "car": car, "format": "ARGB1555", "width": SIZE, "height": SIZE,
        "source_vertices": len(model.vertices), "source_faces": len(model.faces),
        "visible_faces": visible_faces, "vertices": len(reduced.xyz), "faces": len(reduced.faces),
        "parts": model.parts, "ground_z": float(model.vertices["p"][:, 2].min()),
        "lights": model.lights.tolist(), "exhaust": model.exhaust.tolist(),
        "normals": normals.tolist(), "corner_normals": corner_normals.tolist(),
        "materials": [MATERIALS[role] for role in _roles(reduced.mat)],
    }
    return reduced.xyz, reduced.faces, uv, atlas, metadata
