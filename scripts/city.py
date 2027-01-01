# SPDX-License-Identifier: Apache-2.0
"""Reduce PC static scenery to textured PS1 strips in each route sector.

Layout reference: Michael Malura's re-nfsu (Apache-2.0). Adapted for bounded
Python parsing, offline route sampling, texture atlases and PS1 quad packing.
"""
from collections import Counter, defaultdict, namedtuple
import heapq
import math
from pathlib import Path
import struct

import numpy as np
from PIL import Image, ImageChops, ImageEnhance, ImageFilter

if __package__:
    from .convert import COURSES, MAX_BYTES, aligned, chunks, require, source, survey, unpack, world
    from .textures import TextureIndex
else:
    from convert import COURSES, MAX_BYTES, aligned, chunks, require, source, survey, unpack, world
    from textures import TextureIndex


QUADS = 16
QUAD = struct.Struct("<I" + "hhhBB" * 4)
STRIDE = 4 + QUADS * QUAD.size
# A picture can go over a panel this many times in each direction.
REPEATS = 8
# The street program loads the pictures on the way, in cells of 1 KiB. A cell has
# 32 rows of 16 halfwords in the memory of the PS1. Three areas have room for
# eight by eight of them. See src/pictures.h.
CELL, GRID = 32, 8
SIDES = 32, 64, 128
# The shapes of a picture, in cells and in texels. With 16 colours a cell is 64
# texels wide, with 256 it is 32. The first shape is the smallest.
Shape = namedtuple("Shape", "w h width height colours")
SHAPES = [Shape(width // texels, height // CELL, width, height, colours) for colours, texels in ((16, 64), (256, 32))
          for width in SIDES if width >= texels for height in SIDES]
# Each picture has a palette of its own. They lie below the screen, in ROWS rows
# from TOP on, at these multiples of 16 halfwords. src/spray.h needs the gap.
TOP, ROWS, COLUMNS = 480, 20, (*range(32), *range(33, 40))
# It draws so many panels of a sector, up to that many sectors ahead. Their
# pictures arrive two sectors earlier, and the car can go back by one.
DRAWN = (10, 5), (6, 9), (3, 15)
EARLY, LATE = 2, 1
# Behind that many panels a sector has a word for each of them, with the palette
# and the texture page of its picture. The words come twice, for the street program
# makes the first ones dark while a picture is not in memory. Then follows a word
# with a bit for each board across the street, which shows its picture to both sides.
LOOKS_AT = 4 + DRAWN[0][0] * QUAD.size
OWN_AT = LOOKS_AT + 4 * DRAWN[0][0]
BOARDS_AT = OWN_AT + 4 * DRAWN[0][0]
# When a race starts again, the pictures of the first sectors arrive in a single
# frame. It has time for so many cells.
CLOSE, BURST = 4, 72
# The store in Dreamcast RAM. Its header fills the first cell.
HEADER = struct.Struct("<Ii256H")
STORE = 0xf0000
# The ends of the names of lights that belong to the wall of the same name.
LAYERS = "_ILLU", "_NEON", "_NEO", "_LIT", "LIT", "_WIN", "_L", "L", "_N", "W"
# What stands on a bridge and is not the bridge.
FENCES = "FENCE", "GUARDRAIL"


class _Lit:
    """A wall with the lights that the game adds to it."""
    def __init__(self, wall, lights):
        self.name, self.wall, self.lights = lights.name, wall, lights

    def image(self):
        wall = self.wall.image()
        lights = self.lights.image().convert("RGB").resize(wall.size, Image.Resampling.LANCZOS)
        picture = ImageChops.add(wall.convert("RGB"), lights)
        picture.putalpha(wall.getchannel("A"))
        return picture


class _Turned:
    """A picture that lies on its side in the game."""
    def __init__(self, texture, turn):
        self.name, self.texture, self.turn = texture.name + " TURNED", texture, turn

    def image(self):
        return self.texture.image().transpose(self.turn)


def _turned(key, turn):
    return key | turn << 32


def _materials(textures):
    """The pictures that can stand beside a street, also turned to either side.

    The game draws lit windows and neon tubes over a wall and adds them to it.
    Here they are part of its picture. A glow around a lamp is not a wall, and
    neither is the pavement, which also serves as the dark back of neon signs.
    """
    names = {texture.name: texture for texture in textures.values()}
    result = {}
    for key, texture in textures.items():
        name = texture.name
        if name.startswith("ARC_SIDEWALK"):
            continue
        if texture.adds_light:
            walls = [name[:-len(end)] for end in LAYERS if name.endswith(end)]
            wall = next((names[w] for w in (*walls, *(w.replace("BLD", "BUILD") for w in walls)) if w in names), None)
            if wall is not None:
                texture = _Lit(wall, texture)
            elif name.startswith(("OBJ_", "SFX_", "XO_")) or "LIGHT" in name and "NEON" not in name:
                continue
        result[key] = texture
        result[_turned(key, 1)] = _Turned(texture, Image.Transpose.ROTATE_270)
        result[_turned(key, 2)] = _Turned(texture, Image.Transpose.ROTATE_90)
    return result


def _instances(raw, p, q):
    parts = {t: (a, b) for t, a, b in chunks(raw, p, q)}
    a, b = parts.get(0x34102, (0, 0))
    require((b - a) % 72 == 0 and b - a <= 72 * 65536, "invalid scenery slots")
    slots = [struct.unpack_from("<6I", raw, o) for o in range(a, b, 72)]
    a, b = parts.get(0x34103, (0, 0))
    a = aligned(a, 16)
    require(b >= a and (b - a) % 48 == 0, "invalid scenery placements")
    for o in range(a, b, 48):
        x0, y0, z0, x1, y1, z1, slot = struct.unpack_from("<6hH", raw, o)
        require(slot < len(slots), "bad scenery model slot")
        # 3x3 row-vector basis with scale baked in, followed at runtime by translation.
        transform = struct.unpack_from("<3f9h", raw, o + 16)
        require(all(abs(v) < 32768 for v in transform[:3]), "bad scenery translation")
        radius = .5 * abs(complex(x1 - x0, y1 - y0))
        yield slots[slot], complex(x0 + x1, y0 + y1) * .5, radius, transform


def _mesh(raw, p, q, textures, lights=False):
    """The corners with x, y, z, u and v, the triangles and the keys of their pictures. With lights each corner also has how bright the
    game draws the red, green and blue of its picture there."""
    parts = {t: (a, b) for t, a, b in chunks(raw, p, q, recursive=True)}
    a, b = parts.get(0x134011, (0, 0))
    head = aligned(a, 16)
    require(head + 26 <= b, "short scenery texture header")
    ntex = raw[head + 25]
    a, b = parts.get(0x134012, (0, 0))
    require(ntex * 8 <= b - a, "short scenery texture table")
    hashes = [struct.unpack_from("<I", raw, i)[0] for i in range(b - 8 * ntex, b, 8)]
    a, b = parts.get(0x134900, (0, 0))
    pos = aligned(a, 16) + 52
    require(pos + 4 <= b, "short scenery mesh descriptor")
    n, = struct.unpack_from("<I", raw, pos)
    if not n:
        return None
    a, b = parts.get(0x134b01, (0, 0))
    a = aligned(a, 128)
    require(n <= 65536 and b - a in (n * 24, n * 60), "bad scenery vertex buffer")
    if b - a != n * 24:  # Skinned crowd meshes don't use static scenery UVs.
        return None
    vertices = np.frombuffer(raw, dtype="<f4", offset=a, count=n * 6).reshape(n, 6)
    xyzuv = vertices[:, [0, 1, 2, 4, 5]]
    if lights:
        colour = np.frombuffer(raw, dtype="<u4", offset=a, count=n * 6).reshape(n, 6)[:, 3]
        xyzuv = np.column_stack([xyzuv, *((colour >> shift & 255).astype("<f4") / 128 for shift in (16, 8, 0))])
    require(np.all(np.abs(xyzuv) < 32768), "invalid scenery vertex")
    a, b = parts.get(0x134b03, (0, 0))
    a = aligned(a, 16)
    g, h = parts.get(0x134b02, (0, 0))
    g = aligned(g, 16)
    require(h >= g and (h - g) % 60 == 0, "bad scenery draw groups")
    faces, keys = [], []
    total = 0
    for o in range(g, h, 60):
        count, = struct.unpack_from("<I", raw, o + 12)
        slot = raw[o + 28]
        first, = struct.unpack_from("<I", raw, o + 52)
        total += count
        require(count % 3 == 0 and a + 2 * (first + count) <= b and total <= 600000,
                "bad scenery group bounds")
        if not count or slot >= ntex or hashes[slot] not in textures:
            continue
        indices = np.frombuffer(raw, dtype="<u2", offset=a + 2 * first, count=count)
        require(indices.max() < n, "bad scenery vertex index")
        faces.append(indices.reshape(-1, 3))
        keys.append(np.full(count // 3, hashes[slot], dtype=np.uint32))
    if not faces:
        return None
    return xyzuv, np.concatenate(faces), np.concatenate(keys)


def _world(raw, route, textures, lights=False):
    objects = {}
    placements = []
    for tag, p, q in chunks(raw, recursive=True):
        if tag == 0x80134010:
            header = next(((a, b) for t, a, b in chunks(raw, p, q) if t == 0x134011), None)
            require(header is not None, "missing scenery header")
            head, end = aligned(header[0], 16), header[1]
            require(head + 148 < end, "truncated scenery header")
            key, = struct.unpack_from("<I", raw, head + 16)
            name = raw[head + 148:min(head + 276, end)].partition(b"\0")[0]
            objects[key] = name, p, q
        elif tag == 0x80034100:
            for placement in _instances(raw, p, q):
                require(len(placements) < 100000, "too many scenery instances")
                placements.append(placement)
    seen, cache = set(), {}
    faces, keys, buildings = [], [], []
    total = 0
    for slots, centre, radius, transform in placements:
        if np.min(np.abs(route - centre)) > 85 + radius:
            continue
        best = next((k for k in slots if k in objects), None)
        if best is None:
            continue
        # The game supplies simplified facades in its third LOD slot.
        if objects[best][0].startswith(b"XB_") and slots[2] in objects:
            best = slots[2]
        name, p, q = objects[best]
        if (best, transform) in seen or b"TRACK" in name or name.startswith((b"ZP", b"XV", b"CROWD")):
            continue
        seen.add((best, transform))
        if best not in cache:
            cache[best] = _mesh(raw, p, q, textures, lights)
        if cache[best] is None:
            continue
        vertices, indices, materials = cache[best]
        total += len(indices)
        require(total <= 4000000, "scenery triangle budget exceeded")
        world = vertices.copy()
        matrix = np.array(transform[3:]).reshape(3, 3) / 8192
        world[:, :3] = vertices[:, :3] @ matrix + transform[:3]
        faces.append(world[indices])
        keys.append(materials)
        buildings.append(np.full(len(materials), name.startswith((b"XB_", b"XW_BUILDING"))))
    require(faces, "no static textured scenery")
    return np.concatenate(faces), np.concatenate(keys), np.concatenate(buildings)


def _panels(tris, keys, buildings):
    """Fit near-vertical triangle pairs to upright cards using their common diagonal."""
    xyz = tris[:, :, :3]
    normals = np.cross(xyz[:, 1] - xyz[:, 0], xyz[:, 2] - xyz[:, 0])
    area = np.hypot(normals[:, 0], normals[:, 1])
    use = (area > 1) & (np.abs(normals[:, 2]) < .55 * area)
    tris, keys, area, buildings = tris[use], keys[use], area[use], buildings[use]
    xy = tris[:, :, 0] + 1j * tris[:, :, 1]
    z = tris[:, :, 2]
    # The longest in-plane diagonal is common to both triangles in a rectangular face.
    delta = np.abs(xy - np.roll(xy, 1, axis=1)) * np.abs(z - np.roll(z, 1, axis=1))
    a = np.argmax(delta, 1)
    b = (a - 1) % 3
    rows = np.arange(len(a))
    flip = z[rows, a] > z[rows, b]
    a, b = np.where(flip, b, a), np.where(flip, a, b)
    start, end = xy[rows, a], xy[rows, b]
    bottom, top = z[rows, a], z[rows, b]
    width, height = np.abs(end - start), top - bottom
    # Reject thin slivers and irregular faces rather than fill empty space.
    use = ((width >= .6) & (width < 180) & (height >= .55) & (height < 220)
           & (area >= width * height * .70) & (area <= width * height * 1.18))
    uv0, uv1 = tris[rows, a, 3:], tris[rows, b, 3:]
    use &= np.min(np.abs(uv1 - uv0), axis=1) > .025
    # Select whether the source U or V axis runs along the horizontal edge.
    c = (a + 1) % 3
    c = np.where(c == b, (a - 1) % 3, c)
    corner = (np.abs(tris[rows, c, 3:] - uv0) > np.abs(tris[rows, c, 3:] - uv1))
    swapped = corner[:, 0] == (z[rows, c] > (top + bottom) / 2)
    use &= corner[:, 0] != corner[:, 1]
    return [x[use] for x in (start, end, bottom, top, uv0, uv1, swapped, keys, buildings)]


def _is_sign(name):
    return name.startswith(("SGN_", "ANM_")) or "SIGN" in name


def _is_back(name):
    """The plate behind a sign has a picture of its own."""
    return _is_sign(name) and ("BACK" in name or name.endswith("_B"))


# Parts of the names of walls and objects with writing: shop fronts, notices, buses, trucks and crates.
WRITING = ("SHOP", "STORE", "PAWN", "CANOPY", "SHACK", "GARAGE", "PARKING", "PAYPARK", "PUB_PAY", "TRESPASS",
           "VIOLATORS", "JUNKSIDE", "PULPMILL", "_BUS", "TRUCK", "BOXCAR", "TANKER_CRATE", "PINBALL", "_STWN",
           "_STWL16", "_WDWL03", "_BUILD_20", "_BUILD_21", "WALLBRKGREY", "EARTHY")
# Signs that only point somewhere.
POINTING = "ARROW", "CHEVRON", "TURN", "MEDIAN"


def _readable(name):
    """Whether a picture has to be the right way round for the driver."""
    return (_is_sign(name) or any(part in name for part in WRITING)) and not any(part in name for part in POINTING)


def _face_driver(route, forward, panels, textures):
    """Signs as this direction of the course sees them.

    The source draws both sides of a polygon, so its letters read backwards
    from behind. Most signs hide that with a plate. Show the plate when the
    driver comes from behind and the sign when he does not. Where a sign has no
    plate, turn its picture around, and do so with the writing on walls. An
    arrow has to go on pointing the same way.
    """
    start, end, bottom, top, uv0, uv1, swapped, keys, buildings = panels
    kinds = {k: (_is_sign(textures[k].name), _is_back(textures[k].name), _readable(textures[k].name))
             for k in map(int, set(keys.tolist()))}
    sign, back, letters = (np.array([kinds[int(k)][j] for k in keys], dtype=bool) for j in range(3))
    rows = np.flatnonzero(sign | letters)
    keep = np.ones(len(keys), dtype=bool)
    keep[back] = False
    if not len(rows):
        return panels
    middle, half = (start + end) / 2, np.abs(end - start) / 2
    near = np.concatenate([np.abs(middle[part, None] - route).argmin(axis=1)
                           for part in np.array_split(rows, len(rows) // 512 + 1)])
    # Three sectors before a sign, its letters have to be readable. One that stands far from
    # the street leaves the picture earlier.
    aside = np.abs(((middle[rows] - route[near]) * np.conj(np.asarray(forward)[near])).imag)
    eye = route[(near - np.ceil(np.clip(2 * aside, 24, 120) / 8).astype(int)) % len(route)]
    leftward = ((start[rows] - eye).conj() * (end[rows] - eye)).imag > 0
    level = np.where(swapped[rows], 1, 0)
    across = uv1[rows, level] - uv0[rows, level]
    down = uv0[rows, 1 - level] - uv1[rows, 1 - level]
    mirrored = (across * down < 0) ^ leftward ^ swapped[rows].astype(bool)
    fronts, plates = rows[mirrored & ~back[rows]], rows[back[rows]]
    signs = fronts[sign[fronts]]
    hidden = np.zeros(len(keys), dtype=bool)
    height = (bottom + top) / 2
    for plate in plates:
        along = (middle[signs] - middle[plate]) * (end[plate] - start[plate]).conjugate() / (2 * half[plate])
        on = ((np.abs(along.imag) < 1.5) & (np.abs(along.real) < half[plate] + 1)
              & (height[signs] > bottom[plate] - 1) & (height[signs] < top[plate] + 1))
        hidden[signs[on]] = True
        keep[plate] = on.any()
    keep[hidden] = False
    uv0, uv1 = uv0.copy(), uv1.copy()
    turned = {}
    for row in fronts[letters[fronts] & ~hidden[fronts]].tolist():
        turned.setdefault((int(keys[row]), int(swapped[row])), []).append(row)
    for (_, axis), waiting in turned.items():
        while waiting:
            # One picture can stretch over several panels. Turn all of them about its middle.
            group = [waiting.pop()]
            for row in group:
                near = np.abs(middle[waiting] - middle[row]) < half[waiting] + half[row] + .4
                group += [other for other, close in zip(waiting, near) if close]
                waiting = [other for other, close in zip(waiting, near) if not close]
            ends = np.concatenate([uv0[group, axis], uv1[group, axis]])
            total = ends.min() + ends.max()
            uv0[group, axis], uv1[group, axis] = total - uv0[group, axis], total - uv1[group, axis]
    return [x[keep] for x in (start, end, bottom, top, uv0, uv1, swapped, keys, buildings)]


def _spans(a, b, count, whole=False):
    """Split at whole UV repetitions and along long walls. Preserve cropped UVs.

    A whole panel is only split along the wall. The texture window repeats its picture.
    """
    lo, hi = sorted((a, b))
    if whole:
        # Very small patterns become larger, or they would need more than the 256 steps of a coordinate.
        if hi - lo > REPEATS * count:
            a, b = a * REPEATS * count / (hi - lo), b * REPEATS * count / (hi - lo)
        for j in range(count):
            u, v = a + (b - a) * j / count, a + (b - a) * (j + 1) / count
            shift = np.floor(min(u, v) + .025)
            yield j / count, (j + 1) / count, max(0., u - shift), max(0., v - shift)
        return
    if hi - lo > 2.02 or int(np.floor(lo + .025)) != int(np.floor(hi - .025)):
        # A PS1 page has no per-material wrap. Fold each repetition onto its own tile.
        n = min(6, max(1, round(hi - lo)))
        a, b = (0., float(n)) if b > a else (float(n), 0.)
        count = n * max(1, (count + n - 1) // n)
    else:
        shift = np.floor(lo + .025)
        a, b = max(0., a - shift), max(0., b - shift)
    for j in range(count):
        x, y = j / count, (j + 1) / count
        u, v = a + (b - a) * x, a + (b - a) * y
        shift = np.floor(min(u, v) + .001)
        yield x, y, min(1., max(0., u - shift)), min(1., max(0., v - shift))


def _route_cards(route, forward, altitude, widths, panels, textures, whole=False):
    start, end, bottom, top, uv0, uv1, swapped, keys, buildings = _face_driver(route, forward, panels, textures)
    middle = (start + end) / 2
    sectors = [[] for _ in route]
    seen = set()
    # Use complete tree silhouettes in place of disconnected branch polygons.
    names = {tex.name: key for key, tex in textures.items()}
    silhouettes = {True: names.get("ORG_PALMFRONDTOPBUSHIER"), False: names.get("ORG_MAPLEA01")}
    total = 0
    # Keep the distance matrix small even on the longest supported circuit.
    for batch in range(0, len(start), 512):
        distance = np.abs(middle[batch:batch + 512, None] - route)
        nearest = distance.argmin(axis=1)
        for j, i in enumerate(nearest):
            row = batch + j
            if distance[j, i] > 80 + abs(end[row] - start[row]) / 2:
                continue
            a, b = complex(start[row]), complex(end[row])
            low, high = float(bottom[row]), float(top[row])
            if high < altitude[i] + .7 or low > altitude[i] + 42:
                continue
            key = int(keys[row])
            identity = (key, round((a.real + b.real) * 2), round((a.imag + b.imag) * 2),
                        round(low * 4), round(high * 4), round(abs(b - a) * 4))
            if identity in seen:
                continue
            seen.add(identity)
            material = textures[key].name
            sign, back = _is_sign(material), _is_back(material)
            if material.endswith("SHINGLES"):
                continue
            tree = material.startswith("ORG_")
            if tree:
                palm = "PALM" in material
                key = silhouettes[palm]
                if key is None or high < altitude[i] + 4:
                    continue
                x = complex((a + b) * .5 - route[i]) * forward[i].conjugate()
                if abs(x.imag) < widths[i] * .010 or abs(x.imag) > 55:
                    continue
                height = min(27., high - altitude[i])
                span = min(6., height * (.29 if palm else .42))
                coords = [(-x.imag + offset, h, x.real - offset * np.sign(x.imag) * .6, u, v)
                          for h, v in ((height, 0.), (-.25, 1.))
                          for offset, u in ((-span, 0.), (span, 1.))]
                score = .53 * height * span / (10 + abs(x.imag)) ** 2
                sectors[i].append((score, x.imag < 0, key, coords, "tree"))
                continue
            swap = bool(swapped[row])
            # What hangs over a street goes on in pieces, see _overhead.
            single = whole and (bool(buildings[row]) or low <= altitude[i] + 2)
            xs = list(_spans(float(uv0[row, int(swap)]), float(uv1[row, int(swap)]),
                             int(np.ceil(abs(b - a) / 10)), single))
            ys = list(_spans(float(uv0[row, 1 - swap]), float(uv1[row, 1 - swap]), 1, single))
            if single and swap:
                # Turn the picture instead of the panel. The guest lights walls by the height in their picture.
                swap, turn = False, 1 if ys[0][2] > ys[0][3] else 2
                key = _turned(key, turn)
                flip = [(x, y, math.ceil(max(u, v) - .025) - u, math.ceil(max(u, v) - .025) - v)
                        for x, y, u, v in (xs if turn == 1 else ys)]
                xs, ys = (flip, ys) if turn == 1 else (xs, flip)
            total += len(xs) * len(ys)
            require(total <= 600000, "too many scenery strips")
            for t0, t1, u0, u1 in xs:
                p, q = a + t0 * (b - a), a + t1 * (b - a)
                centre = .5 * (p + q)
                sector = int(np.argmin(np.abs(centre - route))) if len(xs) > 1 else int(i)
                origin, basis = route[sector], forward[sector].conjugate()
                left, right = (p - origin) * basis, (q - origin) * basis
                lateral = -(left + right).imag * .5
                span = abs(right - left)
                if abs(lateral) > 78 or max(abs(left.real), abs(right.real)) > 16:
                    continue
                for vstart, vend, v0, v1 in ys:
                    h0 = low + (high - low) * vstart - altitude[sector]
                    h1 = low + (high - low) * vend - altitude[sector]
                    if h1 < .6 or h0 > 42 or h0 < -75:
                        continue
                    if h0 < 5 and (left.imag * right.imag < 0 or
                                   min(abs(left.imag), abs(right.imag)) < widths[sector] * .009):
                        continue
                    # Small pieces of adjoining bridges can appear suspended over open
                    # water once their supporting decks have been culled.
                    if not sign and ((abs(lateral) > 26 and "CONCRET" in material)
                                     or (abs(lateral) > 48 and h1 < 16)):
                        continue
                    # Prioritize large, near, street-facing surfaces. Boost signs while
                    # reserving enough room for the buildings behind them.
                    depth = 12 + abs(lateral)
                    area = span * min(24, h1 - h0)
                    score = area / (depth * depth + (2 * max(h0, 0)) ** 2)
                    kind = "detail"
                    if sign:
                        score *= 4 if back else 16
                        kind = "sign"
                    elif buildings[row] and h1 > 6 and h1 - h0 > 3 and span > 1.5:
                        kind = "building"
                        if any(t in material for t in ("CONCRET", "BRICK", "WALL", "WALKWAY", "ROOF", "STWL")):
                            score *= .18
                        if (any(t in material for t in ("OFFICE", "HTECH", "STORE", "SHOP", "WIN", "BKBUI"))
                                or isinstance(textures[key], _Lit)):
                            score *= 2.5
                    elif h0 > 2 and (min(abs(left.imag), abs(right.imag)) > 8 or h1 - h0 > 4):
                        continue
                    elif h0 <= 2:
                        h0 = min(h0, -.4)
                    coords = []
                    for h, v in ((h1, v1), (h0, v0)):
                        for pt, u in ((left, u0), (right, u1)):
                            coords.append((-pt.imag, h, pt.real, v if swap else u, u if swap else v))
                    sectors[sector].append((score, lateral > 0, key, coords, kind))
    thin = {key for key, texture in textures.items() if any(part in texture.name for part in FENCES)} if whole else ()
    sectors = [_overhead(cards, width * .01, thin, whole) for cards, width in zip(sectors, widths, strict=True)]
    _frontage(sectors, widths, False, textures if whole else None)
    _frontage(sectors, widths, True, textures if whole else None)
    return sectors


def _repetition(points):
    """The metres that one repetition of a card's picture takes across and up, and where the card's top is in it."""
    a, b, c = points[:3]
    across = math.hypot(b[0] - a[0], b[2] - a[2]) / max(abs(b[3] - a[3]), .02)
    return across, (a[1] - c[1]) / max(abs(c[4] - a[4]), .02), a[4] % 1


def _overhead(cards, edge, thin=(), whole=False):
    """Keep what hangs over a street only where it reaches from one side to the other.

    The guest draws upright cards. Of a bridge or a viaduct along the street
    they show loose slabs without a deck or a pillar. One beam in two halves
    stands for whatever crosses, on a post at either side of the street. The
    materials in thin are fences, which do not make a bridge.
    """
    hanging = [card for card in cards if card[4] == "detail" and card[3][-1][1] > 2]
    if not hanging:
        return cards
    cards = [card for card in cards if card not in hanging]
    spans = sorted((*sorted((points[0][0], points[1][0])), points[-1][1], points[0][1], points, key, score)
                   for score, _, key, points, _ in hanging if points[-1][1] >= 4.4 and key not in thin)
    reach, run = -math.inf, []
    for span in spans:
        if span[0] > reach + 1:
            if reach >= edge:
                break
            run = []
        run.append(span)
        reach = max(reach, span[1])
    if not run or run[0][0] > -edge or reach < edge:
        return cards
    left, right, low, high, points, key, _ = max(run, key=lambda span: (span[1] - span[0]) * (span[3] - span[2]))
    across, up, _ = _repetition(points)
    first, last = max(run[0][0], -40.), min(reach, 40.)
    # The beam keeps the slant of its widest piece.
    slope = (points[1][2] - points[0][2]) / (points[1][0] - points[0][0]) if right - left > 1 else 0.
    middle = (points[0][2] + points[1][2]) / 2 - slope * (left + right) / 2
    for a, b in ((first, 0.), (0., last)):
        # Without a texture window the picture is there once.
        wide, tall = (min(REPEATS, (b - a) / across), min(REPEATS, (high - low) / up)) if whole else (1., 1.)
        corners = [(x, h, min(12., max(-12., middle + slope * x)), u, v)
                   for h, v in ((high, 0.), (low, tall)) for x, u in ((a, 0.), (b, wide))]
        cards.append((2., a >= 0, key, corners, "beam"))
    for x in (max(first + .8, -edge - 1.5), min(last - .8, edge + 1.5)):
        depth = min(12., max(-12., middle + slope * x))
        corners = [(x + aside, h, depth, u, v) for h, v in ((low + .2, 0.), (-.4, 1.)) for aside, u in ((-.7, 0.), (.7, .2))]
        cards.append((1.5, x >= 0, key, corners, "post"))
    return cards


def _fronts(runs, floor, textures):
    """Lay the picture of every front out along the whole of it, at the size that it has in the source.

    runs holds a front's material, height and _repetition() for each sector, and
    floor where it begins. Returns the picture's U at both ends of each sector,
    then the metres it takes upward. A front ends with a whole picture. With
    less than three it may end after a half, and with less than one after a
    quarter. Writing is never cut.
    """
    n = len(runs)
    begins = [i for i in range(n) if runs[i] and not (runs[i - 1] and runs[i - 1][0] == runs[i][0])]
    if not begins and runs[0]:
        begins = [0]  # The same wall all around.
    result = [None] * n
    for first in begins:
        front = [first]
        while len(front) < n and runs[(front[-1] + 1) % n] and runs[(front[-1] + 1) % n][0] == runs[first][0]:
            front.append((front[-1] + 1) % n)
        across, up = (float(np.median([runs[i][2][j] for i in front])) for j in range(2))
        # A very small pattern becomes larger, or it would need more than the 256 steps of a coordinate.
        more = max(1., 8 / across / REPEATS, *((runs[i][1] - floor[i]) / up / REPEATS for i in front))
        count = 8 * len(front) / (across * more)
        step = 1 if count >= 3 or _readable(textures[runs[first][0]].name) else .5 if count >= .75 else .25
        count = min(REPEATS * len(front), max(step, round(count / step) * step))
        for j, i in enumerate(front):
            result[i] = count * j / len(front), count * (j + 1) / len(front), up * more
    return result


def _frontage(sectors, widths, highrise, textures=None):
    """Keep neighboring source facades connected at the reduced draw budget.

    With textures, a facade repeats its picture as in the source. Without them,
    or without a texture window, it shows the picture once in one or two sectors.
    """
    n = len(sectors)
    for side in (False, True):
        row = []
        for candidates in sectors:
            walls = [c for c in candidates if c[1] == side and c[4] == "building"
                     and (c[3][0][1] >= 19 if highrise else c[3][-1][1] < 12)]
            row.append(max(walls, key=lambda c: c[0] * (c[3][0][1] if highrise else 1), default=None))
        runs = []
        for i in range(n):
            # Bridge short gaps in the sampled walls. Distant towers span more sectors.
            reach = 4 if highrise else 2
            options = [(row[(i + o) % n], o) for o in range(-reach, reach + 1) if row[(i + o) % n]]
            if not options:
                runs.append(None)
                continue
            card, _ = max(options, key=lambda opt: opt[0][0] / (1 + abs(opt[1])) ** 2)
            score, _, key, coords, _ = card
            lateral = abs((coords[0][0] + coords[1][0]) / 2)
            runs.append((key, max(widths[i] * .0105, lateral), coords[0][1], score, _repetition(coords)))
        nearest = [next((c for c in cards if c[1] == side and c[4] == "facade"), None) if highrise else None
                   for cards in sectors]
        floor = [near[3][0][1] - 2 if near else -.8 for near in nearest]
        fronts = textures and _fronts([run and (run[0], run[2], run[4]) for run in runs], floor, textures)
        tile_phase = 0
        for i, run in enumerate(runs):
            if not run:
                continue
            key, lateral, height, score, (_, _, start) = run
            low, near = floor[i], nearest[i]
            if near and height <= low + 4:
                continue
            prev, after = runs[i - 1], runs[(i + 1) % n]
            if prev is None or prev[0] != key:
                tile_phase = 0
            if fronts:
                u0, u1, up = fronts[i]
                down = (height - low) / up
            else:
                # Two 8m spans share a tile to keep signs and window proportions readable.
                count, start, down = 2 if height > 14 else 1, 0., 1.
                u0 = (tile_phase % count) / count
                u1 = u0 + 1 / count
                tile_phase += 1
            # The far edge of a wall on the right is to the left on the screen.
            if side:
                u0, u1 = -u0, -u1
            turns = math.floor(min(u0, u1) + 1e-6)
            u0, u1 = u0 - turns, u1 - turns
            coords = []
            for h, v in ((height, start), (low, start + down)):
                for neighbor, z, u in ((prev, -4.45, u0), (after, 4.45, u1)):
                    edge = (neighbor[1] + lateral) * .5 if neighbor else lateral
                    if near:
                        edge = max(edge, abs(near[3][int(z > 0)][0]) + .5)
                    coords.append((edge if side else -edge, h, z, u, v))
            sectors[i].append((score + (.17 if highrise else .60), side, key, coords, "facade"))


def _select(sectors):
    """Keep both sides represented in the high-priority prefix used in the distance."""
    result = []
    for candidates in sectors:
        kept = []
        for side in (False, True):
            ranked = sorted((c for c in candidates if c[1] == side and c[4] != "building"),
                            key=lambda c: -c[0])
            coverage = set()
            for score, side, key, coords, kind in ranked:
                if kind == "tree":
                    centre = (kind, round((coords[0][0] + coords[-1][0]) / 30))
                else:
                    centre = tuple(round((coords[0][j] + coords[-1][j]) * .25) for j in range(3))
                if centre in coverage:
                    continue
                coverage.add(centre)
                kept.append((len(coverage), -score, key, coords))
                if len(coverage) >= QUADS:
                    break
        result.append(sorted(kept)[:QUADS])
    return result


def _merge_billboards(cards):
    """Rejoin vertically split sign rows before applying the sector draw limit."""
    result = []
    columns = {}
    for card in cards:
        score, side, key, points, kind = card
        if kind != "sign" or abs(points[0][0] - points[1][0]) < 2:
            result.append(card)
            continue
        column = (key, side, *(round(pt[i] * 5) for pt in points[:2] for i in (0, 2)))
        columns.setdefault(column, []).append(card)
    for column in columns.values():
        column.sort(key=lambda c: -c[3][0][1])
        score, side, key, points, kind = column[0]
        for weight, _, _, below, _ in column[1:]:
            if all(abs(a[1] - b[1]) < .10 and abs(a[3] - b[3]) < .02
                   and abs(a[4] - b[4]) < .02 for a, b in zip(points[2:], below[:2])):
                points = points[:2] + below[2:]
                score += weight
            else:
                result.append((score, side, key, points, kind))
                score, points = weight, below
        result.append((score, side, key, points, kind))
    return result


def _layered(sectors):
    """Cull hidden detail, then group priority pairs in near-to-far painter order."""
    result = []
    for sector in sectors:
        walls = {}
        for _, side, _, vertices, kind in sector:
            # Lower facade panels are opaque and span the sector. Upper tiers
            # and cutout materials cannot be used as occluders.
            if kind == "facade" and vertices[-1][1] < 0:
                walls[side] = max(abs(v[0]) for v in vertices), vertices[0][1]
        visible = []
        for card in sector:
            _, side, _, vertices, kind = card
            if kind == "building":
                continue
            top, base = vertices[0][1], vertices[-1][1]
            if kind != "facade":
                if side in walls:
                    edge, roof = walls[side]
                    if min(abs(v[0]) for v in vertices) > edge + 1.5 and top < roof:
                        continue
                # Far slivers collapse to a single scanline at driving speed.
                if top < 1.0 and max(abs(v[0]) for v in vertices) > 23:
                    continue
                if kind == "detail" and base > 1 and side not in walls:
                    continue
            visible.append(card)
        ranked = _select([_merge_billboards(visible)])[0][:10]
        # The guest draws a reversed prefix. Keep the best three visible at
        # long range, the next three in the middle, and four close up.
        def depth(card):
            pts = card[-1]
            return abs(pts[0][0] + pts[1][0]) + .5 * (pts[0][2] + pts[1][2])
        ordered = []
        for lo, hi in ((0, 3), (3, 6), (6, 10)):
            ordered.extend(sorted(ranked[lo:hi], key=depth))
        result.append(ordered)
    return result


def _architecture(sectors, widths, walls=None):
    # Only _frontage emits long, joined walls over both 4.45 m edges.
    # Lit and dark windows can belong to the same wall.
    walls = walls or {}
    # Keep genuine departures from street alignment at block boundaries.
    # Leave the three other groups (signs, trees and detail) untouched.
    blocks = [{} for _ in sectors]
    for i, cards in enumerate(sectors):
        for _, _, key, pts in cards:
            if pts[0][2] != -4.45 or pts[1][2] != 4.45 or pts[0][1] < 5:
                continue
            side = 1 if pts[0][0] > 0 else -1
            upper = pts[2][1] > 0
            edge = max(widths[i]*.01 + 1.65, abs(pts[0][0] + pts[1][0])*.5)
            blocks[i][side, upper] = (edge, pts[0][1], walls.get(key, key))
    result = []
    for i, cards in enumerate(sectors):
        row = []
        for rank, score, key, pts in cards:
            if pts[0][2] == -4.45 and pts[1][2] == 4.45 and pts[0][1] >= 5:
                side = 1 if pts[0][0] > 0 else -1
                upper = pts[2][1] > 0
                edge, roof, wall = blocks[i][side, upper]
                prev = blocks[i-1].get((side, upper))
                # A new block exposes its perpendicular wall and parapet.
                # Continuous runs use a common seam to prevent light leaks.
                turn = not prev or wall != prev[2] or abs(prev[0]-edge) > 2
                x0 = edge if turn else (prev[0]+edge)/2
                after = blocks[(i+1)%len(blocks)].get((side, upper))
                x1 = ((after[0]+edge)/2 if after and after[2]==wall
                      and abs(after[0]-edge)<=2 else edge)
                exposed = (turn or prev[1]+2 < roof)
                if upper:
                    base = blocks[i].get((side, False))
                    if base:
                        x0, x1 = max(x0,base[0]+2), max(x1,base[0]+2)
                # The blind side wall reaches into the block. Recess the
                # actual glass behind a projecting soffit at street level.
                back = (x0 + 5.5 if exposed else x0)
                if turn and prev and prev[0] > x0:
                    back = max(back, min(prev[0]+.5, x0+11.))
                setback = 0. if upper else .85 + .15*(wall%4)
                pts = [(side*x0, *pts[0][1:]), (side*x1, *pts[1][1:]),
                       (side*(x0+setback), *pts[2][1:]), (side*(x1+setback), *pts[3][1:])]
                # Side return and a stable finish ID occupy the otherwise
                # duplicate bottom Z words. Texture endpoints stay intact.
                pts[2] = (*pts[2][:2], -300.+(wall%8)*.01, *pts[2][3:])
                pts[3] = (*pts[3][:2], side*back, *pts[3][3:])
            row.append((rank,score,key,pts))
        result.append(row)
    return result


def _lit_material(tile):
    # Keep the windows' original edges. A warm shoulder on bright texels
    # and blue glass in shadow survive the shared 255-colour palette.
    rgba = np.array(tile)
    rgb = rgba[:,:,:3].astype(np.int32)
    hot = np.clip(rgb.max(axis=2,keepdims=True)-78,0,110)
    rgba[:,:,:3] = np.clip(rgb + hot*[18,15,11]//32 + [0,1,5],0,255)
    return Image.fromarray(rgba)


def _tile(texture, textures, size, curves, urban, wrap=(False, False)):
    """A picture at the size of its tile, in the colours of the night."""
    pic = texture.image()
    if texture.name == "ORG_PALMFRONDTOPBUSHIER":
        stem = next((t for t in textures.values() if t.name == "ORG_PALMTREEBARK"), None)
        if stem is not None:
            tree = Image.new("RGBA", (64, 128))
            tree.paste(stem.image().resize((4, 96)), (30, 32))
            tree.alpha_composite(pic.resize((64, 64)))
            pic = tree
    # The edges of a tile that repeats have to fit together.
    extra = [side // 8 if turn and not side % 8 else 0 for side, turn in zip(pic.size, wrap)]
    if any(extra):
        around = np.pad(np.asarray(pic.convert("RGBA")), ((extra[1],) * 2, (extra[0],) * 2, (0, 0)), mode="wrap")
        pic = Image.fromarray(around)
    border = [side // 8 if more else 0 for side, more in zip(size, extra)]
    tile = pic.resize([side + 2 * more for side, more in zip(size, border)], Image.Resampling.LANCZOS)
    tile = tile.filter(ImageFilter.UnsharpMask(radius=1, percent=110, threshold=3))
    tile = tile.crop((*border, border[0] + size[0], border[1] + size[1]))
    tile = ImageEnhance.Color(tile).enhance(1.35)
    # Keep bright windows and illuminated signs, cool the shadow tones.
    if not texture.name.startswith(("SGN_", "ANM_")):
        tile = tile.point(sum(curves, []) + list(range(256)))
    if urban and (isinstance(texture, _Lit) or any(word in texture.name for word in
                  ("SGN_", "ANM_", "OFFICE", "SHOP", "STORE", "WINDOW", "HTECH", "BKBUI"))):
        tile = _lit_material(tile)
    return tile


def _colours(indexed, most):
    """The palette of a picture as the PS1 has it. A zero would be transparent, so black is another word."""
    rgb = np.array(indexed.getpalette(), dtype=np.uint16).reshape(-1, 3)[:most] >> 3
    words = rgb[:, 0] | (rgb[:, 1] << 5) | (rgb[:, 2] << 10)
    return np.where(words, words, 0x8000)


def _pages(images):
    """Reduce every page to 255 colours of its own. Colour 0 is transparent."""
    pages, cluts = [], []
    for img in images:
        indexed = img.convert("RGB").quantize(colors=255, dither=Image.Dither.NONE)
        data = np.asarray(indexed) + 1
        data[np.asarray(img)[:, :, 3] < 64] = 0
        pages.append(data.tobytes())
        words = _colours(indexed, 255)
        palette = np.zeros(256, dtype="<u2")
        palette[1:1 + len(words)] = words
        cluts.append(palette.tobytes())
    return pages, cluts


def _own(tile, colours):
    """Reduce a picture to a palette of its own. Returns the numbers of its colours and the palette.

    A picture with transparent parts has the colour 0 for them.
    """
    rgba = np.asarray(tile)
    solid = rgba[:, :, 3] >= 64
    clear = int(not solid.all())
    numbers, palette = np.zeros(solid.shape, np.uint8), np.zeros(colours, "<u2")
    if solid.any():
        indexed = Image.fromarray(rgba[solid][None, :, :3]).quantize(
            colors=colours - clear, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE, kmeans=1)
        numbers[solid] = np.asarray(indexed)[0] + clear
        words = _colours(indexed, colours - clear)
        palette[clear:clear + len(words)] = words
    return numbers, palette


def _noise(picture):
    """How far 16 colours are from the picture, as _losses counts it. With 256 of its own the difference is small."""
    small = picture.reduce(2)
    numbers, palette = _own(small, 16)
    rgba = np.asarray(small)
    off = np.dstack([palette[numbers] >> shift & 31 for shift in (0, 5, 10)]).astype(int) - (rgba[:, :, :3] >> 3)
    return 8 * np.abs(off[rgba[:, :, 3] >= 64]).sum() / rgba.size


def _curves(tint):
    return [[round(v * (level + (1.0 - level) * (v / 255) ** 2)) for v in range(256)] for level in tint]


# From how many sectors away to look, the metres that each of these views stands for and the panels drawn there.
LOOKS = (1, 8, 10), (2, 8, 10), (3, 8, 10), (4, 12, 10), (6, 16, 6), (8, 20, 6), (11, 24, 3)


def _views(sectors, road=None):
    """What a driver sees of every material on the way along the road.

    road is its route, forward vectors and heights. A made-up street without
    them is straight and level. Returns three arrays for each material, with a
    value for every view of a panel: the visible area, weighted by the way, and
    the pixels of the screen that one repetition covers along U and along V.
    """
    cards = [(i, rank, key, points[:3]) for i, sector in enumerate(sectors)
             for rank, (_, _, key, points) in enumerate(sector)]
    sector, rank, key = (np.array([card[j] for card in cards]) for j in range(3))
    corners = np.array([card[3] for card in cards], dtype=float).transpose(1, 2, 0)
    route, forward, heights = (np.asarray(part) for part in road or (
        np.arange(len(sectors)) * 8 + 0j, np.ones(len(sectors)) + 0j, np.zeros(len(sectors))))
    (_, top, _, u0, v0), (_, _, _, u1, v1), (_, base, _, u2, v2) = corners
    # A picture that lies on its side has its V along the street.
    upright = np.abs(u1 - u0) >= np.abs(v1 - v0)
    turns_across = np.maximum(np.where(upright, np.abs(u1 - u0), np.abs(v1 - v0)), .02)
    turns_up = np.maximum(np.where(upright, np.abs(v2 - v0), np.abs(u2 - u0)), .02)
    seen = []
    for ahead, way, drawn in LOOKS:
        eye = (sector - ahead) % len(sectors)
        there = (route[sector] - route[eye]) * forward[eye].conjugate()
        turn = forward[sector] * forward[eye].conjugate()
        a, b = (there + turn * (z - 1j * x) for x, _, z, _, _ in corners[:2])
        # The lens has 400 pixels and stands 2.6 m above the road. See downtown.h.
        near, far = np.maximum(a.real, 2.75), np.maximum(b.real, 2.75)
        left, right = 320 - 400 * a.imag / near, 320 - 400 * b.imag / far
        scale = 400 / np.sqrt(near * far)
        rise = heights[sector] - heights[eye] - 2.6
        roof, floor = 207 - scale * (top + rise), 207 - scale * (base + rise)
        shown = (np.clip(np.maximum(left, right), 0, 640) - np.clip(np.minimum(left, right), 0, 640)) * (
            np.clip(floor, 0, 480) - np.clip(roof, 0, 480))
        # A route that ends has nothing before its start.
        shown[(rank >= drawn) | (np.maximum(a.real, b.real) < 2.4) | (np.abs(there) > 10 * ahead)] = 0
        # Corners further out move in, and the picture between them with them.
        wide = np.abs(np.clip(right, -185, 830) - np.clip(left, -185, 830)) / turns_across
        tall = (floor - roof) / turns_up
        seen.append((shown * way, np.where(upright, wide, tall), np.where(upright, tall, wide)))
    seen = np.concatenate(seen, axis=1)
    key = np.tile(key, len(LOOKS))
    return {int(k): seen[:, (key == k) & (seen[0] > 0)] for k in np.unique(key)}


def _losses(sectors, textures, sample, road=None):
    """What a driver misses of every material in each of the shapes.

    What counts is how far a tile is from its picture, in detail and in colour,
    and how large its texels are on the screen. sample() returns a picture at
    128 x 128. A tile never has more texels than the screen shows of it, and at
    most 256 of them fit on a panel.
    """
    most = defaultdict(lambda: [1., 1.])
    for sector in sectors:
        for _, _, key, points in sector:
            for j in range(2):
                most[key][j] = max(most[key][j], *(point[3 + j] for point in points))
    views = _views(sectors, road)
    sides, steps = np.array(SIDES), np.arange(len(SIDES))
    losses = {}
    for key, limits in most.items():
        picture = sample(key)
        rgba = np.asarray(picture, dtype=np.float32)
        rgba = np.concatenate([rgba[:, :, :3] * (rgba[:, :, 3:] / 255), rgba[:, :, 3:] / 2], axis=2)
        table = np.empty((len(SIDES),) * 2)
        for i, w in enumerate(SIDES):
            for j, h in enumerate(SIDES):
                blocks = rgba.reshape(h, 128 // h, w, 128 // w, 4)
                table[i, j] = np.abs(blocks - blocks.mean(axis=(1, 3), keepdims=True)).mean()
        area, along, down = views[key]
        i, j = (np.minimum(np.searchsorted(sides, side)[:, None], steps).clip(max=len(SIDES) - 1) for side in (along, down))
        texel = np.maximum(1, along[:, None] / sides)[:, :, None] + np.maximum(1, down[:, None] / sides)[:, None]
        totals = {}
        for colours, errors in ((16, np.hypot(table, _noise(picture))), (256, table)):
            total = (area[:, None, None] * texel * errors[i[:, :, None], j[:, None]]).sum(axis=0)
            if _readable(textures[key].name):
                total *= 2
            total[sides * limits[0] > 256.5] = np.inf
            total[:, sides * limits[1] > 256.5] = np.inf
            totals[colours] = total
        losses[key] = [totals[shape.colours][SIDES.index(shape.width), SIDES.index(shape.height)] for shape in SHAPES]
    return losses


def _stays(sectors):
    """Where the car is while a picture has to be in memory: for each of them a flag per sector."""
    stays = defaultdict(lambda: np.zeros(len(sectors), bool))
    for i, sector in enumerate(sectors):
        for rank, (_, _, key, _) in enumerate(sector[:DRAWN[0][0]]):
            ahead = max(far for panels, far in DRAWN if rank < panels)
            stays[key][np.arange(i - ahead - EARLY, i + LATE + 1) % len(sectors)] = True
    return dict(stays)


def _shapes(losses, stays, room, store):
    """Share the memory out among the pictures: each step goes where it helps the driver most.

    A picture has one shape on the whole course. The store holds all of them,
    and the areas those of any one place. Room and store count cells. The room
    can be another one at each place.
    """
    small = [shape for shape in SHAPES if shape.w * shape.h == 1]
    # A picture that repeats often has no shape of 64 texels.
    shapes = {key: next((shape for shape in small if losses[key][SHAPES.index(shape)] < math.inf), small[0]) for key in stays}
    load = np.sum(list(stays.values()), axis=0)
    left = store - len(shapes)
    # Beside the small palettes there is room for so many large ones, at most two in a row.
    large = min(2 * ROWS, (len(COLUMNS) * ROWS - len(shapes)) // 15) - sum(shape.colours == 256 for shape in shapes.values())
    require(min(left, large) >= 0 and np.all(load <= room), "too many roadside materials")

    def step(key):
        """The next shape of a picture: of all that still fit, the one that helps most for its bytes."""
        old = shapes[key]
        free, now = min(left, (room - load)[stays[key]].min()), losses[key][SHAPES.index(old)]
        steps = [(0, key, old)]
        for loss, new in zip(losses[key], SHAPES):
            cells, colours = new.w * new.h - old.w * old.h, new.colours - old.colours
            if loss < now and cells <= free and colours <= 256 * large:
                steps.append(((loss - now) / max(1, cells * CELL**2 + 2 * colours), key, new))
        return min(steps)

    heap = [step(key) for key in shapes]
    heapq.heapify(heap)
    while heap:
        best = heapq.heappop(heap)
        _, key, new = best
        old = shapes[key]
        if new == old:
            continue
        # In the meantime others may have taken the room.
        if step(key) == best:
            cells = new.w * new.h - old.w * old.h
            shapes[key] = new
            left -= cells
            load[stays[key]] += cells
            large -= (new.colours - old.colours) // 240
        heapq.heappush(heap, step(key))
    return shapes


def _palettes(shapes):
    """The place of each picture's palette, as the PS1 counts them: 64 in a row of its memory."""
    large, small = (sorted(key for key in shapes if shapes[key].colours == colours) for colours in (256, 16))
    places = {key: 64 * (TOP + i // 2) + 16 * (i % 2) for i, key in enumerate(large)}
    taken = {place + i for place in places.values() for i in range(16)}
    free = (64 * row + x for row in range(TOP, TOP + ROWS) for x in COLUMNS if 64 * row + x not in taken)
    places.update(zip(small, free))
    require(len(places) == len(shapes) and len(large) <= 2 * ROWS, "too many palettes")
    return places


def _stretches(stay):
    """The runs of sectors with a flag. The road is a loop."""
    if stay.all():
        return [np.arange(len(stay))]
    return [(start + np.arange(np.argmin(np.roll(stay, -start)))) % len(stay)
            for start in np.flatnonzero(stay & ~np.roll(stay, 1))]


def _places(shapes, stays):
    """Give each picture a place for every stretch of the road that needs it.

    A texture window needs a tile at a multiple of its own size. Returns the
    first cell of each picture for every sector. If there is not enough room for
    all, it also returns the first stretch where one is missing.
    """
    # The cells of an area quarter by quarter. That keeps large places whole.
    order = np.zeros((1, 1), int)
    while len(order) < GRID:
        order = np.block([[order, order + order.size], [order + 2 * order.size, order + 3 * order.size]])
    order = np.stack([order + area * order.size for area in range(3)])
    count = len(next(iter(stays.values())))
    taken = np.zeros((3, GRID, GRID, count), bool)
    places = {key: np.full(count, -1) for key in shapes}

    def first(item):
        """Large pictures need a place first, and of the same size those that come first."""
        key, stretch = item
        return *sorted((-shapes[key].w, -shapes[key].h)), int(stretch[0]), key
    for key, stretch in sorted(((key, stretch) for key in shapes for stretch in _stretches(stays[key])), key=first):
        w, h = shapes[key][:2]
        blocks = taken[..., stretch].any(axis=3).reshape(3, GRID // h, h, GRID // w, w).any(axis=(2, 4))
        if blocks.all():
            return places, stretch
        area, y, x = np.unravel_index(np.where(blocks, order.size, order[:, ::h, ::w]).argmin(), blocks.shape)
        taken[area, y * h:(y + 1) * h, x * w:(x + 1) * w, stretch] = True
        places[key][stretch] = (area * GRID + y * h) * GRID + x * w
    return places, None


def _corner(spot):
    """The number of a cell in the memory of the GPU. It has two of the areas side by side and the third below."""
    area, y, x = spot // GRID**2, spot // GRID % GRID, spot % GRID
    return (area // 2 * GRID + y) * 2 * GRID + area % 2 * GRID + x


def _location(shape, spot, palette):
    """How the GPU finds a picture: palette and texture page in one word, the first texel and the last one inside it."""
    corner = _corner(spot)
    x, y = corner % (2 * GRID) * 16 + 768, corner // (2 * GRID) * CELL
    # A page is 256 texels wide, which are 64 halfwords with 16 colours. The PS1 lets a page begin at any 64 halfwords.
    wide = 64 if shape.colours == 16 else 128
    page = x // wide * wide // 64 | y // 256 << 4 | (shape.colours == 256) << 7
    return palette << 16 | page, x % wide * 256 // wide, y % 256, shape.width - 1, shape.height - 1


def _loaded(sectors, textures, road=None):
    """Plan the pictures that the street program loads on the way.

    Returns three areas as the first sector needs them, the rows with all
    palettes, the places of the pictures in each sector, and the store.
    """
    curves = _curves((.58, .68, .87))
    losses = _losses(sectors, textures, lambda key: _tile(textures[key], textures, (128, 128), curves, True), road)
    stays = _stays(sectors)
    # The start counts as one more place.
    close = {key for sector in sectors[:CLOSE] for _, _, key, _ in sector[:DRAWN[0][0]]}
    needs = {key: np.append(stay, key in close) for key, stay in stays.items()}
    plan = struct.Struct(f"<{DRAWN[0][0]}I")
    store = (STORE - plan.size * len(sectors)) // CELL**2 - 1  # One cell is the header.
    room = np.append(np.full(len(sectors), 3 * GRID**2), BURST)
    while True:
        shapes = _shapes(losses, needs, room, store)
        places, tight = _places(shapes, stays)
        if tight is None:
            break
        # Some pieces between the pictures stay empty. There has to be less where one did not fit.
        load = sum(stays[key] * shape.w * shape.h for key, shape in shapes.items())
        room[tight] = np.minimum(room[tight], load[tight].max()) - 4
    palettes = _palettes(shapes)

    wraps = defaultdict(lambda: [False, False])
    for sector in sectors:
        for _, _, key, points in sector:
            for j in range(2):
                wraps[key][j] |= max(point[3 + j] for point in points) > 1.001
    first, cells, below = {}, [], np.zeros((ROWS, 640), "<u2")
    for key, shape in sorted(shapes.items()):
        tile = _tile(textures[key], textures, (shape.width, shape.height), curves, True, wraps[key])
        numbers, colours = _own(tile, shape.colours)
        if shape.colours == 16:
            numbers = numbers[:, ::2] | numbers[:, 1::2] << 4
        first[key] = 1 + len(cells)
        cells.extend(numbers.reshape(shape.h, CELL, shape.w, CELL).swapaxes(1, 2).reshape(-1, CELL, CELL))
        row, column = divmod(palettes[key], 64)
        below[row - TOP, 16 * column:16 * column + shape.colours] = colours
    cells = np.stack(cells)

    locations, plans = [], []
    for i, sector in enumerate(sectors):
        locations.append({})
        words = []
        for _, _, key, _ in sector[:DRAWN[0][0]]:
            shape, spot = shapes[key], int(places[key][i])
            words.append(first[key] | _corner(spot) << 10 | shape.w << 18 | shape.h << 21)
            locations[i][key] = _location(shape, spot, palettes[key])
        plans.append(plan.pack(*words, *[0] * (DRAWN[0][0] - len(words))))
    have, pages = np.zeros(4 * GRID**2, int), np.zeros((3 * GRID**2, CELL, CELL), np.uint8)
    for key, shape in shapes.items():
        if places[key][0] >= 0:
            spots = (places[key][0] + np.arange(shape.h)[:, None] * GRID + np.arange(shape.w)).ravel()
            have[_corner(spots)] = first[key] + np.arange(shape.w * shape.h)
            pages[spots] = cells[have[_corner(spots)] - 1]
    pages = pages.reshape(3, GRID, GRID, CELL, CELL).swapaxes(2, 3).reshape(3, -1)
    header = HEADER.pack((1 + len(cells)) * CELL**2, 0, *have)
    return [page.tobytes() for page in pages], below.tobytes(), locations, b"".join(
        [header.ljust(CELL**2, b"\0"), cells.tobytes(), *plans])


def _atlas(sectors, textures, ta=False):
    frequency = Counter()
    for sector in sectors:
        for rank, score, key, _ in sector:
            name = textures[key].name
            detail = 2.5 if name.startswith(("SGN_", "ANM_")) else 1.
            if any(word in name for word in ("CONCRET", "WALL", "ROOF", "STWL", "SHINGLE")):
                detail *= .32
            frequency[key] += detail * (1 - score) / rank
    # Billboards are readable across several sectors. Preserve their lettering
    # in the large tiles when the circuit has room for another row of them.
    extra = min(3, max(0, (372 - len(frequency)) // 60)) if ta else 0
    if ta:
        for key in frequency:
            if textures[key].name.startswith("SGN_ADV_"):
                frequency[key] += 100
    # Base layout per page is four 64px, twenty-four 32px and ninety-six
    # 16px tiles. Each optional row trades 64 small tiles for four large ones.
    locations = {}
    order = iter(k for k, _ in frequency.most_common())
    images = [Image.new("RGBA", (256, 256)) for _ in range(3)]
    curves = _curves((.58, .68, .87) if ta else (.47, .59, .85))
    for size, top, end in ((64, 0, 64), (32, 64, 160), (16, 160, 256)):
        for page, img in enumerate(images):
            begin = top + (64 if page < extra and size != 64 else 0)
            limit = end + (64 if page < extra and size != 16 else 0)
            for y in range(begin, limit, size):
                for x in range(0, 256, size):
                    key = next(order, None)
                    if key is None:
                        break
                    img.paste(_tile(textures[key], textures, (size, size), curves, False), (x, y))
                    locations[key] = page, x, y, size - 1
    return (*_pages(images), locations)


def describe(result, at, count, looks):
    """Write what the street program wants to know about the panels of the sector at this place."""
    require(count <= DRAWN[0][0], "too many panels")
    boards = 0
    for i in range(count):
        _, *corners = QUAD.unpack_from(result, at + 4 + i * QUAD.size)
        boards |= (abs(corners[0] - corners[5]) > abs(corners[2] - corners[7])) << i
    for place in LOOKS_AT, OWN_AT:
        struct.pack_into(f"<{count}I", result, at + place, *looks)
    struct.pack_into("<I", result, at + BOARDS_AT, boards)


def _pack(sectors, locations):
    """Write the sectors as the street program reads them.

    The first word of a panel is the texture window command of the PS1 GPU. A
    picture that goes over its panel once needs no window. Behind the panels
    follow the words that say where their pictures are. The old boards take only
    the number of a page. The pictures can have other places in every sector.
    """
    result = bytearray(len(sectors) * STRIDE)
    for i, sector in enumerate(sectors):
        count, looks = 0, []
        here = locations[i] if isinstance(locations, list) else locations
        for _, _, key, vertices in sector:
            if key not in here:
                continue
            word, x, y, *edges = here[key]
            if len(edges) == 2:
                looks.append(word)
                word = 0xe2000000
            spots = [(x, edges[0]), (y, edges[-1])]
            for j, (corner, edge) in enumerate(spots):
                if len(edges) == 2 and max(vertex[3 + j] for vertex in vertices) > 1.001:
                    word |= (32 - (edge + 1) // 8) << 5 * j | corner // 8 << 10 + 5 * j
                    spots[j] = 0, edge + 1
            coords = []
            for dx, dy, dz, *place in vertices:
                coords.extend((round(100 * dx), round(100 * dy), round(100 * dz),
                               *(min(255, corner + round(edge * at)) for at, (corner, edge) in zip(place, spots))))
            QUAD.pack_into(result, STRIDE * i + 4 + count * QUAD.size, word, *coords)
            count += 1
        struct.pack_into("<I", result, STRIDE * i, count)
        if looks:
            describe(result, STRIDE * i, count, looks)
    return bytes(result)


def bake(data, track=1001, *, ta=False, urban=False):
    """Return three texture pages, their palettes, the sector records and the store of an urban course.

    The older boards have one palette of 256 colours for each page. On an urban
    course each picture has its own, and all of them come in one piece.
    """
    require(type(track) is int and track in COURSES, "unknown course")
    root = Path(data).resolve(strict=True)
    path = (root / f"Tracks/TRACKB{source(track)[0]}.lzc").resolve(strict=True)
    require(path.is_relative_to(root) and path.is_file(), "invalid route path")
    with path.open("rb") as stream:
        raw = unpack(stream.read(MAX_BYTES + 1))
    route, forward, heights, widths = survey(raw, track, {})
    route, forward = np.array(route), np.array(forward)
    require(len(route) * STRIDE <= 1024 * 1024, "city exceeds Saturn low work RAM")
    # The first file has the scenery. A second one has more materials.
    textures = TextureIndex(root, world(source(track)[0])).by_hash
    require(textures, "missing track texture pack")
    raw = next(iter(textures.values())).raw
    if urban:
        require(ta, "urban geometry requires the TA path")
        textures = _materials(textures)
    scene = _world(raw, route, textures)
    candidates = _route_cards(route, forward, heights, widths, _panels(*scene), textures, urban)
    sectors = _layered(candidates) if ta else _select(candidates)
    require(any(sectors), "no roadside panels on route")
    if urban:
        lit = {key: texture.wall.key for key, texture in textures.items() if isinstance(texture, _Lit)}
        sectors = _architecture(sectors, widths, lit)
    if urban:
        pages, palettes, locations, store = _loaded(sectors, textures, (route, forward, heights))
    else:
        pages, palettes, locations = _atlas(sectors, textures, ta=ta)
        store = b""
    return pages, palettes, _pack(sectors, locations), store
