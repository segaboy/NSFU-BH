# SPDX-License-Identifier: Apache-2.0
"""Turn the decals of the PC game into the stickers of stickers.py, for the garage of the menu.

The player's own game data has a model for the places of each zone of a car, a list of makers, and for each of them three
pictures in white and three in black. How they are stored follows Michael Malura's re-nfsu, engine/assets/car_livery.cpp
and engine/scene/car_model.cpp, and what the shop has engine/game/livery_shop.cpp. See NOTICE. Changed for NSFU-BH: a
decal on the paint becomes part of the car's picture. For each of its texels, this finds the place on the decal that lies
above it. The ones on the windows stay models of their own, see kits.py.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path

import numpy as np
from PIL import Image

import bodywork
import car_art as art
from convert import require
from garage import digest, local
import kits
import shapes
import skins
import stickers
from textures import TextureIndex
import vinyls
import visuals

key = art.key
SCRIPTS = "decals.py", "stickers.py", "vinyls.py", "skins.py"  # Besides those of kits.py.
SLOTS = dict(zip(stickers.ZONES, (20, 21, 22, 23, 24, 25, 19)))
# The areas on a side of the car. A wide body has its own ones, four slots further on.
SIDES, BEYOND = {22: "LEFT_DOOR", 23: "RIGHT_DOOR", 24: "LEFT_QUARTER", 25: "RIGHT_QUARTER"}, 4
HOOD, BRANDS = 8, 58
SHAPE, NAME = key("SHAPE"), key("NAME")
FORMS = {key(name): name for name in stickers.FORMS}
# The makers that the shop of a career has without a contract, besides the one that built the car.
OFFERED = frozenset(map(key, ("ALPINE", "AUDIOBAHN", "KENWOOD", "ABS", "JSP", "EXTREMEDIMENSION", "PIAA", "EUROLITE", "PLASMAGLOW", "STREETGLOW", "TYC")))
SEEDS = {key("EXTREMEDIMENSION"): key("EXTRDIMENSION")}  # One maker has another name in the names of its parts.
REACH = .03                       # Metres between a decal and the paint below it at most.
APART = .1                        # What lies that far away belongs to another side of the car.
FINE = stickers.FINE


def makers(shared, cars):
    """All makers in the order of the game's list, and the names of the ones without any picture."""
    textures, brands, found, lost = TextureIndex(shared.data, ["Cars/TEXTURES.BIN"]), {}, [], []
    for part in shared.parts:
        if part.slot == BRANDS and NAME in part.more:
            black = part.key == kits.key_from("_BLACK_DECAL", SEEDS.get(part.brand, part.brand))
            brands.setdefault(part.brand, {}).setdefault(black, part)
    names = vinyls.named(next(iter(of.values())).name.split("(")[0] for of in brands.values())
    for name, (brand, of) in zip(names, brands.items()):
        pictures = []
        for black in (False, True):
            some = {} if black not in of else {form: textures.get(kits.key_from("_"+form, of[black].more[NAME])) for form in stickers.FORMS}
            pictures.append({form: np.asarray(picture) for form, picture in some.items() if picture is not None and np.asarray(picture)[:, :, 3].any()})
        if not any(pictures):
            lost.append(name)
            continue
        pictures = [pictures[0] or pictures[1], pictures[1] or pictures[0]]
        keys = tuple(of[black].key if black in of else 0 for black in (False, True))
        found.append(stickers.Maker(name, tuple(pictures), tuple(car for car in cars if key(art.MANUFACTURER[car]) == brand), brand in OFFERED, keys))
    require(found, "no decals in this game data")
    return found, lost


def zones(shared, car):
    """The parts with the places of each zone of a car, one for each of its layouts. The first one has fewer and larger places."""
    mine, found = key(car), {}
    for zone, slot in SLOTS.items():
        some = [part for part in shared.parts if part.slot == slot and part.car == mine and part.more.get(SHAPE) in FORMS]
        found[zone] = sorted(some, key=lambda part: "SMALL" in part.name.upper())
    return found


