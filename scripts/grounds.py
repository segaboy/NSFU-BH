# SPDX-License-Identifier: Apache-2.0
"""What lies beside the streets of the PC game: pavement, side streets, grass, or nothing at all.

The picture of a street only has the road, its pavement and the houses. Between a pavement and a house that stands farther back was
black ground. This reads the floor of the original there, metre by metre.
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import city
import convert

REACH = 40             # So many metres to each side of the middle.
ALONG = 1, 3, 5, 7     # Metres from the start of a sector.
ACROSS = np.arange(-REACH, REACH)+.5
BELOW, ABOVE = -6, .8  # How far from the height of the road the floor beside it may be.
CELL = 32
TEXELS = 32            # Of each picture, which is enough for a stripe of a crossing.
PAVED = 2.2            # How wide the pavement is that the game draws.
NEAR, BAND = 24, 2     # What lies so far beside the middle is counted in bands of so many metres.
# The surfaces of its polygons, in the order that re-nfsu has found in the game.
SURFACES = ("none road road_wet road_drift road_smoke_1 road_smoke_2 road_smoke_3 road_bridge dirt gravel rough_road cobblestone stairs "
            "puddle deep_water grass sidewalk wood plastic glass solid_wall see_through_wall plant post pillar metal_grate metal chainlink "
            "car").split()


def floor(tris, keys):
    """The triangles that something can stand on, whichever way round their corners go."""
    across = np.cross(tris[:, 1, :3]-tris[:, 0, :3], tris[:, 2, :3]-tris[:, 0, :3])
    use = np.abs(across[:, 2]) > np.maximum(.01, .7*np.linalg.norm(across, axis=1))
    return tris[use], keys[use]


def cells(tris):
    """The triangles in each square of the map."""
    found = defaultdict(list)
    low, high = (pick(tris[:, :, :2], axis=1)//CELL for pick in (np.min, np.max))
    for i, (a, b) in enumerate(zip(low.astype(int).tolist(), high.astype(int).tolist())):
        if (b[0]-a[0]+1)*(b[1]-a[1]+1) > 4096:
            continue  # The sea, or the ground below the whole city.
        for x in range(a[0], b[0]+1):
            for y in range(a[1], b[1]+1):
                found[x, y].append(i)
    return found


def texels(texture):
    """A small copy of a picture in the brightness that the game shows at full light."""
    mip = next((i for i in range(len(texture.sizes)) if min(texture.width, texture.height) >> i <= TEXELS), 0)
    return np.asarray(texture.image(mip).convert("RGB").resize((TEXELS, TEXELS), Image.Resampling.BOX), np.float32)


def look_down(points, heights, tris, keys, textures):
    """What one sees from above, for each sector in rows from the left to the right: the key of a picture or 0, its colour there, and
    its height above the road in metres. tris has x, y, z, u, v, and how bright it is in red, green and blue for each corner."""
    size = len(points), len(ALONG), len(ACROSS)
    what, colour, high = np.zeros(size, np.uint32), np.zeros((*size, 3), np.float32), np.full(size, -np.inf, np.float32)
    near, small = cells(tris), {}
    flat = tris[:, :, 0]+1j*tris[:, :, 1]
    places = np.add.outer(np.array(ALONG), -1j*ACROSS).ravel()  # Ahead is real, and the left is up.
    for i, here in enumerate(points):
        there = points[(i+1) % len(points)]
        if abs(there-here) > 16:  # The seam of an open street.
            here, there = points[i-1], here
            here, there = there, 2*there-here
        way = (there-here)/abs(there-here)
        spots = here+places*way
        around = {(int(x//CELL), int(y//CELL)) for x, y in zip(spots.real, spots.imag)}
        rows = np.array(sorted({row for cell in around for row in near.get(cell, ())}), int)
        if not len(rows):
            continue
        a, b, c = ((flat[rows, k]-here)*way.conjugate() for k in range(3))
        area = ((b-a).conjugate()*(c-a)).imag
        good = np.abs(area) > 1e-4
        rows, a, b, c, area = rows[good], a[good], b[good], c[good], area[good]
        rest = places[None, :]-a[:, None]
        u = (rest.conjugate()*(c-a)[:, None]).imag/area[:, None]
        v = ((b-a).conjugate()[:, None]*rest).imag/area[:, None]
        inside = np.minimum(np.minimum(u, v), 1-u-v) >= -1e-4
        weights = np.stack((1-u-v, u, v), -1)
        level = heights[i]+(heights[(i+1) % len(points)]-heights[i])*places.real/8
        z = np.einsum("tsk,tk->ts", weights, tris[rows, :, 2])-level
        z[~inside | (z < BELOW) | (z > ABOVE)] = -np.inf
        best = z.argmax(0)
        sees = np.flatnonzero(np.isfinite(z.max(0))) if len(rows) else []
        for spot in sees:
            row = best[spot]
            key = int(keys[rows[row]])
            if key not in small:
                small[key] = texels(textures[key])
            s, t, *light = weights[row, spot]@tris[rows[row], :, 3:]
            at = divmod(int(spot), len(ACROSS))
            what[(i, *at)], high[(i, *at)] = key, z[row, spot]
            colour[(i, *at)] = np.clip(small[key][int(t % 1*TEXELS) % TEXELS, int(s % 1*TEXELS) % TEXELS]*light, 0, 255)
    return what, colour, high


def walls(points, heights, panels):
    """How many metres from the middle the first house or wall stands in each sector, on the left and on the right."""
    start, end, bottom, top = panels[:4]
    found = np.full((len(points), 2), np.inf)
    for i, here in enumerate(points):
        there = points[(i+1) % len(points)]
        way = there-here if abs(there-here) <= 16 else here-points[i-1]
        way /= abs(way)
        near = np.flatnonzero((np.abs((start+end)/2-here) < 2*REACH+np.abs(end-start)) & (bottom < heights[i]+1.5) & (top > heights[i]+2))
        a, b = ((z[near]-here)*way.conjugate() for z in (start, end))
        a, b = np.where(a.real > b.real, b, a), np.where(a.real > b.real, a, b)
        length = np.maximum(b.real-a.real, .01)
        ends = [a+(b-a)*np.clip((edge-a.real)/length, 0, 1) for edge in (0, 8)]
        here = (a.real < 7.9) & (b.real > .1)
        for side, sign in enumerate((1, -1)):
            away = [sign*z.imag for z in ends]
            use = here & (np.minimum(*away) > 0)
            if use.any():
                found[i, side] = np.minimum(*away)[use].min()
    return found


def surface(grid, pos, height):
    """The surface of the ground that is closest to this height, or none."""
    cell = int(pos.real//CELL), int(pos.imag//CELL)
    found = [(abs(level-height), piece[0] >> 8) for piece in grid.get(cell, ()) for level in convert.grounds_below({cell: [piece]}, pos)]
    kind = min(found, default=(0, 0))[1]
    return SURFACES[kind] if kind < len(SURFACES) else str(kind)


def read(data, number):
    """All that is known about what lies beside a course."""
    root = Path(data).resolve(strict=True)
    track = convert.source(number)[0]
    with (root/f"Tracks/TRACKB{track}.lzc").open("rb") as stream:
        raw = convert.unpack(stream.read(city.MAX_BYTES+1))
    points, _, heights, widths = convert.survey(raw, number, {})
    textures = city.TextureIndex(root, convert.world(track)).by_hash
    tris, keys, buildings = city._world(next(iter(textures.values())).raw, np.array(points), textures, lights=True)
    seen = look_down(points, heights, *floor(tris, keys), textures)
    wall = walls(points, heights, city._panels(tris[:, :, :5], keys, buildings))
    return points, heights, np.array(widths)/100, wall, seen, textures, convert.ground_grid(bytes(raw))[0]


def percent(counts, most=12):
    whole = sum(counts.values())
    return {name: round(100*count/whole, 1) for name, count in counts.most_common(most)} if whole else {}


def across(tally, most=4):
    """What lies so many metres beside the middle, in hundredths of all places there."""
    rows = defaultdict(Counter)
    for (band, name), count in tally.items():
        rows[band][name or "no floor"] += count
    return {f"{band} m": percent(rows[band], most) for band in sorted(rows)}


def facts(data, number, pictures=None):
    """What lies beside one course, in numbers, and how often each picture lies so many metres beside the middle."""
    points, heights, widths, wall, (what, colour, high), textures, grid = read(data, number)
    side = (ACROSS > 0).astype(int)
    edge, far = widths[:, None]+PAVED, np.minimum(wall, REACH)[:, side]
    away = np.abs(ACROSS)
    open_ground = np.broadcast_to(((away > edge) & (away < far))[:, None], what.shape)
    road = np.broadcast_to((away < widths[:, None])[:, None], what.shape)
    names = np.vectorize(lambda key: textures[key].name if key else "")
    kinds = Counter()
    for here, height, width in zip(points, heights, widths):
        kinds[surface(grid, here, height)] += 1
    free = np.maximum(np.minimum(wall, 99)-widths[:, None]-PAVED, 0)
    beside = Counter(names(what[open_ground & (what > 0)]).tolist())
    found = {}
    for name, share in percent(beside, 20).items():
        keys = [key for key, texture in textures.items() if texture.name == name]
        use = open_ground & np.isin(what, keys)
        found[name] = [share, *np.median(colour[use], axis=0).round().astype(int).tolist(), round(float(np.median(high[use])), 1)]
    if pictures:
        picture(what, colour, widths, wall).save(pictures/f"{number}.png")
    here = np.broadcast_to((away < np.minimum(far, NEAR))[:, None], what.shape)
    tally = Counter(zip(np.broadcast_to(away//BAND*BAND, what.shape)[here].astype(int).tolist(), names(what[here]).tolist()))
    return dict(course=number, sectors=len(points), half_widths=np.percentile(widths, (10, 50, 90)).round(1).tolist(),
                free_metres=np.percentile(free, (10, 25, 50, 75, 90)).round(1).tolist(),
                open_sides={f"over {metres} m": round(100*float((free > metres).mean()), 1) for metres in (1, 3, 6, 12, 24)},
                without_floor=round(100*float((what[open_ground] == 0).mean()), 1) if open_ground.any() else 0., beside=found,
                road=percent(Counter(names(what[road & (what > 0)]).tolist()), 16), surfaces=percent(kinds)), tally


def picture(what, colour, widths, wall, rows=800):
    """The course from above with its curves taken out, in columns from the left to the right. The edges of the road are yellow, the first
    walls are red, and it is twice as bright as in the game. What has no floor is violet."""
    size = len(ACROSS)
    flat = np.clip(2*colour, 0, 255).astype(np.uint8)
    flat[what == 0] = 60, 0, 60
    flat = flat.reshape(-1, size, 3)
    for i, (width, (left, right)) in enumerate(zip(widths, wall)):
        for at, mark in ((-width, (255, 220, 0)), (width, (255, 220, 0)), (-left, (255, 40, 40)), (right, (255, 40, 40))):
            if abs(at) < REACH:
                flat[len(ALONG)*i:len(ALONG)*(i+1), int(at+REACH)] = mark
    flat = flat[::-1]  # The start is at the bottom, and the way goes up.
    columns = -(-len(flat)//rows)
    page = Image.new("RGB", (columns*(2*size+30), 2*rows))
    draw = ImageDraw.Draw(page)
    for k in range(columns):
        part = flat[max(0, len(flat)-(k+1)*rows):len(flat)-k*rows]
        page.paste(Image.fromarray(part).resize((2*size, 2*len(part)), Image.Resampling.NEAREST), (k*(2*size+30)+30, 2*(rows-len(part))))
        for metre in range(0, 2*len(part), 100):
            draw.text((k*(2*size+30)+2, 2*rows-metre-12), str(k*2*rows+metre), fill="white")
    return page


def main():
    """Print the facts of each course, and then what all of them have in common."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True, help="the folder of the PC game. Nothing is written there")
    parser.add_argument("--courses", nargs="+", type=int, metavar="NUMBER", help="only these. 1000 more is the other direction")
    parser.add_argument("--pictures", type=Path, help="a new folder for a picture of each course from above. Keep it private")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    if args.pictures:
        args.pictures.mkdir()
    whole = Counter()
    with ProcessPoolExecutor(args.jobs) as pool:
        for row, tally in pool.map(partial(facts, args.data, pictures=args.pictures), args.courses or convert.COURSES):
            print(json.dumps(row), flush=True)
            whole += tally
    print(json.dumps(dict(all=across(whole, 8))))


if __name__ == "__main__":
    main()
