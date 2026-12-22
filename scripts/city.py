# SPDX-License-Identifier: Apache-2.0
"""Reduce PC static scenery to textured PS1 strips in each route sector.

Layout reference: Michael Malura's re-nfsu (Apache-2.0). Adapted for bounded
Python parsing, offline route sampling, texture atlases and PS1 quad packing.
"""
from collections import Counter
import math
from pathlib import Path
import struct

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

if __package__:
    from .convert import (COURSES, MAX_BYTES, SPRINTS, aligned, along, centreline, chunks, course_line, drag_centreline,
                          ground_and_walls, require, source, tangents, unpack)
    from .textures import TextureIndex
else:
    from convert import (COURSES, MAX_BYTES, SPRINTS, aligned, along, centreline, chunks, course_line, drag_centreline,
                         ground_and_walls, require, source, tangents, unpack)
    from textures import TextureIndex


STREAM = "Tracks/STREAML1RA.BUN"
QUADS = 16
QUAD = struct.Struct("<I" + "hhhBB" * 4)
STRIDE = 4 + QUADS * QUAD.size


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


def _mesh(raw, p, q, textures):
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


def _world(raw, route, textures):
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
            cache[best] = _mesh(raw, p, q, textures)
        if cache[best] is None:
            continue
        vertices, indices, materials = cache[best]
        total += len(indices)
        require(total <= 2000000, "scenery triangle budget exceeded")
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


def _spans(a, b, count):
    """Split at whole UV repetitions and along long walls. Preserve cropped UVs."""
    lo, hi = sorted((a, b))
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


def _route_cards(route, forward, altitude, widths, panels, textures):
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
            xs = list(_spans(float(uv0[row, int(swap)]), float(uv1[row, int(swap)]),
                             int(np.ceil(abs(b - a) / 10))))
            ys = list(_spans(float(uv0[row, 1 - swap]), float(uv1[row, 1 - swap]), 1))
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
                        if any(t in material for t in ("OFFICE", "HTECH", "STORE", "SHOP", "WIN", "BKBUI")):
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
    sectors = [_overhead(cards, width * .01) for cards, width in zip(sectors, widths, strict=True)]
    _frontage(sectors, widths, False)
    _frontage(sectors, widths, True)
    return sectors


def _overhead(cards, edge):
    """Keep what hangs over a street only where it reaches from one side to the other.

    The guest draws upright cards. Of a bridge or a viaduct along the street
    they show loose slabs without a deck or a pillar. One beam in two halves
    stands for whatever crosses, on a post at either side of the street.
    """
    hanging = [card for card in cards if card[4] == "detail" and card[3][-1][1] > 2]
    if not hanging:
        return cards
    cards = [card for card in cards if card not in hanging]
    spans = sorted((*sorted((points[0][0], points[1][0])), points[-1][1], points[0][1], points, key, score)
                   for score, _, key, points, _ in hanging if points[-1][1] >= 4.4)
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
    widest = max(run, key=lambda span: (span[1] - span[0]) * (span[3] - span[2]))
    left, right, low, high, points, key, _ = widest
    first, last = max(run[0][0], -40.), min(reach, 40.)
    # The beam keeps the slant of its widest piece.
    slope = (points[1][2] - points[0][2]) / (points[1][0] - points[0][0]) if right - left > 1 else 0.
    middle = (points[0][2] + points[1][2]) / 2 - slope * (left + right) / 2
    for a, b in ((first, 0.), (0., last)):
        corners = [(x, h, min(12., max(-12., middle + slope * x)), u, v)
                   for h, v in ((high, 0.), (low, 1.)) for x, u in ((a, 0.), (b, 1.))]
        cards.append((2., a >= 0, key, corners, "beam"))
    for x in (max(first + .8, -edge - 1.5), min(last - .8, edge + 1.5)):
        depth = min(12., max(-12., middle + slope * x))
        corners = [(x + aside, h, depth, u, v) for h, v in ((low + .2, 0.), (-.4, 1.)) for aside, u in ((-.7, 0.), (.7, .2))]
        cards.append((1.5, x >= 0, key, corners, "post"))
    return cards