def wide(shared, car, number):
    """The part with the places of each zone on the sides of a wide body, as the game picks it, or None."""
    mine, found = key(car), {}
    for zone, slot in SLOTS.items():
        if slot in SIDES:
            some = [part for part in shared.parts if part.slot == slot+BEYOND and part.car == mine and part.more.get(SHAPE) in FORMS]
            name = f"WIDE{number}_DECAL_{SIDES[slot]}_RECT_MEDIUM"
            found[zone] = next((part for part in some if part.key == key(f"{car}_{name}") or part.name.upper().endswith(name)), None)
    return found


def faces(solid, number):
    """The corners of the triangles of one of the places of a zone. Its picture goes from 0 to 1 along both sides."""
    corners = solid.vertices[solid.faces[solid.faces[:, 4] == key(f"DUMMY_DECAL{number+1}"), :3]]
    if len(corners):
        corners["uv"] -= np.floor(corners["uv"].reshape(-1, 2).mean(0)+1e-6)
    return corners


# -------------------------------------------------------------- the paint

class Paint:
    """The painted faces of a car: their corners in space and on its skin, in texels."""
    def __init__(self, solids):
        corners = [solid.vertices[solid.faces[solid.faces[:, 3] == art.PAINT, :3]] for solid in solids]
        corners = np.concatenate(corners)
        require(len(corners), "a car without paint")
        self.points, self.normals, uv = (corners[name].astype(float) for name in ("p", "n", "uv"))
        self.texels = (uv-np.floor(uv.mean(1, keepdims=True)))*stickers.SIDE
        self.low, self.high = self.points.min(1), self.points.max(1)
        # One sample in the middle of each texel, for all sides of the car that share it.
        texel, point = [], []
        for corners, points in zip(self.texels, self.points):
            x, y, weights = shapes._inside(corners-.5, .1)
            texel.append(y % stickers.SIDE*stickers.SIDE+x % stickers.SIDE)
            point.append(weights @ points)
        self.texel, self.point = np.concatenate(texel), np.concatenate(point)
        self.used = np.zeros(stickers.SIDE**2, bool)
        self.used[self.texel] = True

    def near(self, points):
        """The faces around some points."""
        return np.flatnonzero((self.low < points.max(0)+REACH).all(1) & (self.high > points.min(0)-REACH).all(1))

    def samples(self, which):
        """The samples of some faces: their texels, their places in space and their normals. No two of them lie on the same spot."""
        spots, points, normals = [], [], []
        side = stickers.SIDE*FINE
        for i in which:
            x, y, weights = shapes._inside(self.texels[i]*FINE-.5, 1e-6)
            inside = (x >= 0) & (y >= 0) & (x < side) & (y < side)
            spots.append((y*side+x)[inside])
            points.append(weights[inside] @ self.points[i])
            normals.append(weights[inside] @ self.normals[i])
        spots, first = np.unique(np.concatenate(spots), return_index=True)
        y, x = np.divmod(spots, side)
        return y//FINE*stickers.SIDE+x//FINE, np.concatenate(points)[first], np.concatenate(normals)[first]


def above(points, normals, corners):
    """The spots of a decal that lie above some points of the paint, and which points have one."""
    spots, near = np.zeros((len(points), 2)), np.full(len(points), REACH)
    for p, n, uv in zip(*(corners[name].astype(float) for name in ("p", "n", "uv"))):
        a, b = p[1]-p[0], p[2]-p[0]
        normal = np.cross(a, b)
        size = normal @ normal
        if size < 1e-12:
            continue
        way = points-p[0]
        v, w = np.cross(way, b) @ normal/size, np.cross(a, way) @ normal/size
        height, spot = abs(way @ normal)/np.sqrt(size), np.column_stack((1-v-w, v, w)) @ uv
        # Two flat triangles leave a gap above a bend of the paint. The decal itself ends with its picture.
        mine = (np.minimum(np.minimum(v, w), 1-v-w) > -.02) & (abs(spot-.5) < .501).all(1) & (height < near) & (normals @ n.mean(0) > 0)
        near[mine], spots[mine] = height[mine], np.clip(spot[mine], 0, 1)
    return spots, near < REACH


