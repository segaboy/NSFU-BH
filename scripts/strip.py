# SPDX-License-Identifier: Apache-2.0
"""The drag strips: four lanes along a street, and the walls that close or part them.

The lanes are those of the game's road network, found as in Michael Malura's
re-nfsu engine/game/drag_lanes.cpp. Changed for NSFU-BH: the course runs in the
middle of the four lanes that its cars start in, and every wall in these lanes
becomes a closed lane or a wall between two lanes. src/lanes.h explains the
tables that convert.extras() writes from this.
"""
from collections import defaultdict
from itertools import product
from math import copysign, inf
import struct

if __package__:
    from . import convert
    from .convert import require
else:
    import convert
    from convert import require

LANES = 4
SECTOR = 8       # m from one point of a course to the next.
SPACE = 1.75     # m from the middle of a lane to its edge.
REACH = 16       # m to either side of the route. What lies beyond belongs to another street.
WINDOW = 15      # m to look ahead and back. The nodes of the network are about 13 m apart.
LEVEL = 4        # m up or down to another street.
CELL = 2         # m of a lane that are open or closed together.
SWING = 16       # m that a car needs beside an open lane to get into it.
BRIEF = 40       # m of an open lane between two barriers that nobody would use.
SHIFT = 2.6      # m to the side that a lane goes in one sector at most. No two lanes come closer than that.
JAM = 100        # What a sector that is closed costs a lane that looks for a way around. A metre to the side costs 1.
# Half the width that a car needs, in metres. A strip with no way through between its
# walls gets the next one: the walls of the game are coarser than what they stand for.
NEEDS = (.9, .5, .2)


