"""Build a private, bounded road and car header for the guest.

Format reference: Michael Malura's re-nfsu (Apache-2.0), see docs/conversion.md.
Changed for NSFU-BH: Python readers, quantization and chase-view mesh reduction.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import tempfile
from bisect import bisect_right
from collections import defaultdict
from functools import lru_cache

if __package__:
    from .markers import project, race_gates, sprint_gates
else:
    from markers import project, race_gates, sprint_gates

MAX_BYTES = 128 * 1024 * 1024
CARS = ("240SX 350Z CELICA CIVIC ECLIPSE FOCUS GOLF IMPREZA INTEGRA LANCER MIATA "
        "NEON PEUGOT RSX RX7 S2000 SENTRA SKYLINE SUPRA TIBURON").split()
TRACKS = tuple(range(1001, 1009))
SPRINTS = tuple(range(1102, 1110))
DRAGS = (1201, 1202, 1206, 1207, 1210, 1214)
DRIFTS = tuple(range(1301, 1309))
BACKWARD = 1000  # Course 2001 is track 1001 in the other direction.
COURSES = (*(track+way for way in (0, BACKWARD) for track in TRACKS+SPRINTS+DRAGS), *DRIFTS)
REGIONS = {**dict.fromkeys((1201, 1206, 1210, 1214, *DRIFTS[:4]), "L1RB"), 1207: "L1RE",
           **dict.fromkeys((1202, *DRIFTS[4:]), "L1RC")}  # The other parts of the city.
VIEW = 18  # Sectors that a driver sees beyond a line: 17 ahead, 16 in the mirror.
STEEP = 55  # Centimetres in the 8 m of a sector. Only the ramp of a jump is steeper on the board.


def require(valid, message):
    if not valid:
        raise ValueError(message)


def unpack(raw):
    """Decode one JDLZ file. A non-compressed BUN/BIN passes through unchanged."""
    require(0 < len(raw) <= MAX_BYTES, "invalid input file size")
    if not raw.startswith(b"JDLZ"):
        return raw
    require(len(raw) >= 16, "truncated JDLZ header")
    size, packed = struct.unpack_from("<II", raw, 8)
    require(0 < size <= MAX_BYTES and 16 <= packed <= len(raw), "invalid JDLZ lengths")
    stream = iter(memoryview(raw)[16:packed])
    output = bytearray()
    kind = form = 1
    try:
        while len(output) < size:
            if kind == 1:
                kind = next(stream) | 256
            if form == 1:
                form = next(stream) | 256
            if kind & 1:
                a, b = next(stream), next(stream)
                if form & 1:
                    distance = (a & 15) + 1
                    n = (a >> 4) * 256 + b + 3
                else:
                    distance = (a >> 5) * 256 + b + 17
                    n = (a & 31) + 3
                form >>= 1
                require(distance <= len(output), "JDLZ match precedes output")
                n = min(n, size - len(output))
                start = len(output) - distance
                block = output[start:start + n]
                output.extend((block * ((n + distance - 1) // distance))[:n])
            else:
                output.append(next(stream))
            kind >>= 1
    except StopIteration as exc:
        raise ValueError("truncated JDLZ stream") from exc
    return bytes(output)


def chunks(raw, start=0, end=None, recursive=False):
    """Yield chunk IDs and absolute payload half-open intervals, depth first."""
    end = len(raw) if end is None else end
    require(0 <= start <= end <= len(raw) <= MAX_BYTES, "bad chunk range")
    budget = 500_000

    def walk(pos, limit, depth):
        nonlocal budget
        require(depth < 20, "chunks nested too deeply")
        while pos < limit:
            budget -= 1
            require(budget >= 0, "too many chunks")
            require(pos + 8 <= limit, "partial chunk header")
            tag, length = struct.unpack_from("<II", raw, pos)
            pos += 8
            stop = pos + length
            require(stop <= limit, f"chunk {tag:#x} escapes parent")
            yield tag, pos, stop
            if recursive and tag & 0x80000000:
                yield from walk(pos, stop, depth + 1)
            pos = stop

    yield from walk(start, end, 0)


def aligned(start, alignment):
    return (start + alignment - 1) & -alignment


def source(course):
    """The number of a course in the game's files, and whether it runs backward."""
    return (course - BACKWARD, True) if course >= 1000 + BACKWARD else (course, False)


def world(track):
    """The files with the scenery of a track: its part of the city, and in some parts what only this track has."""
    if track not in REGIONS:
        return ["Tracks/STREAML1RA.BUN"]
    name = f"Tracks/STREAM{REGIONS[track]}"
    return [name+".BUN", f"{name}_{track}.BUN"]


def textures(track):
    """The files with the textures of a track. The first that has a texture counts."""
    return list(dict.fromkeys((f"Tracks/TEX{track}TRACK.BIN", *reversed(world(track)), *world(TRACKS[0]))))