def placed(paint, corners):
    """The Place of a decal on the skin, or None if there is no paint below it. Also returns how much of its texels another side of the car has."""
    which = paint.near(corners["p"].reshape(-1, 3)) if len(corners) else []
    if not len(which):
        return None, 0.
    texel, points, normals = paint.samples(which)
    spots, seen = above(points, normals, corners)
    if not seen.any():
        return None, 0.
    count = np.bincount(texel, minlength=stickers.SIDE**2)
    texel, spots = texel[seen], spots[seen]
    share = 1/count[texel]
    place = stickers.Place(*bled(texel, spots, share, paint.used))
    low, high = (edge(corners["p"].reshape(-1, 3), axis=0) for edge in (np.min, np.max))
    there = np.isin(paint.texel, place.texels)
    far = ((paint.point[there] < low-APART) | (paint.point[there] > high+APART)).any(1)
    return place, len(np.unique(paint.texel[there][far]))/len(place.texels)


def bled(texel, spots, share, used):
    """A sticker that ends with the paint goes on for one texel where the skin has nothing, for the samples between two of them."""
    order = np.argsort(texel, kind="stable")
    texel, spots, share = texel[order], spots[order], share[order]
    known, first, count = np.unique(texel, return_index=True, return_counts=True)
    pairs = []
    for x, y in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        column, row = known % stickers.SIDE+x, known//stickers.SIDE+y
        inside = np.flatnonzero((column >= 0) & (row >= 0) & (column < stickers.SIDE) & (row < stickers.SIDE))
        other = row[inside]*stickers.SIDE+column[inside]
        free = ~used[other] & ~np.isin(other, known)
        pairs.append((other[free], inside[free]))
    other, source = (np.concatenate(rows) for rows in zip(*pairs))
    if not len(other):
        return texel, spots, share
    ways = np.bincount(other)[other]
    sizes = count[source]
    take = np.repeat(first[source]-np.r_[0, np.cumsum(sizes)[:-1]], sizes)+np.arange(sizes.sum())
    return np.r_[texel, np.repeat(other, sizes)], np.vstack((spots, spots[take])), np.r_[share, share[take]/np.repeat(ways, sizes)]


# --------------------------------------------------------------- the cars

def convert_car(shared, car, names):
    """The stickers of a car as stickers.keep() takes them, and what they are like."""
    it, found = kits.Car(shared, car), zones(shared, car)
    stock = {kind: it.model(row[0]) for kind, row in it.offers.items()}
    stock = {kind: solid for kind, solid in stock.items() if solid is not None and (solid.faces[:, 3] == art.PAINT).any()}
    whole = Paint([*it.shell(), *stock.values()])
    places, twice, lost = {}, [0.], []
    for zone, layouts in stickers.LAYOUTS.items():
        paint = whole
        if zone == "hood" and "hood" in stock:  # Its decals are only for the hood that the car comes with, and cover nothing else.
            paint = Paint([stock["hood"]])
            paint.used, paint.texel, paint.point = whole.used, whole.texel, whole.point
        for part, (count, first) in zip(found[zone], layouts):
            solid = it.models.of(part)
            for number in range(count if solid is not None else 0):
                place, others = placed(paint, faces(solid, number))
                if place is not None:
                    places[first+number] = place, FORMS[part.more[SHAPE]]
                    twice.append(others)
    for body, part in enumerate(it.offers["body"][1:], 1):
        rest = [solid for kind, solid in stock.items() if kind not in shapes.OWN]
        paint = Paint([*it.shell([slot for slot in kits.FIXED if slot != kits.SIDES]), it.model(part), *rest])
        for zone, area in wide(shared, car, part.number).items():
            solid = None if area is None else it.models.of(area)
            there = [place for place, _ in (placed(paint, faces(solid, number)) for number in range(stickers.LAYOUTS[zone][-1][0]))
                     if place is not None] if solid is not None else []
            if not there:
                lost.append(f"wide body {body}, {zone}")
            # Its panels have one row of places. As in the other cars, the page can have one of them or two.
            for count, first in stickers.LAYOUTS[zone]:
                if count <= len(there) or first == stickers.LAYOUTS[zone][0][1]:
                    places.update({stickers.numbered(first+n, body): (place, FORMS[area.more[SHAPE]]) for n, place in enumerate(there[:count])})
    windows = [next((FORMS[part.more[SHAPE]] for part in found[zone] if part.model in it.models.places), None) for zone in stickers.ZONES[:2]]
    raw, rows = stickers.fitted(places, names)
    texels = [len(place.texels) for place, _ in places.values()]
    layouts = {zone: [[part.key, part.level == part.number == 0] for part in some] for zone, some in found.items()}
    return raw, rows, windows, layouts, dict(places=sum(number < stickers.USUAL for number in places), wide=sum(number >= stickers.USUAL for number in places),
                                             lost=lost, pieces=sum(len(row["pieces"]) for row in rows), windows=windows, texels=[min(texels, default=0), max(texels, default=0)],
                                             split=sum(len(place.pieces) > 1 for place, _ in places.values()), twice=round(100*max(twice), 1))