def _frontage(sectors, widths, highrise):
    """Keep neighboring source facades connected at the reduced draw budget."""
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
            runs.append((key, max(widths[i] * .0105, lateral), coords[0][1], score))
        tile_phase = 0
        for i, run in enumerate(runs):
            if not run:
                continue
            key, lateral, height, score = run
            low = -.8
            near = next((c for c in sectors[i] if c[1] == side and c[4] == "facade"), None)
            if highrise and near:
                low = near[3][0][1] - 2
                if height <= low + 4:
                    continue
            prev, after = runs[i - 1], runs[(i + 1) % n]
            if prev is None or prev[0] != key:
                tile_phase = 0
            # Two 8m spans share a tile to keep signs and window proportions readable.
            count = 2 if height > 14 else 1
            u0 = (tile_phase % count) / count
            u1 = u0 + 1 / count
            # The far edge of a wall on the right is to the left on the screen.
            if side:
                u0, u1 = 1 - u0, 1 - u1
            tile_phase += 1
            coords = []
            for h, v in ((height, 0.), (low, 1.)):
                for neighbor, z, u in ((prev, -4.45, u0), (after, 4.45, u1)):
                    edge = (neighbor[1] + lateral) * .5 if neighbor else lateral
                    if highrise and near:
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


def _architecture(sectors, widths):
    # Only _frontage emits long, joined walls over both 4.45 m edges.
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
            blocks[i][side, upper] = (edge, pts[0][1], key)
    result = []
    for i, cards in enumerate(sectors):
        row = []
        for rank, score, key, pts in cards:
            if pts[0][2] == -4.45 and pts[1][2] == 4.45 and pts[0][1] >= 5:
                side = 1 if pts[0][0] > 0 else -1
                upper = pts[2][1] > 0
                edge, roof, _ = blocks[i][side, upper]
                prev = blocks[i-1].get((side, upper))
                # A new block exposes its perpendicular wall and parapet.
                # Continuous runs use a common seam to prevent light leaks.
                turn = not prev or key != prev[2] or abs(prev[0]-edge) > 2
                x0 = edge if turn else (prev[0]+edge)/2
                after = blocks[(i+1)%len(blocks)].get((side, upper))
                x1 = ((after[0]+edge)/2 if after and after[2]==key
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
                setback = 0. if upper else .85 + .15*(key%4)
                pts = [(side*x0, *pts[0][1:]), (side*x1, *pts[1][1:]),
                       (side*(x0+setback), *pts[2][1:]), (side*(x1+setback), *pts[3][1:])]
                # Side return and a stable finish ID occupy the otherwise
                # duplicate bottom Z words. Texture endpoints stay intact.
                pts[2] = (*pts[2][:2], -300.+(key%8)*.01, *pts[2][3:])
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


def _atlas(sectors, textures, ta=False, urban=False):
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
    pages, cluts = [], []
    order = iter(k for k, _ in frequency.most_common())
    images = [Image.new("RGBA", (256, 256)) for _ in range(3)]
    tint = (.58, .68, .87) if ta else (.47, .59, .85)
    curves = [[round(v * (level + (1.0 - level) * (v / 255) ** 2)) for v in range(256)]
              for level in tint]
    for size, top, end in ((64, 0, 64), (32, 64, 160), (16, 160, 256)):
        for page, img in enumerate(images):
            begin = top + (64 if page < extra and size != 64 else 0)
            limit = end + (64 if page < extra and size != 16 else 0)
            for y in range(begin, limit, size):
                for x in range(0, 256, size):
                    key = next(order, None)
                    if key is None:
                        break
                    pic = textures[key].image()
                    if textures[key].name == "ORG_PALMFRONDTOPBUSHIER":
                        stem = next((t for t in textures.values() if t.name == "ORG_PALMTREEBARK"), None)
                        if stem is not None:
                            tree = Image.new("RGBA", (64, 128))
                            tree.paste(stem.image().resize((4, 96)), (30, 32))
                            tree.alpha_composite(pic.resize((64, 64)))
                            pic = tree
                    tile = pic.resize((size, size), Image.Resampling.LANCZOS)
                    tile = tile.filter(ImageFilter.UnsharpMask(radius=1, percent=110, threshold=3))
                    tile = ImageEnhance.Color(tile).enhance(1.35)
                    # Keep bright windows and illuminated signs, cool the shadow tones.
                    if not textures[key].name.startswith(("SGN_", "ANM_")):
                        tile = tile.point(sum(curves, []) + list(range(256)))
                    if urban and any(word in textures[key].name for word in
                                     ("SGN_", "ANM_", "OFFICE", "SHOP", "STORE", "WINDOW", "HTECH", "BKBUI")):
                        tile = _lit_material(tile)
                    img.paste(tile, (x, y))
                    locations[key] = page, x, y, size - 1
    for img in images:
        indexed = img.convert("RGB").quantize(colors=255, dither=Image.Dither.NONE)
        data = np.asarray(indexed) + 1
        data[np.asarray(img)[:, :, 3] < 64] = 0
        pages.append(data.tobytes())
        rgb = np.array(indexed.getpalette(), dtype=np.uint16).reshape(-1, 3)[:255] >> 3
        colors = rgb[:, 0] | (rgb[:, 1] << 5) | (rgb[:, 2] << 10)
        palette = np.zeros(256, dtype="<u2")
        palette[1:1 + len(rgb)] = np.where(colors, colors, 0x8000)
        cluts.append(palette.tobytes())
    return pages, cluts, locations


def _pack(sectors, locations):
    result = bytearray(len(sectors) * STRIDE)
    for i, sector in enumerate(sectors):
        count = 0
        for _, _, key, vertices in sector:
            if key not in locations:
                continue
            page, x, y, side = locations[key]
            coords = []
            for dx, dy, dz, u, v in vertices:
                coords.extend((round(100 * dx), round(100 * dy), round(100 * dz),
                               x + round(side * u), y + round(side * v)))
            QUAD.pack_into(result, STRIDE * i + 4 + count * QUAD.size, page, *coords)
            count += 1
        struct.pack_into("<I", result, STRIDE * i, count)
    return bytes(result)


def bake(data, track=1001, *, ta=False, urban=False):
    """Return three 8bpp pages, three 256-color CLUTs and sector records."""
    require(type(track) is int and track in COURSES + (1201, 1302), "unknown course")
    root = Path(data).resolve(strict=True)
    path = (root / f"Tracks/TRACKB{source(track)[0]}.lzc").resolve(strict=True)
    require(path.is_relative_to(root) and path.is_file(), "invalid route path")
    with path.open("rb") as stream:
        raw = unpack(stream.read(MAX_BYTES + 1))
    meta = {}
    route = np.array(drag_centreline(raw, meta) if track == 1201 else centreline(raw, meta) if track == 1302 else
                     course_line(raw, track, meta))
    require(len(route) * STRIDE <= 1024 * 1024, "city exceeds Saturn low work RAM")
    if source(track)[0] in SPRINTS:
        forward = np.array(tangents(route, meta["seam"]))
    else:
        forward = np.gradient(route) if track == 1201 else np.roll(route, -1) - np.roll(route, 1)
        require(np.all(np.abs(forward) > .001), "degenerate route tangent")
        forward /= np.abs(forward)
    heights, widths = along(lambda p, d: ground_and_walls(raw, p, d, meta), route, forward, meta.get("seam"))
    if track == 1201:
        widths = [700] * len(route)  # Four 3.5 m lanes. Barriers are separate hazards.
    # Scenery instances live in RB, with additional materials in its satellite.
    streams = ["Tracks/STREAML1RB.BUN", f"Tracks/STREAML1RB_{track}.BUN"] if track in (1201, 1302) else [STREAM]
    textures = TextureIndex(root, streams).by_hash
    require(textures, "missing track texture pack")
    world = _world(next(iter(textures.values())).raw, route, textures)
    candidates = _route_cards(route, forward, heights, widths, _panels(*world), textures)
    sectors = _layered(candidates) if ta else _select(candidates)
    require(any(sectors), "no roadside panels on route")
    if urban:
        require(ta, "urban geometry requires the TA path")
        sectors = _architecture(sectors, widths)
    pages, cluts, locations = _atlas(sectors, textures, ta=ta, urban=urban)
    return pages, cluts, _pack(sectors, locations)