class Rail:
    """Places along a course, as metres from its start line and metres to the right of it."""
    def __init__(self, points, seam):
        # The order in which a car drives them: the way to the start line, the race and the run-out.
        self.points = [*points[seam:], *points[:seam]]
        self.start = len(points)-seam
        self.cells = defaultdict(list)
        for i, p in enumerate(self.points[:-1]):
            for u in (-1, 0, 1):
                for v in (-1, 0, 1):
                    self.cells[p.real//32+u, p.imag//32+v].append(i)

    def __call__(self, place):
        """The distance, the side and the direction of the course there, or None if the course is far away."""
        best = None
        for i in self.cells.get((place.real//32, place.imag//32), ()):
            edge = self.points[i+1]-self.points[i]
            size = abs(edge)
            along = (place-self.points[i])*edge.conjugate()/size
            t = min(size, max(0, along.real))
            gap = abs(complex(along.real-t, along.imag))
            if best is None or gap < best[0]:
                best = gap, SECTOR*(i-self.start+t/size), copysign(gap, -along.imag), edge/size
        return best and best[1:]


def network(raw, rail):
    """The nodes of all lanes that run along the course: their distance, side and height."""
    rows = []
    for tag, a, b in convert.chunks(raw, recursive=True):
        if tag != 0x34121:
            continue
        # A section has a head with six switches for the lanes of each direction. Its nodes follow.
        while a+0x27c <= b:
            count, = struct.unpack_from("<h", raw, a+0x10)
            nodes, end = a+0x27c, a+0x27c+count*0x88
            if count < 0 or end > b:
                break
            lanes = [lane for lane in range(12) if raw[a+0x270+lane]]
            for node in range(nodes, end, 0x88):
                x, y, z = struct.unpack_from("<3f", raw, node)
                ways = [complex(*struct.unpack_from("<ff", raw, node+0xc+8*side)) for side in (0, 1)]
                offsets = struct.unpack_from("<12h", raw, node+0x52)
                for lane in lanes:
                    way = ways[lane//6]
                    spot = rail(complex(x, y)-1j*way*offsets[lane]/256)
                    if spot and abs(spot[1]) <= REACH and abs((way*spot[2].conjugate()).real) >= .95:
                        rows.append((spot[0], spot[1], z))
            a = end
    require(rows, "no lanes along the strip")
    return sorted(rows)


def grid(raw, rail, backward):
    """The four places that the cars start from: their sides, and their height."""
    name = convert.solid_key(b"BackwardStartingPosition" if backward else b"ForwardStartingPosition")
    places = {}
    for tag, a, b in convert.chunks(raw):
        if tag != 0x34146:
            continue
        for row in range(convert.aligned(a, 16), b-47, 48):
            key, number, x, y, z = struct.unpack_from("<8xIi3f", raw, row)
            if key == name and 0 <= number < LANES:
                places[number] = rail(complex(x, y)), z
    require(len(places) == LANES and all(spot for spot, _ in places.values()), "expected four cars at the start")
    sides = sorted(spot[1] for spot, _ in places.values())
    require(all(2*SPACE-1 < b-a < 2*SPACE+1 for a, b in zip(sides, sides[1:])), "the cars start in unknown lanes")
    return sides, sum(z for _, z in places.values())/LANES


def _lanes(rows, distance, level):
    """The lanes at a distance from left to right, with their heights."""
    near = sorted((side, z) for at, side, z in rows if abs(at-distance) <= WINDOW and abs(z-level) <= LEVEL)
    groups = []
    for side, z in near:
        # Closer together than this it is the same lane.
        if groups and side-groups[-1][-1][0] < 1.6 and side-groups[-1][0][0] < 3.2:
            groups[-1].append((side, z))
        else:
            groups.append([(side, z)])
    return [(sum(side for side, _ in group)/len(group), sum(z for _, z in group)/len(group)) for group in groups]


def _step(found, sides):
    """The sides of the four lanes one sector on, and the lanes of the network that they come from.

    A lane that the network leaves out goes on beside its neighbour. Where one lane ends in
    another, the lanes on that side move over.
    """
    best = inf, sides, []
    for picks in product(*([None, *(lane for lane in found if abs(lane[0]-side) <= SHIFT)] for side in sides)):
        known = [k for k, pick in enumerate(picks) if pick]
        if not known:
            continue
        moves = {k: picks[k][0]-sides[k] for k in known}
        places = [side+moves[min(known, key=lambda j: abs(j-k))] for k, side in enumerate(sides)]
        cost = sum(map(abs, moves.values()))+SPACE*(LANES-len(known))
        if cost < best[0] and all(b-a >= SHIFT for a, b in zip(places, places[1:])):
            best = cost, places, [picks[k] for k in known]
    return best[1:]


def follow(rows, sides, level, distances):
    """The four lanes from the start on, each time the ones that go on from the last."""
    result = []
    for distance in distances:
        sides, known = _step(_lanes(rows, distance, level), sides)
        if known:
            level = sum(z for _, z in known)/len(known)
        result.append((sides, level))
    return result


def around(rows, found, start, covered):
    """The lanes of follow(), but the outer ones leave a closed street for one that goes on beside it.

    Each takes the way with the fewest closed sectors, and of these the one that stays closest to
    its place. covered has the spans of the walls, as plan() gets them.
    """
    def shut(i, side):
        first = ((i-start)*SECTOR-SECTOR//2)//CELL
        return any(a < side+NEEDS[0] and b > side-NEEDS[0] for cell in range(first, first+SECTOR//CELL)
                   if 0 <= cell < len(covered) for a, b in covered[cell])

    lanes = [list(sides) for sides, _ in found]
    for lane, out in ((0, -1), (LANES-1, 1)):
        ways = [(0, [found[0][0][lane]])]
        for i, (sides, level) in enumerate(found):
            home, steps = sides[lane], []
            # Single nodes. The mean of a lane and of one that branches off lies on neither of them.
            beside = {round(side, 1) for at, side, z in rows if abs(at-SECTOR*(i-start)) <= WINDOW/2 and
                      abs(z-level) <= LEVEL and out*(side-home) > 0}
            for side in (home, *beside):
                last = min(((cost+abs(side-way[-1]), way) for cost, way in ways if abs(side-way[-1]) <= SHIFT), default=None)
                if last:
                    steps.append((last[0]+abs(side-home)/SECTOR+JAM*shut(i, side), [*last[1], side]))
            ways = steps
        for row, side in zip(lanes, min(ways)[1][1:], strict=True):
            row[lane] = side
    return [(row, level) for row, (_, level) in zip(lanes, found)]


def smooth(values, reach):
    """A weighted mean of each value and its neighbours. The ends keep going."""
    weights = [(o, reach+1-abs(o)) for o in range(-reach, reach+1)]
    last = len(values)-1
    return [sum(w*values[min(last, max(0, i+o))] for o, w in weights)/(reach+1)**2 for i in range(last+1)]


def walls(raw, rail, heights):
    """The edges of all walls on the road that a car can hit, seen from above. heights starts where the rail does."""
    table, = ((a, b) for tag, a, b in convert.chunks(raw) if tag == 0x34132)
    edges = set()
    for flags, base, *c in struct.iter_unpack("<3xBh2x12h", memoryview(raw)[slice(*table)]):
        if flags & 10 != 2:
            continue
        corners = range(4 if flags & 16 else 3)
        spots = [rail(complex(c[i], c[i+4])/8) for i in corners]
        if not all(spots) or min(abs(spot[1]) for spot in spots) > REACH:
            continue
        level = [(base+c[i+8]/256)*(4 if flags & 4 else 1) for i in corners]
        middle = sum(spot[0] for spot in spots)/len(spots)
        road = heights[min(len(heights)-1, max(0, round(middle/SECTOR)+rail.start))]
        if min(level) < road+2 and max(level) > road+.3:
            edges.update(tuple(sorted((spots[i][:2], spots[i-1][:2]))) for i in corners)
    return sorted((a, b) for a, b in edges if a != b)


def spans(edges, cells):
    """What the walls cover of each stretch of CELL metres, from one side to another."""
    result = [[] for _ in range(cells)]
    for (near, left), (far, right) in edges:
        for cell in range(max(0, int(near//CELL)), min(cells, int(far//CELL)+1)):
            ends = [left+(right-left)*min(1, max(0, (CELL*at-near)/(far-near))) for at in (cell, cell+1)
                    ] if far > near else [left, right]
            result[cell].append((min(ends), max(ends)))
    return result


def _reach(shut, parted):
    """The open lanes of each cell that a car gets to from the first one, if it drives them in this order."""
    found, last, beside = [], [True]*LANES, [0]*(LANES-1)
    for closed, wall in zip(shut, parted):
        beside = [0 if wall[k] or closed[k] or closed[k+1] else beside[k]+CELL for k in range(LANES-1)]
        last = [there and not no for there, no in zip(last, closed)]
        for k in (*range(LANES-1), *reversed(range(LANES-1))):
            if beside[k] >= SWING and (last[k] or last[k+1]):
                last[k] = last[k+1] = True
        found.append(last)
    return found


def _runs(flags):
    """The first cell of each run of true values, and the cell behind it."""
    starts = [i for i, flag in enumerate(flags) if flag and (not i or not flags[i-1])]
    return [(a, next((i for i in range(a, len(flags)) if not flags[i]), len(flags))) for a in starts]


def plan(covered, lanes, need):
    """Closed lanes and walls between lanes for cars of a width, or None if they cannot get through.

    covered has the spans of each cell and lanes the middle of its lanes.
    """
    def crossed(cell, left, right):
        return any(a < right and b > left for a, b in covered[cell])

    cells, sides = range(len(covered)), range(LANES)
    shut = [[crossed(cell, x-need, x+need) for x in lanes[cell]] for cell in cells]
    parted = [[crossed(cell, a+need, b-need) for a, b in zip(lanes[cell], lanes[cell][1:])] for cell in cells]

    def survey(shut):
        """The lanes that a car reaches, and those from which it reaches the finish."""
        there = _reach(shut, parted)
        back = _reach(shut[::-1], parted[::-1])[::-1]
        return there, back, all(any(a and b for a, b in zip(*pair)) for pair in zip(there, back))

    there, back, through = survey(shut)
    if not through:
        return None
    for lane in sides:
        closed = _runs([not there[cell][lane] for cell in cells])
        for (_, a), (b, _) in zip(closed, closed[1:]):
            if (b-a)*CELL < BRIEF:
                trial = [[*row[:lane], row[lane] or a <= cell < b, *row[lane+1:]] for cell, row in enumerate(shut)]
                found = survey(trial)
                if found[2]:
                    shut, (there, back, _) = trial, found
    # A car gets into a lane, or out of it, that much behind the end of a barrier or before its beginning.
    swing = SWING-CELL
    closures = []
    for lane in sides:
        for a, b in _runs([not there[cell][lane] for cell in cells]):
            trap = a
            while trap and not back[trap-1][lane]:
                trap -= 1
            row = [a*CELL, b*CELL-(swing if b < len(cells) else 0), 1 << lane, max(0, (a-trap)*CELL-swing)]
            twin = next((other for other in closures if abs(other[0]-row[0]) <= 8 and abs(other[1]-row[1]) <= 8), None)
            if twin:
                twin[:] = min(twin[0], row[0]), max(twin[1], row[1]), twin[2] | row[2], max(twin[3], row[3])
            else:
                closures.append(row)
    between = []
    for gap in range(LANES-1):
        flags = [parted[cell][gap] and (there[cell][gap] or there[cell][gap+1]) for cell in cells]
        for a, b in _runs(flags):
            if between and between[-1][2] == 1 << gap and a*CELL-between[-1][1] <= 8:
                between[-1][1] = b*CELL
            else:
                between.append([a*CELL, b*CELL, 1 << gap])
    return sorted(closures), sorted(between)


def ground(raw, points, levels):
    """The height of the road at each point. levels has about the height."""
    grid, _ = convert.ground_grid(bytes(raw))
    found, last, known = [], -1, 0
    for i, (pos, level) in enumerate(zip(points, levels, strict=True)):
        height = min(convert.grounds_below(grid, pos), key=lambda g: abs(g-level), default=None)
        if height is None:
            # Beside the ground its nearest edge counts.
            nearest, cell_x, cell_y = 12., int(pos.real//32), int(pos.imag//32)
            for dx, dy in product((-1, 0, 1), repeat=2):
                for flags, shape, heights in grid.get((cell_x+dx, cell_y+dy), ()):
                    if flags & 2 or min(abs(z-level) for z in heights) > 4.5:
                        continue
                    for j, vertex in enumerate(shape):
                        edge = vertex-shape[j-1]
                        if abs(edge) < .001:
                            continue
                        t = max(0., min(1., ((pos-shape[j-1])/edge).real))
                        far = abs(shape[j-1]+t*edge-pos)
                        if far < nearest:
                            height, nearest = (1-t)*heights[j-1]+t*heights[j], far
        known += height is not None
        # There can be another street below a hole. Go straight on across it.
        before = found[-1] if found else None
        if height is None or (before is not None and abs(height-before) > 4.5 and i-last <= 8):
            found.append(before or 0)
            continue
        if last >= 0:
            for j in range(last+1, i):
                found[j] = before+(j-last)/(i-last)*(height-before)
        last = i
        found.append(height)
    require(known >= .8*len(points), "too little ground along the strip")
    return found


def survey(raw, meta, backward=False):
    """The middle of a strip, its directions, heights and half widths, like convert.survey().

    meta gets its lanes, its closures and its walls.
    """
    route = convert.sprint_line(raw, meta, backward)
    seam, count, cells = meta["seam"], len(route), meta["finish"]*SECTOR//CELL
    line = Rail(route, seam)
    rows = network(raw, line)
    sides, level = grid(raw, line, backward)
    # The start places can lie below the road, but they are in its lanes.
    level = min((z for at, side, z in rows if abs(at) <= WINDOW and min(abs(side-x) for x in sides) < 1),
                key=lambda z: abs(z-level), default=level)
    before = follow(rows, sides, level, [-SECTOR*i for i in range(1, line.start+1)])
    behind = follow(rows, sides, level, [SECTOR*i for i in range(seam)])
    found = [*before[::-1], *behind]

    def course(values):
        """From the order of driving to that of a course."""
        return [*values[line.start:], *values[:line.start]]

    def lay(found):
        """The course in the middle of these lanes: its points, directions, heights and lanes, and what plan() finds."""
        lanes = [smooth([row[k] for row, _ in found], 2) for k in range(LANES)]
        middle = smooth([sum(row)/LANES for row in zip(*lanes)], 6)
        levels = smooth([z for _, z in found], 2)
        points = [p-1j*way*x for p, way, x in zip(route, convert.tangents(route, seam), course(middle), strict=True)]
        ways = convert.tangents(points, seam)
        rail = Rail(points, seam)
        heights = ground(raw, rail.points, levels)
        lanes = course([[lane[i]-middle[i] for lane in lanes] for i in range(count)])
        require(all(1.2*SPACE < b-a for row in lanes for a, b in zip(row, row[1:])), "the lanes of the strip run together")
        covered = spans(walls(raw, rail, heights), cells)
        # In the middle of each cell, as drag_center() in src/lanes.h has them.
        spots = [divmod((cell+.5)*CELL/SECTOR, 1) for cell in range(cells)]
        places = [[a+(b-a)*t for a, b in zip(lanes[int(i)], lanes[(int(i)+1) % count])] for i, t in spots]
        return points, ways, heights, lanes, next(filter(None, (plan(covered, places, need) for need in NEEDS)), None)

    points, ways, heights, lanes, way = lay(found)
    if not way:
        covered = spans(walls(raw, line, [z for _, z in found]), cells)
        points, ways, heights, lanes, way = lay(around(rows, found, line.start, covered))
    require(way, "no way through the walls of the strip")
    meta.update(lanes=[[round(256*x) for x in row] for row in lanes], closures=way[0], walls=way[1])
    return points, ways, course(heights), [round(100*(max(-row[0], row[-1])+SPACE)) for row in lanes]