# ----------------------------------------------------------------- package

def job(data, cache, cars, car):
    """One car, for a process of its own."""
    library = visuals.Library(data, cache)

    def make():
        shared = kits.Shared(library.root)
        raw, rows, windows, layouts, facts = convert_car(shared, car, makers(shared, cars)[0])
        return dict(places=rows, windows=windows, layouts=layouts, facts=facts), [raw]
    rows, (raw,) = kits._kept(library, "decals-"+car, [car], make, SCRIPTS)
    return raw, rows["places"], rows["windows"], rows["layouts"], rows["facts"]


def write(package, data, jobs=1):
    """Put the decals into a v19 package with vinyls. Returns what the makers are like, and then each car."""
    root, data = Path(package).resolve(strict=True), Path(data).resolve(strict=True)
    require(not (root/stickers.FOLDER).exists(), "the package has its decals already")
    base = json.loads(local(root, "diagnostics/course.manifest.json").read_bytes())
    require(digest(local(data, visuals.STREAM).read_bytes()) == base["sha256"][visuals.STREAM],
            "select the game data that the package was built from")
    base = digest(local(root, "nsfu.images.json").read_bytes())
    require(skins.load(root, base), "a package needs the vinyls of vinyls.py before its decals")
    cars = json.loads(local(root, "garage/index.json").read_bytes())["cars"]
    with ProcessPoolExecutor(jobs) as pool:
        made = [pool.submit(job, data, root.parent/"art-cache", cars, car) for car in cars]
        found = {car: work.result() for car, work in zip(cars, made)}
    names, lost = makers(kits.Shared(data), cars)
    stickers.keep(root, base, names, {car: rows for car, (*rows, _) in found.items()})
    built = {car for maker in names for car in maker.cars}
    return dict(makers=len(names), pictures=stickers.rows(names)[1], colours=[sum(all(maker.steps) == plain for maker in names) for plain in (True, False)],
                offered=sum(maker.offered for maker in names), lost=lost, incomplete=[maker.name for maker in names if any(set(of) != set(stickers.FORMS) for of in maker.pictures)],
                cars_without_maker=[car for car in cars if car not in built]), \
        {car: dict(facts, megabytes=round(len(raw)/1e6, 1)) for car, (raw, *_, facts) in found.items()}


# ---------------------------------------------------------------- pictures

VIEWS = (195, 2.1, 1.6), (90, 1.1, 1.6), (270, 1.1, 1.6), (8, 2., 1.6)  # Degrees from behind, height of the eye, zoom.