def route(raw, closed):
    """The nodes of a track's route, with their distances from its beginning.

    A closed one has one more distance, for the way back to its first node.
    """
    containers = [(p, q) for t, p, q in chunks(raw) if t == 0x80034147]
    require(len(containers) == 1, "expected one race path container")
    fields = {t: (p, q) for t, p, q in chunks(raw, *containers[0])}
    start, end = fields.get(0x34148, (0, 0))
    nodes, stop = fields.get(0x34149, (0, 0))
    require(end > start and (end - start) % 40 == 0, "invalid path descriptors")
    require(stop > nodes and (stop - nodes) % 20 == 0, "invalid route nodes")
    loop, first, last, length = struct.unpack_from("<xBhh6xf", raw, start)
    require(bool(loop) == closed and 128 <= length <= 32_768,
            f"expected {'a closed circuit' if closed else 'an open street'}, 128 to 32768 m")
    require(0 <= first <= last - 3 and last <= (stop - nodes) // 20, "invalid path node indices")
    points, distances = [], []
    for index in range(first, last):
        x, y, distance = struct.unpack_from("<ff8xf", raw, nodes + 20 * index)
        require(abs(x) <= 4096 and abs(y) <= 4096, "route outside collision grid")
        points.append(complex(x, y))
        distances.append(distance)
    if closed and abs(points[-1] - points[0]) < .01:
        points.pop()
        distances.pop()
    n = len(points)
    require(n >= 3, "degenerate route")
    if not (abs(distances[0]) < 1 and all(a < b <= length + 1 for a, b in zip(distances, distances[1:]))):
        distances = [0]
        for i in range(n if closed else n - 1):
            distances.append(distances[-1] + abs(points[i] - points[(i + 1) % n]))
        require(distances[-1] > 0, "zero length route")
        distances = [d * length / distances[-1] for d in distances[:n]]
    if closed:
        distances.append(length)
    return points, distances


def turned(points, distances):
    """The same route in the other direction."""
    length = distances[-1]
    if len(distances) > len(points):
        points = points[:1] + points[:0:-1]
    else:
        points = points[::-1]
    return points, [length - d for d in reversed(distances)]


def curve(points, distances):
    """Return a function that gives the position at a distance along a route."""
    n, closed = len(points), len(distances) > len(points)

    def node(i):
        return points[i % n if closed else max(0, min(i, n - 1))]

    # Match Route::smooth_at. Evaluate each segment's Catmull-Rom curve at
    # constant arc distance using 16 samples, then quantize for the board.
    def sample(d):
        i = max(0, bisect_right(distances, d) - 1)
        if not closed:
            i = min(i, n - 2)
        p0, p1, p2, p3 = (node(j) for j in range(i - 1, i + 3))

        def spline(t):
            u = (p2 - p0) * .5
            v = (p3 - p1) * .5
            return p1 + t * (u + t * (3 * (p2 - p1) - 2 * u - v + t * (2 * (p1 - p2) + u + v)))

        arc, prev = [0], p1
        for j in range(1, 17):
            pos = spline(j / 16)
            arc.append(arc[-1] + abs(pos - prev))
            prev = pos
        f = max(0, (d - distances[i]) / max(.001, distances[i + 1] - distances[i]))
        target = arc[-1] * f
        k = min(15, bisect_right(arc, target) - 1)
        return spline((k + (target - arc[k]) / max(.000001, arc[k + 1] - arc[k])) / 16)

    return sample


def centreline(raw, meta, backward=False):
    """A circuit every 8 m from its start line."""
    points, distances = route(raw, True)
    if backward:
        points, distances = turned(points, distances)
    start = race_gates(raw, chunks, solid_key, points, distances, meta, backward)
    length, sample = distances[-1], curve(points, distances)
    count = round(length / 8)
    meta.update(source_length_m=length, source_nodes=len(points))
    return [sample((i * length / count + start) % length) for i in range(count)]


def sprint_line(raw, meta, backward=False):
    """An open street every 8 m from its start line, then what lies beyond both lines.

    The guest treats every course as a loop. Behind the finish line follow the
    run-out and, from meta["seam"] on, the street that leads to the start line.
    """
    points, distances = route(raw, False)
    if backward:
        points, distances = turned(points, distances)
    start, finish = sprint_gates(raw, chunks, solid_key, points, distances, meta, backward)
    length, sample = distances[-1], curve(points, distances)
    count = round((finish - start) / 8)
    step = (finish - start) / count
    # Where the route ends within sight, it goes on straight.
    first, last = sample(0), sample(length)
    into, out = sample(step) - first, last - sample(length - step)

    def place(d):
        return first + into * (d / step) if d < 0 else last + out * ((d - length) / step) if d > length else sample(d)

    ahead = max(VIEW, min(40, int((length - finish) / step)))
    behind = max(VIEW, min(24, int(start / step)))
    meta.update(source_length_m=finish - start, source_nodes=len(points), finish=count, seam=count + ahead)
    return ([place(start + i * step) for i in range(count + ahead)] +
            [place(start - i * step) for i in range(behind, 0, -1)])


def course_line(raw, course, meta):
    """The centre of a course, in either direction."""
    track, backward = source(course)
    if track in DRAGS:
        return _strip().survey(raw, meta, backward)[0]
    return (sprint_line if track in SPRINTS else centreline)(raw, meta, backward)


def survey(raw, course, meta):
    """The centre of a course, with its directions, heights and half widths there."""
    track, backward = source(course)
    if track in DRAGS:
        return _strip().survey(raw, meta, backward)
    points = course_line(raw, course, meta)
    if track in DRIFTS:
        meta["zones"] = drift_zones(raw, points)
    seam = meta.get("seam")
    directions = tangents(points, seam)
    heights, widths = along(lambda p, d: ground_and_walls(raw, p, d, meta), points, directions, seam)
    if track not in DRIFTS:
        heights = flights(raw, points, heights, meta)
    return points, directions, heights, widths


def underfoot(raw, points, meta):
    """What gives all heights of the ground at a metre of a street and so far beside its middle. An open street begins with the
    sectors in front of its start line, and this also returns how many there are."""
    grid, _ = ground_grid(bytes(raw))
    count, seam = len(points), meta.get("seam")
    lead = count - seam if seam else 0
    points = points[count - lead:] + points[:count - lead]

    def ground(metre, aside):
        at, rest = divmod(metre, 8)
        here, there = points[at], points[(at + 1) % count]
        way = there - here if at + 1 < count or not seam else here - points[at - 1]
        return grounds_below(grid, here + way * rest / 8 + 1j * way / abs(way) * aside)

    return ground, lead


def flights(raw, points, heights, meta):
    """Look for the jumps of a course. They go into meta, and the heights around them come back as jumps.py found them."""
    if __package__:
        from . import jumps
    else:
        import jumps
    ground, lead = underfoot(raw, points, meta)
    line = heights[len(heights) - lead:] + heights[:len(heights) - lead]
    found, line, left = jumps.find(ground, line, (lead, lead + meta["finish"]) if "seam" in meta else None)
    if found:
        meta["jumps"] = [[row[0] - lead, row[1] - lead, row[2] - lead, row[3]] for row in found]
    meta["no_jumps"] = [dict(reason=row["reason"], sector=row["metre"] // 8 - lead) for row in left]
    return line[lead:] + line[:lead]


def drift_zones(raw, points):
    """Where a drift track pays points: the distance of each zone in Q8 metres, then its points on the first lap and later.

    The guest takes the middle of a zone's polygon as a line across the road.
    """
    blocks = [(a, b) for t, a, b in chunks(raw, recursive=True) if t == 0x3414a]
    require(len(blocks) == 1, "missing or ambiguous zone table")
    start, end = blocks[0]
    require(0 < end - start <= 180 * 256 and (end - start) % 180 == 0, "invalid track zone count")
    distances = [8 * i for i in range(len(points) + 1)]
    lap, rows = 256 * distances[-1], {}
    for pos in range(start, end, 180):
        kind, way = struct.unpack_from("<i20xi", raw, pos)
        if kind != 6 or way > 0:  # Another kind of zone, or one for the other direction.
            continue
        count, = struct.unpack_from("<i", raw, pos + 0x38)
        require(3 <= count <= 8, "invalid drift polygon")
        corners = [complex(*struct.unpack_from("<ff", raw, pos + 0x3c + 8 * i)) for i in range(count)]
        require(all(abs(v.real) <= 4096 and abs(v.imag) <= 4096 for v in corners), "invalid drift vertex")
        centre = sum(corners) / count
        require(min(abs(centre - p) for p in points) < 32, "drift zone off route")
        # A zone on the start line is the last one of a lap.
        distance = round(256 * project(centre, points, distances)) % lap or lap - 1
        first, later = struct.unpack_from("<i12xi", raw, pos + 0x94)
        require(distance not in rows and 0 <= first <= 100000 and 0 <= later <= 100000, "invalid drift scoring zone")
        rows[distance] = first, later
    require(2 <= len(rows) <= 8, "expected two to eight zones on a drift track")
    return [(distance, *rows[distance]) for distance in sorted(rows)]


def _strip():
    # That module needs this one.
    if __package__:
        from . import strip
    else:
        import strip
    return strip


def tangents(points, seam=None):
    """Unit vectors along a course. An open street jumps at its seam."""
    n, result = len(points), []
    for i, p in enumerate(points):
        after = p if seam is not None and (i + 1) % n == seam % n else points[(i + 1) % n]
        before = p if seam is not None and i == seam % n else points[i - 1]
        require(abs(after - before) > .001, "degenerate tangent")
        result.append((after - before) / abs(after - before))
    return result


def along(function, points, directions, seam=None):
    """Call function(points, directions), which walks a street, from the seam on. Return its lists in course order."""
    if not seam:
        return function(points, directions)
    return [[*row[-seam:], *row[:-seam]] for row in
            function([*points[seam:], *points[:seam]], [*directions[seam:], *directions[:seam]])]


@lru_cache(maxsize=2)
def ground_grid(raw):
    """The polygons of ground and walls in cells of 32 m, and how many there are."""
    ranges = [(p, q) for t, p, q in chunks(raw) if t == 0x34132]
    require(len(ranges) == 1, "expected one track polygon table")
    a, b = ranges[0]
    require((b - a) % 32 == 0 and 0 < b - a <= 32 * 65536, "bad track polygon table")
    grid = defaultdict(list)
    entries = 0
    for record in struct.iter_unpack("<3xBh2x12h", memoryview(raw)[a:b]):
        flags, high, *coords = record
        if flags & 8:
            continue
        size = 4 if flags & 16 else 3
        shape = [complex(coords[i], coords[i + 4]) / 8 for i in range(size)]
        heights = [(high + coords[i + 8] / 256) * (4 if flags & 4 else 1) for i in range(size)]
        x = [p.real // 32 for p in shape]
        y = [p.imag // 32 for p in shape]
        for u in range(int(min(x)), int(max(x)) + 1):
            for v in range(int(min(y)), int(max(y)) + 1):
                entries += 1
                require(entries <= 500_000, "collision grid exceeds budget")
                grid[u, v].append((flags, shape, heights))
    return grid, (b - a) // 32


def grounds_below(grid, pos):
    """The heights of all ground at a place."""
    found = []
    for flags, shape, heights in grid.get((int(pos.real // 32), int(pos.imag // 32)), ()):
        if flags & 2:
            continue
        for j in range(1, len(shape) - 1):
            e, f = shape[j] - shape[0], shape[j + 1] - shape[0]
            area = (e.conjugate() * f).imag
            if area <= .00001:
                continue
            rel = pos - shape[0]
            u, v = (rel.conjugate() * f).imag / area, (e.conjugate() * rel).imag / area
            if min(u, v, 1 - u - v) >= -.0001:
                found.append((1 - u - v) * heights[0] + u * heights[j] + v * heights[j + 1])
    return found


def ground_and_walls(raw, points, directions, meta, levels=None):
    """The height of the road and its half width at each point. levels has about the height, where it is known."""
    grid, polygons = ground_grid(bytes(raw))
    elevation, half_width = [], []
    last_ground = -1
    hits = walls = visits = bridged = adjacent = 0
    for i, (pos, forward) in enumerate(zip(points, directions)):
        cell_x, cell_y = int(pos.real // 32), int(pos.imag // 32)
        visits += sum(len(grid.get((cell_x + u, cell_y + v), ())) for u in (-1, 0, 1) for v in (-1, 0, 1))
        require(visits <= 4_000_000, "collision sample budget exceeded")
        grounds = grounds_below(grid, pos)
        prev = elevation[-1] if elevation else None
        level = levels[i] if levels else prev
        h = None
        if grounds:
            hits += 1
            h = max(grounds) if level is None else min(grounds, key=lambda g: abs(g - level))
        if h is None:
            # Sparse route splines can run off the roadway, especially on tight
            # corners. Find the nearest edge on an adjacent ground polygon.
            nearest = 12.0
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for flags, shape, heights in grid.get((cell_x + dx, cell_y + dy), ()):
                        if flags & 2 or (levels and min(abs(z - level) for z in heights) > 4.5):
                            continue
                        for j, vertex in enumerate(shape):
                            edge = vertex - shape[j - 1]
                            if abs(edge) < .001:
                                continue
                            t = max(0., min(1., ((pos - shape[j - 1]) / edge).real))
                            dist = abs(shape[j - 1] + t * edge - pos)
                            if dist < nearest:
                                h = (1 - t) * heights[j - 1] + t * heights[j]
                                nearest = dist
            if h is not None:
                adjacent += 1
        # Some jumps have a second street far below the racing line. Bridge
        # short gaps instead of sending the guest down to the lower deck.
        if h is None or (prev is not None and abs(h - prev) > 4.5 and len(elevation) - last_ground <= 8):
            bridged += 1
            h = prev if prev is not None else 0
        else:
            if last_ground >= 0:
                for j in range(last_ground + 1, len(elevation)):
                    f = (j - last_ground) / (len(elevation) - last_ground)
                    elevation[j] = prev + f * (h - prev)
            last_ground = len(elevation)
        elevation.append(h)
        sides = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for flags, shape, heights in grid.get((cell_x + dx, cell_y + dy), ()):
                    if not flags & 2 or max(heights) < h - .5 or min(heights) > h + 1.5:
                        continue
                    local = [(z - pos) * forward.conjugate() for z in shape]
                    for left, right in zip(local, local[1:] + local[:1]):
                        if left.real <= 0 < right.real:
                            t = -left.real / (right.real - left.real)
                            width = abs((left + (right - left) * t).imag)
                            if 2.5 <= width <= 24:
                                sides.append(width)
        if sides:
            walls += 1
        half_width.append(round(100 * min(sides)) if sides else 1200)
    require(hits + adjacent >= len(points) * .8, "insufficient ground near route")
    meta.update(collision_polygons=polygons, ground_samples=hits, wall_samples=walls,
                bridged_samples=bridged, adjacent_samples=adjacent)
    return elevation, half_width


def scenery_flags(raw, points, directions, heights, meta):
    names = {}
    placements = []
    for tag, p, q in chunks(raw, recursive=True):
        if tag == 0x134011:
            head = aligned(p, 16)
            require(head + 148 < q, "short scenery solid header")
            key = struct.unpack_from("<I", raw, head + 16)[0]
            names[key] = raw[head + 148:min(q, head + 276)].partition(b"\0")[0]
        if tag != 0x80034100:
            continue
        parts = {t: (i, j) for t, i, j in chunks(raw, p, q)}
        a, b = parts.get(0x34102, (0, 0))
        require((b - a) % 72 == 0 and b - a <= 72 * 65536, "invalid scenery slots")
        keys = [next((k for k in struct.unpack_from("<6I", raw, o) if k), 0) for o in range(a, b, 72)]
        a, b = parts.get(0x34103, (0, 0))
        a = aligned(a, 16)
        require((b - a) % 48 == 0 and b >= a, "invalid scenery instances")
        for o in range(a, b, 48):
            x0, y0, z0, x1, y1, z1, slot = struct.unpack_from("<6hH", raw, o)
            require(slot < len(keys) and len(placements) < 100000, "invalid scenery slot or count")
            placements.append((keys[slot], complex(x0 + x1, y0 + y1) / 2, z0, z1))
    # Placement bounds give accurate centroids even for meshes authored in world space.
    grid = defaultdict(list)
    for i, p in enumerate(points):
        grid[p.real // 80, p.imag // 80].append(i)
    result = [0] * len(points)
    queries = 0
    for key, centre, base, top in placements:
        name = names.get(key, b"")
        lamp = any(k in name for k in (b"STREETLIGHT", b"LIGHTPOST", b"PATHLIGHT", b"PARKLAMP"))
        if not (lamp or name.startswith(b"XB_") or b"TOWER" in name):
            continue
        nearby = [i for u in (-1, 0, 1) for v in (-1, 0, 1)
                  for i in grid.get((centre.real // 80 + u, centre.imag // 80 + v), ())]
        queries += len(nearby)
        require(queries <= 4_000_000, "scenery sample budget exceeded")
        index = min(nearby, key=lambda i: abs(centre - points[i]), default=None)
        if index is None or abs(centre - points[index]) > (32 if lamp else 80):
            continue
        if top < heights[index] or base > heights[index] + 12:
            continue
        side = int(((centre - points[index]) * directions[index].conjugate()).imag < 0)
        result[index] |= 1 << (side + (0 if lamp else 2))
        if lamp:
            if top - base > 8:
                result[index] |= 1 << (14 + side)
        else:
            shift = 4 + 5 * side
            height = max(1, min(31, round((top - base) / 3)))
            if height > ((result[index] >> shift) & 31):
                result[index] = (result[index] & ~(31 << shift)) | (height << shift)
    meta.update(scenery_instances=len(placements), lamp_segments=sum(bool(s & 3) for s in result),
                building_segments=sum(bool(s & 12) for s in result))
    return result


def road_geometry(raw, stream, meta, course=1001):
    pts, direction, heights, widths = survey(raw, course, meta)
    seam = meta.get("seam")
    scenery = scenery_flags(stream, pts, direction, heights, meta)
    road = []
    for i in range(len(pts)):
        k = (i + 1) % len(pts)
        turn = direction[i] * direction[k].conjugate()
        bend = round(1000 * math.atan2(turn.imag, turn.real))
        rise = round(100 * heights[k]) - round(100 * heights[i])
        if k == seam:
            bend = rise = 0
        require(abs(rise) <= 32767, "vertical discontinuity too large")
        road.append((bend, rise, widths[i], scenery[i]))
    return road


def solid_key(name, value=0xffffffff):
    """The key of a name. A name that goes on from another one starts with the key of that one."""
    for byte in name:
        value = (value * 33 + byte) & 0xffffffff
    return value


def car_shell(raw, meta, car="RX7"):
    """Reduce indexed stock components to a low-poly rear chase-view model."""
    prefix = car.encode("ascii")
    names = [prefix + b"_BASE_A"]
    names.extend(prefix + b"_KIT00_" + name + b"_A" for name in
                 b"BODY ROOF HOOD TRUNK FRONT_BUMPER REAR_BUMPER BRAKELIGHT HEADLIGHT SKIRT".split())
    if car == "SKYLINE":
        names.remove(b"SKYLINE_KIT00_TRUNK_A")  # integrated into the body
    parts = {solid_key(name): name for name in names}
    optional = {solid_key(prefix + b"_KIT00_" + n + b"_A"): n for n in (b"SPOILER", b"WHEEL")}
    geometry = {}
    triangles = []
    solids = vertices = 0
    for tag, p, q in chunks(raw, recursive=True):
        if tag != 0x80134010:
            continue
        solids += 1
        sub = {t: (i, j) for t, i, j in chunks(raw, p, q, recursive=True)}
        a, b = sub.get(0x134011, (0, 0))
        start = aligned(a, 16) + 148
        require(start < b, "truncated solid header")
        name = raw[start:min(start + 100, b)].partition(b"\0")[0]
        key = struct.unpack_from("<I", raw, aligned(a, 16) + 16)[0]
        if key in optional:
            kind = optional.pop(key)
            require(name and (prefix + b"_KIT00_" + kind + b"_A").startswith(name), "bad wheel or wing")
            extra = True
        elif key in parts:
            part = parts.pop(key)
            require(name and part.startswith(name), "solid name and hash disagree")
            kind = part[len(prefix) + 1:-2].removeprefix(b"KIT00_")
            extra = False
        else:
            continue
        a, b = sub.get(0x134900, (0, 0))
        count_pos = aligned(a, 16) + 52
        require(count_pos + 4 <= b, "short mesh descriptor")
        count = struct.unpack_from("<I", raw, count_pos)[0]
        if not extra:
            vertices += count
        a, b = sub.get(0x134B01, (0, 0))
        start = aligned(a, 128)
        require(0 < count <= 65536 and b - start == count * 36, "expected 36-byte car vertices")
        v = []
        for x, y, z in struct.iter_unpack("<fff24x", memoryview(raw)[start:b]):
            require(max(abs(x), abs(y), abs(z)) < 5 and all(map(math.isfinite, (x, y, z))),
                    "invalid vehicle coordinate")
            # Solid axes forward, left, up. Elevate the chassis origin by 17 cm.
            v.append((100 * x, -100 * y, 100 * z + 17))
        geometry[kind] = v
        if extra:
            continue
        a, b = sub.get(0x134B03, (0, 0))
        start = aligned(a, 16)
        require(0 < b - start <= 2_000_000, "invalid triangle index buffer")
        g, h = sub.get(0x134B02, (0, 0))
        g = aligned(g, 16)
        require(h > g and (h - g) % 60 == 0, "invalid car mesh groups")
        for off in range(g, h, 60):
            n = struct.unpack_from("<I", raw, off + 12)[0]
            first = struct.unpack_from("<I", raw, off + 52)[0]
            require(n % 3 == 0 and start + 2 * (first + n) <= b, "group exceeds car indices")
            require(len(triangles) + n // 3 <= 100_000, "too many car triangles")
            for j in range(first, first + n, 3):
                indices = struct.unpack_from("<HHH", raw, start + 2 * j)
                require(max(indices) < count, "invalid vertex index")
                triangles.append(tuple(v[k] for k in indices))
    require(not parts, f"incomplete {car} stock body")
    rows = []
    nose = max(v[0] for tri in triangles for v in tri)
    tail = min(v[0] for tri in triangles for v in tri)
    require(300 < nose - tail < 600, f"unexpected {car} model extent")
    for fraction in (.075, .32, .46, .54, .605, .665, .73, .785, .835, .885):
        z = round(nose + fraction * (tail - nose))
        section = []
        for tri in triangles:
            for (x0, w0, h0), (x1, w1, h1) in zip(tri, tri[1:] + tri[:1]):
                if min(x0, x1) <= z < max(x0, x1):
                    t = (z - x0) / (x1 - x0)
                    section.append((abs(w0 + (w1 - w0) * t), h0 + (h1 - h0) * t))
        require(section, "missing car cross section")
        width = max(w for w, h in section)
        high = max(h for w, h in section)
        top = max(w for w, h in section if h >= high - 8)
        shoulder = min(high - 3, max(h for w, h in section if w >= width - 7))
        require(50 <= width <= 120 and 40 <= high <= 170, "degenerate car cross section")
        rows.append((z, round(width), round(shoulder), round(top), round(high)))
    meta.update(car_solids=solids, car_body_vertices=vertices, car_body_triangles=len(triangles))
    meta.update(wing_vertices=len(geometry.get(b"SPOILER", [])), wheel_vertices=len(geometry.get(b"WHEEL", [])))
    return detailed_shell(rows, geometry, car)


def from_game(data, track=1001, car="RX7"):
    require(track in COURSES and type(track) is int and car in CARS, "unknown car or course")
    root = Path(data).resolve(strict=True)
    meta = {"fixture": False, "course": str(track), "car": car, "sha256": {}}

    def read(relative):
        path = root
        for name in relative.split("/"):
            matches = [f for f in path.iterdir() if f.name.casefold() == name.casefold()]
            require(len(matches) == 1, f"missing or ambiguous {relative}")
            path = matches[0].resolve(strict=True)
            require(path.is_relative_to(root), f"{relative} escapes game directory")
        require(path.is_file() and 0 < path.stat().st_size <= MAX_BYTES, f"bad file size: {relative}")
        with path.open("rb") as f:
            raw = f.read(MAX_BYTES + 1)
        meta["sha256"][relative] = hashlib.sha256(raw).hexdigest()
        return unpack(raw)

    faces = car_shell(read(f"Cars/{car}/GEOMETRY.BIN"), meta, car)
    road = road_geometry(read(f"Tracks/TRACKB{source(track)[0]}.lzc"), read("Tracks/STREAML1RA.BUN"), meta, track)
    return road, faces, meta


def rgb(r, g, b):
    return (r >> 3) | ((g >> 3) << 5) | ((b >> 3) << 10)


def detailed_shell(rows, geometry, car):
    """Fit the glazing, tail, fenders and wheel envelopes to stock solids."""
    faces = []

    def quad(a, b, c, d, color):
        faces.append((a + b + c, color))
        faces.append((a + c + d, color))

    def rectangle(x, y, w, h, z, color):
        quad((x, y, z), (x + w, y, z), (x + w, y + h, z), (x, y + h, z), color)

    def disc(x, y, z, w, h, color):
        pts = [(x + round(w * dx), y + round(h * dy), z) for dx, dy in
               ((-1, 0), (-.62, 1), (.62, 1), (1, 0), (.62, -1), (-.62, -1))]
        for k in range(1, 5):
            faces.append((pts[0] + pts[k] + pts[k + 1], color))

    dark = rgb(4, 9, 20)
    # Original paint palettes. Preserve R < B for the guest's color swap.
    hues = [(31, 168, 208), (50, 92, 225), (136, 77, 206), (116, 155, 183), (34, 171, 146)]
    r, g, b = hues[0 if car == "RX7" else 1 if car == "SKYLINE" else CARS.index(car) % len(hues)]
    paint = rgb(r, g, b)
    pearly = rgb(r // 2 + 130, g // 3 + 172, 255)
    bright = rgb(r + 39, min(250, g + 57), min(255, b + 34))
    shade = rgb(r // 3, g // 2, b * 3 // 5)
    tyre = rgb(16, 17, 32)
    trim = rgb(51, 66, 86)
    body = max(w for _, w, *_ in rows)
    bumper = geometry[b"REAR_BUMPER"]
    rear = round(min(z for z, _, _ in bumper))
    bottom = max(15, min(29, round(min(y for _, _, y in bumper))))
    wheels = geometry.get(b"WHEEL", [])
    radius = round(max((z for z, _, _ in wheels), default=31))
    tread = round(max((abs(x) for _, x, _ in wheels), default=18))
    require(20 <= radius <= 45 and 10 <= tread <= 35, "invalid tire envelope")
    axle = round(rows[0][0] * .11 + rear * .89)
    for side in (-1, 1):
        # Curved tire backing is partly covered by the quarter panels.
        w = body - 2
        for j, (dy, dz) in enumerate(((0, 0), (4, -14), (12, -23), (radius, -radius), (radius + 14, -24))):
            section = ((side * (w - tread), dy, axle + dz), (side * w, dy, axle + dz))
            if j:
                quad(prev[0], prev[1], section[1], section[0], tyre if j % 2 else dark)
            prev = section

    # A strip of bright paint along each shoulder separates the glass from
    # the fenders. Vary the roof and glass colors over the sampled sections.
    roof = [0, bright, rgb(46, 99, 143), pearly, bright, paint,
            rgb(41, 81, 132), rgb(25, 59, 104), rgb(18, 38, 75), paint]
    for i, (z, w, y, top, h) in enumerate(rows):
        y = max(49, min(y, h - 3))
        top = min(w - 7, max(w // 2, top))
        edge = [(-w + 3, bottom, z), (-w, y - 6, z), (-w + 4, y, z), (-top, h, z),
                (top, h, z), (w - 4, y, z), (w, y - 6, z), (w - 3, bottom, z)]
        if i:
            glass = 2 <= i <= 7
            colors = [shade, pearly, rgb(45, 75, 121) if glass else bright, roof[i],
                      rgb(23, 50, 90) if glass else rgb(28, 137, 179), bright, rgb(6, 61, 98)]
            for j in (0, 6, 1, 5, 2, 4, 3):
                quad(prev[j], prev[j + 1], edge[j + 1], edge[j], colors[j])
            if i in (6, 7, 8):
                # Thin reflected streak on the rear glazing.
                left, right = prev[3], edge[3]
                x, y, z = left
                a, b, c = right
                quad((x + 7, y, z), (x + 11, y, z), (a + 17, b, c),
                     (a + 13, b, c), rgb(69, 120, 168))
        prev = edge

    # Sample several lateral strips across the rear bumper. Each corner
    # pulls forward as the body curves around the flanks.
    lights = geometry[b"BRAKELIGHT"]
    lamp_z = round(min(z for z, _, _ in lights))
    lens = [(x, y) for z, x, y in lights if z <= lamp_z + 21 and abs(x) >= 32]
    lamp_y = round(sum(y for _, y in lens) / len(lens)) if lens else 74
    lamp_y = max(56, min(lamp_y, rows[-1][4] - 6))
    outer = round(max(abs(x) for _, x, _ in lights))
    half = min(body - 2, max(rows[-1][1] - 3, outer))
    lamp_width = max(50, min(outer - 4, half - 7))
    crown = max(lamp_y + 9, min(rows[-1][4], lamp_y + 17))
    line = [(-half, 10), (-round(.72 * half), 6), (-28, 2),
            (28, 2), (round(.72 * half), 6), (half, 10)]
    for i, (x, curve) in enumerate(line):
        slab = round(min((z for z, px, _ in bumper if abs(abs(px) - abs(x)) < 8), default=rear + curve))
        slab = max(rear, min(slab, rear + 2 * curve))
        z = max(slab + 3, lamp_z + curve)
        corner = 4 if i in (0, 5) else 0
        section = [(x, crown - corner, z), (x, lamp_y + 7 - corner, z - 1),
                   (x, lamp_y - 10, z - 2), (x, lamp_y - 14, slab + 3),
                   (x, max(bottom + 11, lamp_y - 21), slab),
                   (x, bottom + 6, slab + 3), (x, bottom, slab + 8)]
        if i:
            colors = [bright, dark, shade, pearly, paint, shade]
            if i in (1, 5):
                colors = [paint, dark, shade, bright, shade, dark]
            for j, c in enumerate(colors):
                quad(prev[j], section[j], section[j + 1], prev[j + 1], c)
            def deck(t):
                return t, rows[-1][4] - (max(0, abs(t) - half * 2 // 3) // 2), rows[-1][0]
            cap = paint if i in (1, 5) else bright
            if rows[-1][4] - crown > 14 and i in (2, 3, 4):
                cap = rgb(36, 64, 108) if i == 3 else rgb(22, 45, 85)
            quad(prev[0], section[0], deck(x), deck(line[i - 1][0]), cap)
        prev = section

    # Rear valance, number recess, twin exhaust tips and two-tone lamp lenses.
    rectangle(-half + 9, bottom - 5, 2 * half - 18, 13, rear, tyre)
    rectangle(-23, lamp_y - 30, 46, 18, rear - 1, shade)
    rectangle(-19, lamp_y - 28, 38, 14, rear - 2, rgb(246, 223, 168))
    rectangle(-13, lamp_y - 23, 26, 4, rear - 3, trim)
    for sign in (-1, 1):
        disc(44 * sign, bottom + 3, rear - 1, 9, 6, rgb(151, 188, 195))
        disc(44 * sign, bottom + 3, rear - 2, 6, 4, dark)
        red, ember = rgb(242, 8, 49), rgb(255, 105, 69)
        if car in ("RX7", "SKYLINE", "SUPRA", "MIATA", "INTEGRA", "S2000", "RSX"):
            for j in range(2):
                x = sign * (lamp_width - 10 - j * 19)
                z = lamp_z + (5 if j == 0 else 0)
                width = 8 if j == 0 else 7
                disc(x, lamp_y - 2, z, width, 7, red)
                disc(x, lamp_y - 1, z - 1, width - 4, 4, ember)
        else:
            x = lamp_width * sign
            inner = x - 29 * sign
            quad((x, lamp_y + 6, lamp_z + 5), (inner, lamp_y + 4, lamp_z),
                 (inner, lamp_y - 4, lamp_z), (x, lamp_y - 9, lamp_z + 5), red)
            rectangle(min(inner, x) + 3, lamp_y - 2, 23, 4, lamp_z - 2, ember)
        rectangle(sign * (lamp_width - 40) - 3, lamp_y - 3, 6, 5, lamp_z - 1, pearly)

    wing = geometry.get(b"SPOILER")
    if wing:
        # Preserve each spoiler's measured elevation and taper. The supporting
        # pylons and edge highlights are simplified for the chase camera.
        width = round(max(abs(x) for _, x, _ in wing))
        require(15 < width <= 125, "invalid wing envelope")
        for sign in (-1, 1):
            for i, x in enumerate((0, round(width * .55), width)):
                band = [(z, y) for z, a, y in wing if abs(abs(a) - x) <= 12]
                y = round(max((y for z, y in band), default=crown + 8))
                z = round(min((z for z, h in band), default=lamp_z))
                x *= sign
                y = max(crown + 3, y)
                section = [(x, y, z + 13), (x, y, z), (x, y - 4, z)]
                if i:
                    quad(prev[0], section[0], section[1], prev[1], pearly)
                    quad(prev[1], section[1], section[2], prev[2], trim)
                if i == 1:
                    rectangle(x - 4, crown, 8, y - crown, z + 4, shade)
                prev = section
    require(len(faces) <= 320, "car draw budget exceeded")
    return faces


def shell(rows):
    """Build a painter-ordered rear-view shell from nose-to-tail sections in cm.

    Each section gives z, half-width at sill, shoulder y, roof half-width, roof y.
    """
    faces = []

    def quad(a, b, c, d, color):
        faces.append((a + b + c, color))
        faces.append((a + c + d, color))

    def panel(x0, x1, y0, y1, z, color):
        quad((x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z), color)

    shadow = rgb(5, 9, 22)
    glass = rgb(28, 52, 89)
    silver = rgb(133, 209, 223)
    prev = None
    for i, (z, w, y, top, h) in enumerate(rows):
        edge = [(-w, 17, z), (-w, y, z), (-top, h, z),
                (top, h, z), (w, y, z), (w, 17, z)]
        if prev is not None:
            roof = [None, silver, glass, rgb(71, 215, 235), glass, rgb(32, 183, 210)][i]
            colors = [rgb(17, 52, 85), glass if i in (2, 3, 4) else silver,
                      roof, glass if i in (2, 3, 4) else rgb(47, 159, 206),
                      rgb(16, 74, 97)]
            for j in (0, 4, 1, 3, 2):
                quad(prev[j], prev[j + 1], edge[j + 1], edge[j], colors[j])
        prev = edge
    z, w, y, top, h = rows[-1]
    for side in (-1, 1):
        panel(side * (w - 24), side * (w + 1), 0, 32, z + 38, shadow)
    panel(-w, w, 16, y, z, rgb(15, 111, 151))
    quad(edge[1], edge[2], edge[3], edge[4], rgb(26, 170, 197))
    panel(4 - w, w - 4, y - 20, y, z - 1, shadow)
    panel(7 - w, 8 - w // 2, y - 16, y - 3, z - 2, rgb(255, 25, 56))
    panel(w // 2 - 8, w - 7, y - 16, y - 3, z - 2, rgb(255, 25, 56))
    panel(-21, 21, y - 29, y - 15, z - 3, rgb(252, 218, 164))
    panel(5 - w, w - 5, 16, 24, z - 1, shadow)
    return faces


def fixture():
    rows = [(206, 75, 51, 65, 56), (76, 90, 69, 76, 78),
            (22, 91, 73, 59, 123), (-60, 90, 73, 61, 124),
            (-156, 91, 72, 71, 86), (-207, 84, 66, 78, 78)]
    road = []
    for i in range(128):
        bend = 0 if i < 16 else round(14 * math.sin((i - 16) * math.pi / 28))
        if 19 <= i < 25:
            bend = (40, 52, 40, -40, -52, -40)[i - 19]
        slope = round(9 * math.sin(i * math.pi / 32))
        scenery = (3 if i % 4 == 1 else 0) | (4 if i % 3 == 0 else 0) | (8 if i % 5 == 0 else 0)
        road.append((bend, slope, 860, scenery))
    return road, shell(rows), {"fixture": True, "course": "TRAINING", "car": "TEST GT"}


def extras(meta):
    """What a course has besides its road, for the race program.

    Where an open street ends and where the way to its start line begins, the lanes
    of a drag strip (see src/lanes.h) or the zones of a drift track.
    """
    lines = [f"#define COURSE_{key.upper()} {meta[key]}" for key in ("finish", "seam") if key in meta]

    def table(name, columns, rows, kind="short"):
        # C has no empty tables. A row of zeros closes nothing.
        cells = "".join("{"+",".join(map(str, row))+"}," for row in rows or [[0]*columns])
        lines.append(f"static const {kind} {name}[][{columns}]={{{cells}}};")

    if "lanes" in meta:
        lines.append("#define NSFU_DRAG_COURSE 1")
        table("drag_lanes", 4, meta["lanes"])
        table("drag_closures", 4, meta["closures"])
        table("drag_walls", 3, meta["walls"])
    if "zones" in meta:
        lines.extend(("#define NSFU_DRIFT_COURSE 1", f"#define DRIFT_ZONES {len(meta['zones'])}"))
        table("drift_zones", 3, meta["zones"], "int")
    if meta.get("jumps"):
        lines.append(f"#define COURSE_JUMPS {len(meta['jumps'])}")
        table("course_jumps", 4, meta["jumps"])
    return lines


def paved(road, meta):
    """The rows of a road as the guest draws it: no steeper than STEEP, but for its ramps and for what a car flies over."""
    free = {i for ramp, edge, land, rise in meta.get("jumps", ()) for i in range(ramp, land+8)}
    return [row if i in free else (row[0], max(-STEEP, min(STEEP, row[1])), *row[2:]) for i, row in enumerate(road)]


def header(road, faces, meta, disc=False):
    """Write the car and the road, or with disc only the road's type."""
    lines = ["/* Generated locally by scripts/convert.py. Keep private. */",
             "#pragma once"]
    if not disc:
        lines.append(f"#define COURSE_COUNT {len(road)}")
        lines.extend(extras(meta))
    lines.append("#define SEGMENT_M 8")
    if not disc:
        lines.append(f"#define COURSE_NAME \"{meta['course']}\"")
    lines.append(f"#define CAR_NAME \"{meta['car']}\"")
    if not disc:
        lines.append(f"#define COURSE_FIXTURE {int(meta['fixture'])}")
    if "split1_q24" in meta and not disc:
        lines.extend([f"#define COURSE_SPLIT1_Q24 {meta['split1_q24']}",
                      f"#define COURSE_SPLIT2_Q24 {meta['split2_q24']}"])
    if disc:
        lines.append("struct Road { short bend,slope,width; unsigned short scenery; };")
    else:
        lines.append("static const struct Road { short bend,slope,width; unsigned short scenery; } course[COURSE_COUNT] = {")
        lines.extend("    {%d,%d,%d,%d}," % tuple(row) for row in paved(road, meta))
        lines.append("};")
    lines.extend([f"#define CAR_FACES {len(faces)}",
                  "static const struct Face { short xyz[9]; unsigned short color; } car_faces[CAR_FACES] = {"])
    lines.extend("    {{%s},%d}," % (",".join(map(str, pts)), color) for pts, color in faces)
    lines.append("};")
    return ("\n".join(lines) + "\n").encode("ascii")


def convert(out, data=None, track=1001, car="RX7", disc=False):
    out = Path(out).absolute()
    manifest = out.with_suffix(".manifest.json")
    require(out.suffix == ".h" and not out.is_symlink() and not manifest.is_symlink(),
            "choose a regular .h output file")
    if data is not None:
        repo = Path(__file__).resolve().parents[1]
        require(not out.resolve().is_relative_to(Path(data).resolve()), "write outside game data")
        require(not out.resolve().is_relative_to(repo) or out.resolve().is_relative_to(repo / "out"),
                "write private game headers outside the checkout or under ignored out/")
    road, faces, meta = fixture() if data is None else from_game(data, track, car)
    raw = header(road, faces, meta, disc)
    out.parent.mkdir(parents=True, exist_ok=True)
    meta.update(segments=len(road), faces=len(faces), guest_sha256=hashlib.sha256(raw).hexdigest(),
                converter_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                markers_sha256=hashlib.sha256(Path(__file__).with_name("markers.py").read_bytes()).hexdigest())
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        for path, blob in ((out, raw), (manifest, (json.dumps(meta, indent=2) + "\n").encode("utf8"))):
            fresh = Path(tmp) / path.name
            fresh.write_bytes(blob)
            fresh.replace(path)
    print(f"{meta['course']} ({len(road)} segments), {meta['car']} ({len(faces)} triangles)")
    return meta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--fixture", action="store_true")
    source.add_argument("--data", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--track", type=int, default=1001, choices=COURSES, metavar="NUMBER",
                        help="1001 to 1008 for a circuit, 1102 to 1109 for a sprint, 1000 more for the other direction")
    parser.add_argument("--car", default="RX7", choices=CARS)
    args = parser.parse_args()
    try:
        convert(args.out, args.data, args.track, args.car)
    except (ValueError, OSError, struct.error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