def sheet(package, index, car):
    """A car from four sides: first with a frame on every place of each layout, then with some makers on them."""
    base = digest((package/"nsfu.images.json").read_bytes())
    kinds, _ = bodywork.load(package, base)[car]
    blocks = [shapes.unpack((package/bodywork.FOLDER/f"{parts[0]['sha256']}.bin").read_bytes()) for parts in kinds if parts[0]["sha256"]]
    lines = (package/skins.FOLDER/f"{skins.load(package, base)[car]['lines']}.bin").read_bytes()
    of, count = index["cars"][car], len(index["makers"])
    raw = (package/stickers.FOLDER/f"{of['sha256']}.bin").read_bytes() if of["sha256"] else b""
    windows = (package/stickers.FOLDER/f"{index['windows']}.bin").read_bytes() if index["windows"] else b""
    steps, rows = stickers.steps((255, 203, 69)), []

    def chosen(which, n):
        """The number of a picture and its colours: a frame, or another maker for each place, in black on light paint and in white on windows."""
        if which < 0:
            return 0, steps
        maker, black = index["makers"][(which*37+n*7) % count], int(which % 2 == 0 and n < stickers.PLACES)
        return maker["rows"][black], np.array(maker["colours"][black])

    for which in (-1, 0, 1, 2):
        skin = skins.mixed(vinyls.PAINT if which % 2 == 0 else (40, 44, 52), [(lines, vinyls.COLOURS)])
        for zone in stickers.LAYOUTS.values():
            some, first = zone[which % len(zone)]
            for n in range(first, first+some):
                row, colours = chosen(which, n)
                place = of["places"][n]
                skin = stickers.stuck(skin, place["pieces"], raw[place["at"]+row*place["bytes"]:], colours)
        for n, form in enumerate(of["windows"]):
            if form is not None:
                row, colours = chosen(which, stickers.PLACES+n)
                at = (index["forms"].index(form)*index["rows"]+row)*stickers.PANE
                blocks[0] = shapes.glazed(blocks[0], n, stickers.pane(windows[at:at+stickers.PANE], colours))
        rows.append(np.hstack([shapes.picture(blocks, turn, (480, 300), eye, 6., zoom, skin=skin) for turn, eye, zoom in VIEWS]))
    return np.vstack(rows)


def draw(folder, package, car):
    index = stickers.load(package, digest((package/"nsfu.images.json").read_bytes()))
    Image.fromarray(sheet(package, index, car)).save(Path(folder)/f"{car}.png")


def catalogue(index, package, across=4):
    """All pictures for the windows, in white and in black."""
    windows, tiles = (package/stickers.FOLDER/f"{index['windows']}.bin").read_bytes(), []
    for form in range(len(index["forms"])):
        for maker in index["makers"]:
            for row, colours in zip(maker["rows"], maker["colours"]):
                texels = stickers.pane(windows[(form*index["rows"]+row)*stickers.PANE:][:stickers.PANE], np.array(colours))
                rgb = np.stack([(texels >> shift & 31)*255//31 for shift in (10, 5, 0)], -1)
                tiles.append(np.pad(np.where(texels[:, :, None] >= 0x8000, rgb, (90, 110, 130)), ((2, 2), (2, 2), (0, 0))))
    tiles += [np.zeros_like(tiles[0])]*(-len(tiles) % across)
    return np.vstack([np.hstack(tiles[i:i+across]) for i in range(0, len(tiles), across)]).astype(np.uint8)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, type=Path, help="a v19 package with a garage, body parts and vinyls")
    parser.add_argument("--data", required=True, type=Path, help="the folder with the PC game's data")
    parser.add_argument("--jobs", type=int, default=min(6, os.cpu_count()), help="cars to convert at the same time")
    parser.add_argument("--pictures", type=Path, help="a new folder for pictures of every car with its decals")
    args = parser.parse_args()
    found, cars = write(args.package, args.data, args.jobs)
    for car, facts in cars.items():
        print(json.dumps(dict(car=car, **facts)))
    print(json.dumps(found))
    if args.pictures:
        package = args.package.resolve()
        args.pictures.mkdir(parents=True)
        index = stickers.load(package, digest((package/"nsfu.images.json").read_bytes()))
        if index["windows"]:
            Image.fromarray(catalogue(index, package)).save(args.pictures/"makers.png")
        with ProcessPoolExecutor(args.jobs) as pool:
            list(pool.map(draw, *zip(*[(args.pictures, package, car) for car in cars])))


if __name__ == "__main__":
    main()
