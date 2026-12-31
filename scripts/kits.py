# SPDX-License-Identifier: Apache-2.0
"""Turn the body parts of the PC game's cars into the blocks of shapes.py, for the garage of the menu.

The player's own game data has a list of parts with their models. How it is stored follows Michael Malura's
re-nfsu, engine/assets/car_parts.cpp, what the shop has for a car engine/game/parts_shop.cpp, and how a car is
put together engine/scene/car_model.cpp. See NOTICE. Changed for NSFU-BH: a part gets fewer triangles and one
small texture. A wheel becomes a picture of its rim on four rings, because its spokes would take too many. The
places for decals on both windows become two strips, and decals.py has what the player can put there. A wide body
is one block with the rest of the shell, in the place of the usual one.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import struct

import numpy as np
from PIL import Image

import bodywork
import car_art as art
import convert
from convert import require
from garage import digest, local
import looks
import mesh
import shapes
import stickers
from textures import TextureIndex
import visuals

key = art.key
RECORD = struct.Struct("<4I3BxI4xH2x4I")  # Name, car, part, brand, slot, level, number, attributes, models.
GLOBAL = "Global/GLOBALB.BUN"
# The slot of each kind of block. The rest of the car stays as it is: shell, mirrors, sides, boot and engine.
SLOTS = {"front bumper": 1, "rear bumper": 2, "skirts": 10, "hood": 8, "roof scoop": 7, "spoiler": 11, "headlights": 13,
         "taillights": 14, "rims": 17, "exhaust": 15}
FIXED = 0, 3, 4, 5, 9, 12
WIDE, SIDES = 6, 5                # A wide body has its own sides, and what shapes.OWN says.
RIM_BRANDS = 118                  # The slot that has the names of the makers of rims.
BEST = 4                          # Parts of this level are single prizes, which the shop never offers. They come last.
HATCHBACKS = 0, 1, 5              # Numbers of the cars that are too short for the spoilers of one brand.
TEXTURE, TYRE = key("TEXTURE_NAME"), key("OUTER_RADIUS")
TYRES = 0xdc                      # Where the row of a car has the size of its tyres.
PLATE = "LICENSE_PLATE_STYLE01_A"
PIPES = [key(name) for name in ("LEFT_EXHAUST", "RIGHT_EXHAUST", "CENTRE_EXHAUST", "EXHAUST", "EXHAUST_LEFT", "EXHAUST_RIGHT")]
PLATES = [key(name) for name in ("REAR_LICENSE_PLATE", "LICENSE_PLATE_REAR")]
METALS = "CHROME", "MAG", "METAL", "ALUM", "STEEL", "SILVER", "EXHAUST_TIP"  # In the names of materials.
KNOWN = {art.PAINT, art.GLASS, art.BADGE, art.UNDER, art.CHROME, art.MIRROR, art.TIRE, art.PLATE, art.DECAL, art.BORDER}
NOTHING = 0
OTHER = -100                      # Materials of a single part count down from here.
# Points and faces of each kind of part. All blocks of a car together may have about 1,250 points and 2,300
# records in a race, and 1,400 and 3,400 in the showroom. See docs/bodywork.md for what they cost.
BUDGET = {"body": (510, 860), "front bumper": (125, 210), "rear bumper": (125, 210), "skirts": (56, 84), "hood": (64, 96),
          "roof scoop": (40, 60), "spoiler": (72, 114), "headlights": (30, 38), "taillights": (30, 38), "exhaust": (26, 44)}
ROOF = .15                        # The most of the budget of body and roof that the roof gets.
ABOVE = tuple((angle, 2.7, 7.2) for angle in range(0, 360, 40))  # The hood and the roof in the showroom.
SEAM = .015                       # Parts meet where their borders are this close, in metres.
APART, LAMPS, SPECK = .1, .04, 2e-4  # A piece that touches nothing else stays if it is this long in metres, one of a light with less, and this large.
LEAST = 5                         # A face in fewer of nine samples of a pixel does not show in a race.
# From where the pictures of a kind of part are taken: degrees from behind, height of the eye, zoom.
VIEWS = {"body": (30, 1.5, 1.2), "front bumper": (205, 1.2, 1.5), "rear bumper": (25, 1.2, 1.5), "skirts": (115, 1.2, 1.3), "hood": (205, 2.1, 1.2),
         "roof scoop": (205, 2.1, 1.2), "spoiler": (30, 1.9, 1.5), "headlights": (200, 1.3, 1.7), "taillights": (15, 1.3, 1.7), "rims": (100, .8, 1.5),
         "exhaust": (12, .9, 1.9)}
WINDOWS = 20, 21                  # The slots of the places for a decal on the windshield and on the rear window.
SHAPE, FORMS = key("SHAPE"), {key(name): name for name in stickers.FORMS}
RINGS = 14                        # Corners of a wheel.
WIDTH = .184                      # The width in metres that the models of all wheels have.
SPOILER, TIP = (shapes.polygons.MATERIALS.index(name) for name in ("spoiler", "pipe"))
DISC = .075                       # How far behind the outer side of a wheel its brake disc stands, in metres.


@dataclass(frozen=True)
class Part:
    """One row of the list. more has its attributes, models the keys of its four levels of detail."""
    name: str
    car: int
    key: int
    brand: int
    slot: int
    level: int
    number: int
    more: dict
    models: tuple

    @property
    def model(self):
        """The most detailed one. Names of parts are not unique, their models are."""
        return self.models[0] or self.models[1]


def listed(raw):
    """All parts in an unpacked GLOBALB.BUN."""
    boxes, count = looks.boxes(raw)
    require(0x34606 in boxes, "the parts have no names")
    names, found = boxes[0x34606], []
    for i in range(count):
        name, car, part, brand, slot, level, number, first, more, *models = RECORD.unpack_from(boxes[0x34604], i*RECORD.size)
        require(name < len(names), "a part has its name outside of the list")
        text = names[name:names.find(b"\0", name)].decode("latin-1")
        found.append(Part(text, car, part, brand, slot, level, number, looks.attributes(boxes, first, more), tuple(models)))
    return found


def offers(parts, car, number, tyre):
    """The parts of each kind that the original's shop has for a car: first the one that the car comes with."""
    mine = key(car)
    found = {"body": [None, *sorted((part for part in parts if part.slot == WIDE and part.car == mine), key=lambda part: part.number)]}
    for kind, slot in SLOTS.items():
        own = [part for part in parts if part.slot == slot and part.car == mine]
        stock = [part for part in own if part.level == part.number == 0]
        require(len(stock) <= 1, f"{car} comes with several parts of the kind {kind}")
        if kind == "rims":
            own += [part for part in parts if part.slot == slot and part.car == key("WHEELS") and part.more.get(TYRE) == tyre]
        if kind == "exhaust":
            own += [part for part in parts if part.slot == slot and part.car == key("EXHAUST")]
        short = kind == "spoiler" and number in HATCHBACKS
        found[kind] = [stock[0] if stock else None, *(part for part in own if 1 <= part.level <= BEST and
                                                      not (short and part.brand == key("NOHATCHBACK")))]
    # One maker of rims after the other, as in the shop.
    makers = [part.key for part in parts if part.slot == RIM_BRANDS]
    found["rims"][1:] = sorted(found["rims"][1:], key=lambda part: makers.index(part.brand) if part.brand in makers else len(makers))
    return {kind: [row[0], *sorted(row[1:], key=lambda part: part.level == BEST)] for kind, row in found.items()}



class Models:
    """The solids of a geometry file by their keys. Each is read when a part needs it."""
    def __init__(self, data, name):
        self.raw = art.source(data, name)
        self.places = {place: sub for place, _, sub in art._headers(self.raw)}

    def of(self, part):
        """The model of a part, or None if the game draws nothing for it."""
        for model in part.models[:2]:
            if model in self.places:
                solid = art._read_solid(self.raw, self.places[model])
                return art.Solid(solid.vertices.copy(), solid.faces.copy(), solid.markers)
        return None


class Shared:
    """What the parts of all cars have in common."""
    def __init__(self, data):
        self.data, raw = data, art.source(data, GLOBAL)
        self.raw, self.parts, self.materials = raw, listed(raw), looks.materials(raw)
        self.names = looks.boxes(raw)[0][0x34606]
        gloss = [of["front"].max() for of in self.materials.values() if "PAINT" in of["name"]]
        self.gain = 1/max([*gloss, 1e-3]) if gloss else 1.

    def text(self, offset):
        """What an attribute with the place of a text says."""
        return self.names[offset:self.names.find(b"\0", offset)].decode("latin-1")


class Look:
    """What the faces of one part are made of.

    The materials that every car has keep their colours of mesh.py. Any other one shows its own texture.
    """
    def __init__(self, shared, textures, images, lights=None):
        self.shared, self.textures, self.images = shared, textures, dict(images)
        self.lights, self.covers, self.lit, self.plain, self.stuff, self.ids = {}, set(), {}, {}, {}, {}
        self.masks, self.shares, self.tips, self.dark, self.housing = {}, {}, set(), {}, set()
        for kind, base in (lights or {}).items():
            on = key_from("_ON", base)
            self.lights.update({key_from(side, base): on for side in ("_LEFT", "_RIGHT")})
            self.lights[key_from("_CENTRE", base)] = key_from("_OFF", base)
            self.covers |= {key_from("_GLASS"+side, base) for side in ("_LEFT", "_RIGHT", "_CENTRE")}
            self.dark.update({key_from(side, base): key_from("_OFF", base) if kind == art.LAMP else on for side in ("_LEFT", "_RIGHT", "_CENTRE")})
            self.lit[on] = kind
            self.plain[key_from("_OFF", base)] = kind
            image = textures.get(on)
            if image is not None:
                self.images[kind] = np.asarray(image)

    def house(self, solid):
        """What surrounds the lamps of some lights names their picture as well, with a dark material. That does not shine, unless
        nothing on this light is a lamp by the name of its material."""
        pairs = [(material, texture) for material, texture in np.unique(solid.faces[:, 3:], axis=0).tolist()
                 if texture in self.lights or texture in self.plain or texture in self.lit]
        lamps = {pair for pair in pairs if "LIGHT" in self.shared.materials.get(pair[0], {}).get("name", "")}
        self.housing |= set(pairs)-lamps if lamps else set()

    def of(self, material, texture, cover=True):
        """The number of a material with a texture. With cover, glass before a light is left out."""
        pair = material, texture, cover
        if pair not in self.ids:
            self.ids[pair] = self._new(material, texture, cover)
        return self.ids[pair]

    def _new(self, material, texture, cover):
        # Most lights name a side, and the game fills in the picture. A light that names the dark one itself has no other.
        kind, image, around = self.plain.get(texture), self.textures.get(texture), (material, texture) in self.housing
        if kind is not None and image is not None and kind not in self.ids.values() and not around:
            self.images[kind] = np.asarray(image)
            self.lit[texture] = kind
        texture = (self.dark if around else self.lights).get(texture, texture)
        name = self.shared.materials.get(material, {}).get("name", "")
        if texture in self.covers or texture in DUMMIES or "LIGHTGLASS" in name:
            return NOTHING
        if material == art.PAINT:
            return art.PAINT
        if texture in self.lit and self.lit[texture] in self.images and not around:
            return self.lit[texture]
        if material in (art.LENS, art.CLEAR):
            return NOTHING if cover else art.GLASS
        if material in KNOWN and (material in (art.GLASS, art.CHROME, art.MIRROR, art.BORDER) or (material in self.images and not around)):
            return material
        number, facts = OTHER-len(self.stuff), self.shared.materials.get(material)
        tint = np.full(3, .5) if facts is None else np.clip((facts["side"]+facts["front"])/2*self.shared.gain, .04, 1.2)
        self.stuff[number] = self.picture(texture), tint, any(word in name for word in METALS)
        if texture in self.masks:
            self.shares[number] = self.picture(self.masks[texture])
        if "EXHAUST_TIP" in name:
            self.tips.add(number)
        return number

    def picture(self, texture):
        """The texels of a texture, or None if the game data has none with this key."""
        found = self.textures.get(texture)
        return None if found is None else np.asarray(found)

    def colour(self, mat, points, normals, uv):
        """The colour of samples on the surface, as shapes.block() wants it."""
        rgb, opaque = mesh._surface_colour(self.images, mat, points, normals, uv)
        for number, (image, tint, metal) in self.stuff.items():
            use = mat == number
            if not use.any():
                continue
            up = normals[use, 2:3]
            own = np.full((use.sum(), 3), 150.)
            if image is not None:
                texel = art._sample(image, uv[use])
                own = texel[:, :3]*texel[:, 3:]/255      # What lies behind a grille is dark.
            rgb[use] = 10+own*tint*(.72+.3*up if metal else .38+.2*np.maximum(up, 0))
        return np.clip(rgb, 0, 255), opaque

    def share(self, mat, uv):
        """How much of samples on a rim takes the paint for rims. The game has it in the upper four bits of a mask."""
        found = np.zeros(len(mat))
        for number, image in self.shares.items():
            use = mat == number
            if image is not None and use.any():
                found[use] = (art._sample(image, uv[use])[:, 2].astype(int) >> 4)/15
        return found

    def roles(self, mat):
        """How each face takes the light. The tip of an exhaust can have a paint of its own."""
        found = mesh._roles(mat)
        for number, (_, _, metal) in self.stuff.items():
            if metal:
                found[mat == number] = TIP if number in self.tips else 3
        return found


def key_from(suffix, base):
    return convert.solid_key(suffix.encode("ascii"), base)


DUMMIES = {key(f"DUMMY_DECAL{i}") for i in range(1, 9)}


def corners(solid, look, turn=None, place=(0, 0, 0), cover=True):
    """The faces of a solid as a surface needs them: their corners and materials."""
    pairs, which = np.unique(solid.faces[:, 3:], axis=0, return_inverse=True)
    mat = np.array([look.of(int(material), int(texture), cover) for material, texture in pairs])[which.reshape(-1)]
    found = solid.vertices[solid.faces[mat != NOTHING, :3]]
    if turn is not None:
        found["p"], found["n"] = found["p"] @ turn, found["n"] @ turn
    found["p"] += place
    return found, mat[mat != NOTHING]


def surface(*pieces):
    """One surface out of several solids, in metres and in the axes of the car. None if there is nothing."""
    points, mat = (np.concatenate(rows) for rows in zip(*pieces))
    if not len(mat):
        return None
    # What sticks to the paint would lie in it otherwise.
    for material, away in ((art.BADGE, .006), (art.PLATE, .009)):
        points["p"][mat == material] += points["n"][mat == material]*away
    return mesh._weld(points, mat)


def marked(solids, names):
    """The markers with these names in the first solid that has some."""
    for solid in solids:
        found = [matrix for name in names for matrix in solid.markers.get(name, ())]
        if found:
            return found
    return []


# ----------------------------------------------------------------- wheels

def brakes(x, y):
    """The brake disc and its caliper, seen from the side. x and y begin at the axle, and one is the edge of the rim.

    Returns their colours, how much of each sample is the paint of the caliper, and where there is one of the two.
    """
    away, angle = np.hypot(x, y), np.degrees(np.arctan2(y, x))
    grey = 64+20*np.cos(np.radians(2*angle+50))
    inside = np.minimum(np.minimum(away-.5, .86-away)/.06, (34-abs(angle))/6)
    caliper = inside > 0
    return (np.where(caliper, 34, grey)[:, None]*[1, 1.01, 1.05], np.where(caliper, .72+.28*np.clip(inside, 0, 1), 0),
            caliper | ((away > .26) & (away < .8)))


def rim(solid, look, base=None):
    """A wheel as rings around its axle and a page with the picture of its rim. base is the name of its textures, if one can paint it.

    Returns the distances from the axle of the tyre, of the edge of the rim and of its middle, how deep each of
    them and the back of the tyre lie behind the outer side, the page, and the shapes.shares() of it.
    """
    if base is not None:
        look.masks = {key_from("_WHEEL", base): key_from("_WHEEL_INNER_MASK", base)}
    # Behind it, a black disc closes the arch. That is larger than the tyre, and the car has its own dark there.
    points, mat = corners(art.Solid(solid.vertices, solid.faces[solid.faces[:, 3] != art.WHEEL_BACK], solid.markers), look)
    require(len(mat), "a wheel without faces")
    middle = (points["p"].reshape(-1, 3).max(0)+points["p"].reshape(-1, 3).min(0))/2
    across = points["p"]-middle*[1, 0, 1]
    radius = np.hypot(across[:, :, 0], across[:, :, 2]).max()
    require(.15 < radius < .6, "a wheel of an odd size")
    # The side of the wheel seen from far away. The nearest sample to its outer side counts.
    scale = (art.HEIGHT/2-1)/radius
    screen = np.dstack((art.WIDTH/2+across[:, :, 0]*scale, art.HEIGHT/2-across[:, :, 2]*scale, np.ones(across.shape[:2])))
    pixel, face, weights, _ = art._fragments(screen.reshape(-1, 3), np.arange(3*len(mat)).reshape(-1, 3))

    def blend(name):
        return np.einsum("ni,nij->nj", weights, points[name][face].astype(float))

    deep = blend("p")[:, 1]
    order = np.lexsort((-face, deep, pixel))
    rgb, opaque = look.colour(mat[face], blend("p"), mesh._unit(blend("n")), blend("uv"))
    order = order[opaque[order]]
    first = order[np.unique(pixel[order], return_index=True)[1]]
    x, y = (pixel[first] % (art.WIDTH*art.SAMPLES)+.5)/art.SAMPLES, (pixel[first]//(art.WIDTH*art.SAMPLES)+.5)/art.SAMPLES
    x, y = (x-art.WIDTH/2)/(art.HEIGHT/2-1), (y-art.HEIGHT/2)/(art.HEIGHT/2-1)
    away, deep, rubber = np.hypot(x, y), deep[first]-points["p"][:, :, 1].min(), mat[face[first]] == art.TIRE
    spokes = look.roles(mat)[face[first]] == 3
    # Deep inside, and on what turns away from the viewer, there is less light.
    facing = np.abs(mesh._unit(blend("n"))[first, 1])
    shade = np.where(rubber, 1, (.45+.55*facing)*np.clip(1-(deep-.02)/.16, .25, 1))
    rgb = rgb[first]*shade[:, None]
    edge = next((r for r in np.arange(.5, .93, .01) if rubber[away > r].mean() > .9), .72) if rubber.any() else .72

    def depth(low, high, what):
        use = (away >= low) & (away <= high) & what
        return float(np.median(deep[use])) if use.any() else 0.

    back = points["p"][:, :, 1][np.hypot(across[:, :, 0], across[:, :, 2]) > .8*radius]
    rings = [(radius, float(back.max()-points["p"][:, :, 1].min())), (radius, depth(.95, .995, rubber | ~rubber)),
             (edge*radius, depth(.9*edge, edge, ~rubber)), (.55*edge*radius, depth(.35*edge, .7*edge, spokes if spokes.any() else ~rubber))]
    # Where one can look through the rim, the brake shows.
    wide = art.WIDTH*art.SAMPLES
    nearest_at = np.full(wide*art.HEIGHT*art.SAMPLES, np.inf)
    nearest_at[pixel[first]] = deep
    every = np.arange(len(nearest_at))
    across = [((at+.5)/art.SAMPLES-size/2)/(art.HEIGHT/2-1)/edge for at, size in ((every % wide, art.WIDTH), (every//wide, art.HEIGHT))]
    behind, whole = brakes(*across), deep <= DISC
    # Beside the brake it is dark in there.
    dark = ~behind[2] & np.isinf(nearest_at) & (np.hypot(*across) < 1)
    behind[0][dark] = 0
    use = behind[2] & (nearest_at > DISC) | dark
    whole |= ~behind[2][pixel[first]]
    return (rings, *_page(*(np.r_[at[whole]/edge, more[use]] for at, more in zip((x, y), across)), edge,
                          np.concatenate((rgb[whole], behind[0][use])),
                          np.r_[look.share(mat[face[first]], blend("uv")[first])[whole], np.zeros(use.sum())],
                          np.r_[np.zeros(whole.sum()), behind[1][use]]))


PAGE = shapes.PAGES["rims"][0]
CORNER = 16                       # Texels of the squares in the corners of the page, which no rim covers.


def _page(x, y, edge, rgb, share, paint):
    """The picture of a rim, and the shapes.shares() of it for its own paint and the one of the caliper behind it.

    The corners have the tread and the side of the tyre, and the rim while it turns.
    """
    away, values = np.hypot(x, y)*edge, np.column_stack((rgb, share, paint))

    def spread(at, count, values):
        """The mean of all samples at each place. An empty one takes its neighbour's."""
        total, number = np.zeros((count, values.shape[1])), np.zeros(count)
        np.add.at(total, at, values)
        np.add.at(number, at, 1)
        known = np.flatnonzero(number)
        require(len(known), "an empty picture of a wheel")
        filled = known[np.abs(np.arange(count)[:, None]-known).argmin(1)] if count < 100 else np.arange(count)
        return total[filled]/np.maximum(number[filled], 1)[:, None]

    half = PAGE/2
    at = np.floor(np.column_stack((x, y))*(half-2)+half).astype(int)
    inside = ((at >= 0) & (at < PAGE)).all(1)
    page = spread(at[inside] @ [1, PAGE], PAGE*PAGE, values[inside]).reshape(PAGE, PAGE, 5)

    def around(low, high):
        """What passes at each distance from the axle when the wheel turns, from low to high. The caliper stands still."""
        use = (away >= low) & (away < high) & (paint == 0)
        steps = np.clip(((away[use]-low)/(high-low)*(CORNER-3)).astype(int), 0, CORNER-4)
        return np.pad(spread(steps, CORNER-3, values[use]), ((1, 2), (0, 0)), "edge")

    tread = np.full((CORNER, CORNER, 3), 23.)
    tread[:, 3:13:3] = 9
    tread[4:6, 1:15] = tread[11:13, 1:15] = 13
    page[:CORNER, :CORNER] = np.dstack((tread, np.zeros((CORNER, CORNER, 2))))
    page[:CORNER, -CORNER:] = around(edge, .995)[:, None]
    page[-CORNER:, :CORNER] = around(0, edge)[:, None]
    return (mesh._encode(np.clip(page[:, :, :3], 0, 255).reshape(-1, 3), np.ones(PAGE*PAGE, bool)).reshape(PAGE, PAGE),
            shapes.shares(page[:, :, 3], page[:, :, 4]))


def wheels(rings, mounts):
    """All four wheels of a car. Returns the surface, which faces a race shows, their charts and their places on the page.

    In a race the rim is a blur. The sharp one lies on it for the showroom, where the wheels stand. The calipers are to
    the right in its picture. On half of the wheels it stands on its head, so they are behind the front axle and before
    the rear one on both sides.
    """
    turn = 2*np.pi*(np.arange(RINGS)+.5)/RINGS
    onward = np.roll(np.arange(RINGS), -1)
    zigzag = [i//2 if i % 2 == 0 else RINGS-1-i//2 for i in range(RINGS)]
    fan = np.array([zigzag[i:i+3] for i in range(RINGS-2)])
    first, last, edge = CORNER-2., 1.5, rings[2][0]

    def band(inner, outer):
        a, b = inner*RINGS+np.arange(RINGS), outer*RINGS+np.arange(RINGS)
        return np.concatenate((np.column_stack((a, b, b[onward])), np.column_stack((a, b[onward], a[onward]))))

    points, faces, mat, normals, near, label, spots = [], [], [], [], [], [], []
    for number, mount in enumerate(mounts):
        hub, width, track = mount[:3], mount[5] or WIDTH, mount[7]
        side = 1 if track >= 0 else -1
        place = np.array([[(hub[0]+r*np.cos(a), track-side*deep*width/WIDTH, hub[2]+r*np.sin(a)) for a in turn] for r, deep in rings])
        around = np.column_stack((np.cos(turn), np.zeros(RINGS), np.sin(turn)))
        out = np.array([0, side, 0])
        # The metal leans outward a little, so that the lights run over it. A flat disc would take one of them as a whole.
        dish = np.array([.5*r/edge*around+out for r, _ in rings])
        # The places of the corners on the page: the tread runs to and fro, so that it closes.
        wave = np.where(np.arange(RINGS) % 2, first, last)
        over = 1 if (side > 0) == (hub[0] > 0) else -1
        flat = np.stack([PAGE/2+over*(PAGE/2-2)*r/edge*np.column_stack((-side*np.cos(turn), -np.sin(turn))) for r, _ in rings])
        blur = np.stack([np.tile((8., PAGE-CORNER+last+(first-last)*min(1, r/edge)), (RINGS, 1)) for r, _ in rings])
        rubber = np.stack([np.tile((PAGE-8., y), (RINGS, 1)) for y in (first, first, last, last)])
        tread = np.stack([np.column_stack((np.full(RINGS, x), wave)) for x in (last, first, last, last)])
        black = np.full((4, RINGS, 2), 6.5)
        rows = ((band(0, 1), art.TIRE, around[None]+0*place, True, tread), (band(1, 2), art.TIRE, .35*around+out+0*place, True, rubber),
                (np.concatenate((band(2, 3), 3*RINGS+fan)), mesh.WHEEL_METAL, dish, True, blur),
                (np.concatenate((band(2, 3), 3*RINGS+fan)), mesh.WHEEL_METAL, dish, False, flat),
                (fan, art.TIRE, 0*place-out, False, black))
        for kind, (row, material, normal, race, spot) in enumerate(rows):
            points_before = number*4*RINGS
            faces.append(row+points_before)
            mat.append(np.full(len(row), material))
            normals.append(mesh._unit(normal.reshape(-1, 3))[row])
            near.append(np.full(len(row), race))
            label.append(np.full(len(row), 5*number+kind))
            spots.append(spot.reshape(-1, 2)[row])
        points.append(place.reshape(-1, 3))
    faces, normals = np.concatenate(faces), np.concatenate(normals)
    found = mesh.Surface(np.concatenate(points), faces, np.concatenate(mat), np.zeros((len(faces), 3, 2)), normals)
    return found, np.concatenate(near), np.concatenate(label), np.concatenate(spots)


def further(mounts, front, rear):
    """The same wheels with more metres between those on the left and those on the right."""
    found = np.array(mounts, float)
    found[:, 7] += np.sign(found[:, 7])*np.where(found[:, 0] > 0, front, rear)
    return found


# ------------------------------------------------------------------- cars

def nearest(points, lines):
    """The place on some lines that is nearest to each point, and how far away it is. A line has two ends."""
    start, along = lines[:, 0], lines[:, 1]-lines[:, 0]
    t = np.einsum("pli,li->pl", points[:, None]-start, along)/np.maximum(mesh._dot(along, along), 1e-12)
    places = start+np.clip(t, 0, 1)[:, :, None]*along
    away = mesh._length(points[:, None]-places)
    best = away.argmin(1)
    return places[np.arange(len(points)), best], away[np.arange(len(points)), best]


def distance(points, surface):
    """How far each point is from a surface."""
    corners = surface.xyz[surface.faces]
    along = np.roll(corners, -1, axis=1)-corners
    normal = mesh._unit(np.cross(along[:, 0], along[:, 1]))
    away = nearest(points, np.stack((corners, corners+along), 2).reshape(-1, 2, 3))[1]
    over = points[:, None]-corners[:, 0]
    inside = np.all([np.einsum("pfi,fi->pf", points[:, None]-corners[:, i], np.cross(normal, along[:, i])) >= 0 for i in range(3)], axis=0)
    return np.minimum(away, np.where(inside, np.abs(np.einsum("pfi,fi->pf", over, normal)), np.inf).min(1))


def borders(surface):
    """The edges where a surface ends, as pairs of its points, and which edges of its faces they are."""
    pairs, index, count = np.unique(mesh._edges(surface.faces), axis=0, return_inverse=True, return_counts=True)
    return pairs[count == 1], (count == 1)[index.reshape(-1)]


class Seams:
    """The lines along which the parts of a car meet.

    Each part gets its triangles without the others. Where two of them meet, both need the same line afterwards,
    or one could look through the car. The first part of each kind sets it, and the later ones follow.
    """
    def __init__(self, first):
        self.lines = {kind: surface.xyz[borders(surface)[0]] for kind, surface in first.items()}
        self.after = {}

    def join(self, kind, surface, without=()):
        """Move the border of a part to where the ones beside it are now. Returns its edges on a line. No car has it together with
        the kinds in without."""
        pairs, ends = borders(surface)
        points, on = np.unique(pairs), np.zeros(len(surface.xyz), bool)
        moved = np.zeros(len(points), bool)
        for other, lines in self.lines.items():
            if not len(points) or not len(lines) or other in without:
                continue
            here = nearest(surface.xyz[points], lines)[1] < SEAM
            if other != kind:
                on[points[here]] = True
            if other in self.after:
                place, away = nearest(surface.xyz[points], self.after[other])
                here &= ~moved & (away < 4*SEAM)
                surface.xyz[points[here]] = place[here]
                moved |= here
        return ends & on[mesh._edges(surface.faces)].all(1)

    def set(self, kind, surface):
        """The first part of a kind has its final form."""
        self.after[kind] = surface.xyz[borders(surface)[0]]


def budgets(first):
    """The budget of each kind of part. The roof of some cars has their pillars too, which the body of others has.

    So both share theirs by their faces, and all blocks together stay as large as they were.
    """
    found = dict(BUDGET)
    if "body" in first and "roof scoop" in first:
        body, roof = (len(first[kind].faces) for kind in ("body", "roof scoop"))
        both = np.add(BUDGET["body"], BUDGET["roof scoop"])
        more = np.maximum(BUDGET["roof scoop"], np.rint(both*min(ROOF, roof/(body+roof))).astype(int))
        found.update({"roof scoop": tuple(more.tolist()), "body": tuple((both-more).tolist())})
    return found


def apart(surface):
    """The number of the piece that each point belongs to. Two pieces have no point together."""
    label, before = np.arange(len(surface.xyz)), None
    while before is None or (label != before).any():
        before = label.copy()
        np.minimum.at(label, surface.faces, label[surface.faces].min(1)[:, None])
        label = label[label]
    return label


def together(*surfaces):
    """Several surfaces as one."""
    first = np.cumsum([0, *(len(one.xyz) for one in surfaces)])
    faces = np.concatenate([one.faces+start for one, start in zip(surfaces, first)])
    xyz, mat, uv, normals = (np.concatenate([getattr(one, name) for one in surfaces]) for name in ("xyz", "mat", "uv", "normals"))
    return mesh.Surface(xyz, faces, mat, uv, normals)


def patch(piece):
    """Four corners of a piece, or six if it is long, with what the game shows there. None if the piece is a ring."""
    area = mesh._length(mesh._cross(piece.xyz[piece.faces]))/2
    use = piece.mat == max(set(piece.mat.tolist()), key=lambda mat: area[piece.mat == mat].sum())
    faces, area = piece.faces[use], area[use]
    points, middle = np.unique(faces), piece.xyz[faces].mean((0, 1))
    place = piece.xyz[points]-middle
    axes = np.linalg.svd(np.concatenate((place, np.zeros((3, 3)))), full_matrices=False)[2]
    out = np.einsum("n,nij->j", area/area.sum()/3, piece.normals[use])
    out -= axes[0]*(out @ axes[0])
    if out @ out < .1:            # It is closed, or its normals are of no use.
        out = axes[2]
    flat = place @ np.stack((axes[0], np.cross(out/np.sqrt(out @ out), axes[0]))).T
    size = np.ptp(flat, axis=0)
    x, y = ((flat-flat.min(0))/np.maximum(size, 1e-6)*2-1).T
    corners = [points[np.argmax(side*x+up*y if side else up*y-2*abs(x))] for side, up in ((-1, -1), (-1, 1), (0, 1), (1, 1), (1, -1), (0, -1))]
    ring = ((0, 1, 2), (0, 2, 5), (5, 2, 3), (5, 3, 4)) if size[0] > .3 else ((0, 1, 3), (0, 3, 4))
    found = np.array([[corners[i] for i in row] for row in ring])
    found = found[[len(set(row)) == 3 for row in found.tolist()]]
    if not SPECK/4 < mesh._length(mesh._cross(piece.xyz[found.reshape(-1, 3)])).sum()/2 <= 1.3*area.sum():
        return None
    # A point can have several places on a picture. That of the nearest face counts.
    centres, at = piece.xyz[faces].mean(1), np.zeros((len(found), 3, 2), int)
    for i, j in np.ndindex(found.shape):
        rows, column = np.nonzero(faces == found[i, j])
        best = mesh._length(centres[rows]-piece.xyz[found[i]].mean(0)).argmin()
        at[i, j] = rows[best], column[best]
    row, column = at[:, :, 0], at[:, :, 1]
    return mesh._compact(mesh.Surface(piece.xyz, found, np.full(len(found), piece.mat[use][0]), piece.uv[use][row, column], piece.normals[use][row, column]))


def lost(whole, piece, found, least):
    """The pieces of a surface of which its simple form shows less than half, the longest first. One on either side
    of the car come together. least is how long they have to be."""
    _, place = np.unique(np.concatenate((whole.xyz, found.xyz)), axis=0, return_inverse=True)
    place = place.reshape(-1)
    left, rows, groups = np.isin(place[:len(piece)], place[len(piece):]), [], []
    area = np.bincount(piece[whole.faces[:, 0]], mesh._length(mesh._cross(whole.xyz[whole.faces]))/2, len(piece))
    for one in np.flatnonzero(area >= SPECK):
        here = piece == one
        size, rest = (mesh._length(np.ptp(whole.xyz[use], axis=0)) if use.any() else 0 for use in (here, here & left))
        if size >= least and rest < .5*size:
            rows.append((size, int(one), (whole.xyz[here].min(0)+whole.xyz[here].max(0))/2))
    for _, one, middle in sorted(rows, key=lambda row: -row[0]):
        if not any(one in group for group in groups):
            groups.append([one, *(other for _, other, there in rows if other != one and abs(there-middle*[1, -1, 1]).max() < .02)][:2])
    return groups


def reduced(whole, near, kind, seams=None, budget=BUDGET, wide=False):
    """The surface with as few points and faces as its kind may have. What a race shows keeps more of its shape.
    A wide body has the points and faces of all that it replaces."""
    cost = np.full(len(whole.mat), .3)
    for materials, value in (((art.PAINT, art.CHROME, art.MIRROR), 1), ((art.GLASS, art.DECAL, art.BORDER), .8), ((art.UNDER, art.TIRE), .1),
                             ((art.LAMP, mesh.HEADLAMP), 6), ((art.BADGE, art.PLATE), 20)):
        cost[np.isin(whole.mat, materials)] = value
    cost *= np.where(near, 1, .5)
    copy = mesh.Surface(*(getattr(whole, name).copy() for name in ("xyz", "faces", "mat", "uv", "normals")))
    rims = 3. if seams is None else np.where(seams.join(kind, copy, shapes.OWN if wide else ()), 40., 3.)
    points, faces = np.sum([budget[one] for one in (kind, *(shapes.OWN if wide else ()))], axis=0).tolist()
    if kind == "body":            # Some of them are for the stickers on both windows.
        points, faces = points-4*shapes.COLUMNS, faces-4*(shapes.COLUMNS-1)
    piece, kept, rims = apart(copy), {}, np.broadcast_to(rims, 3*len(cost))
    of = piece[copy.faces[:, 0]]

    def taken(use):
        return mesh.Surface(copy.xyz, *(getattr(copy, name)[use] for name in ("faces", "mat", "uv", "normals")))

    def count(patches):
        return np.sum([(0, 0), *((len(one.xyz), len(one.faces)) for one in patches.values())], axis=0)

    while True:
        use, more = ~np.isin(of, list(kept)), {}
        if not use.any():
            return together(*kept.values())
        found = mesh._reduce(rest := taken(use), mesh._quadrics(rest, cost[use], rims[np.repeat(use, 3)]), *((points, faces)-count(kept)).tolist())
        # A small or thin piece costs little, so it goes first, as a third brake light does. It comes back as a
        # patch. All patches get half of the budget at most.
        for group in lost(copy, piece, found, LAMPS if kind.endswith("lights") else APART):
            patches = {one: patch(taken(of == one)) for one in group if one not in kept}
            if None not in patches.values() and count({**kept, **more, **patches})[0] <= .5*points:
                more.update(patches)
        if not more:
            return together(found, *kept.values()) if kept else found
        kept.update(more)


@dataclass
class Piece:
    """One part on its way from the game's model to a block. more is what shapes.pack() needs besides."""
    part: Part | None
    look: Look
    surface: mesh.Surface | None
    more: dict
    near: np.ndarray | None = None
    off: float = 0.               # How far nearly all of its points are from the original at most, in metres.


class Car:
    """The models, textures and materials of one car."""
    def __init__(self, shared, car):
        self.shared, self.name, folder = shared, car, f"Cars/{car}"
        self.models = Models(shared.data, folder+"/GEOMETRY.BIN")
        self.textures = TextureIndex(shared.data, [folder+"/TEXTURES.BIN", GLOBAL, "Cars/TEXTURES.BIN"])
        row, number = art._car_type(shared.raw, car)
        self.mounts = art._wheel_mounts(shared.raw, car)
        self.ground = float(np.mean(self.mounts[:, 2]-self.mounts[:, 4]))
        # With a wide body, both wheels of an axle stand so much further out: the front ones and the rear ones.
        track, wide = abs(self.mounts[:, 7]), abs(self.mounts[:, 8])
        out, front = np.where((wide > .3) & (wide < 1.4), wide-track, 0), self.mounts[:, 0] > 0
        self.further = tuple(float(out[axle].mean()) if axle.any() else 0. for axle in (front, ~front))
        every = offers(shared.parts, car, number, row[TYRES])
        self.offers = {kind: some[:bodywork.CHOICES[shapes.BLOCKS.index(kind)]] for kind, some in every.items()}
        self.left_out = {kind: len(some)-len(self.offers[kind]) for kind, some in every.items()}
        self.images = {mat: np.asarray(self.textures.require(name)) for mat, name in (
            (art.PAINT, car+"_DOORLINE"), (art.TIRE, car+"_TIRE"), (art.BADGE, car+"_BADGING"), (art.UNDER, "CARBOTTOM"),
            (art.PLATE, "LICENSE_PLATE"), (art.DECAL, art.MANUFACTURER[car]+"_WHITE_WIDE"))}
        self.windows = [self._window(slot) for slot in WINDOWS]

    def look(self, kind="", part=None):
        """The materials of a part. The lights on it are the ones that the car comes with, unless it is one itself. A wide body
        has other lines of the doors."""
        lights = {}
        for light, at, name in (art.LAMP, "taillights", "BRAKELIGHT"), (mesh.HEADLAMP, "headlights", "HEADLIGHT"):
            shown = part if at == kind else self.offers[at][0]
            own = key(f"{self.name}_{name}")
            lights[light] = own if shown is None else shown.more.get(TEXTURE, own)
        lines = self.textures.get(self.name+"_DOORLINE_WIDEBODY") if part is not None and kind == "body" else None
        look = Look(self.shared, self.textures, self.images if lines is None else {**self.images, art.PAINT: np.asarray(lines)}, lights)
        solid = self.models.of(part) if part is not None and kind.endswith("lights") else None
        if solid is not None:
            look.house(solid)
        return look

    def _window(self, slot):
        """The corners of the triangles of the place for a decal on a window and its form, or None if the car has none."""
        for part in self.shared.parts:
            if part.slot == slot and part.car == key(self.name) and part.more.get(SHAPE) in FORMS and part.model in self.models.places:
                solid = self.models.of(part)
                corners = solid.vertices[solid.faces[solid.faces[:, 4] == key("DUMMY_DECAL1"), :3]]
                if len(corners):
                    return corners, FORMS[part.more[SHAPE]]
        return None

    def panes(self, surface):
        """The places for decals on both windows, above the simplified glass. The rear one starts with the name of the car's maker."""
        found = []
        for number, window in enumerate(self.windows):
            if window is None:
                found.append(None)
                continue
            (corners, form), texels = window, np.zeros((stickers.HIGH, stickers.WIDE), np.uint16)
            # Some places all over each triangle, so that a flat window stays flat.
            weights = np.array([(i, j, 6-i-j) for i in range(7) for j in range(7-i)])/6
            points, spots = (np.einsum("wc,fci->fwi", weights, corners[name].astype(float)).reshape(-1, size) for name, size in (("p", 3), ("uv", 2)))
            picture = self.textures.get(f"{art.MANUFACTURER[self.name]}_WHITE_{form}")
            if number and picture is not None and np.asarray(picture)[:, :, 3].any():
                maker = stickers.Maker(self.name, ({form: np.asarray(picture)},)*2)
                texels = stickers.pane(stickers.panes(form, [maker])[1], maker.colours[0])
            found.append((shapes.pane(points, spots, surface), texels))
        return found if any(found) else None

    def model(self, part):
        """The solid of a part. The rear window of the shell has a banner on it if there is no place for a decal. Any other
        glass that asks for one is plain."""
        solid = None if part is None else self.models.of(part)
        if solid is not None and (part.slot or self.windows[1]):
            solid.faces[solid.faces[:, 3] == art.DECAL, 3] = art.GLASS
        elif solid is not None:
            art._banner(solid, self.name)
        return solid

    def shell(self, slots=FIXED):
        """The solids that every version of the car has."""
        mine, found = key(self.name), []
        for slot in slots:
            for part in self.shared.parts:
                if part.slot == slot and part.car == mine and part.level == part.number == 0:
                    found += [solid for solid in [self.model(part)] if solid is not None]
        require(found, f"{self.name} has no shell")
        return found

    def pieces(self):
        """The surfaces of all parts but the wheels and the exhausts, by the kind of their block."""
        plate = art._solids(art.source(self.shared.data, "Cars/PLATES/GEOMETRY.BIN"), {"PLATE": PLATE})["PLATE"]
        shell, look, found, lamps = self.shell(), self.look(), {}, {}

        def plates(solids, look):
            return [corners(plate, look, art._attached(matrix), matrix[3, :3]) for matrix in marked(solids, PLATES)[:1]]

        def holes(solids):
            found = [matrix[3, :3].tolist() for matrix in marked(solids, PIPES)]
            return sorted(found, key=lambda place: -abs(place[1]))[:2]

        for kind in shapes.BLOCKS[1:]:
            if kind in ("rims", "exhaust"):
                continue
            found[kind] = []
            for i, part in enumerate(self.offers[kind]):
                solid, own, more = self.model(part), self.look(kind, part), {}
                if solid is None:
                    if not i:                   # Many cars come without a spoiler.
                        found[kind].append(Piece(part, own, None, more))
                    continue
                faces = [corners(solid, own)]
                if kind == "rear bumper":
                    faces += plates([solid], own)
                    more["pipes"] = holes([solid, *shell])
                if kind in ("taillights", "headlights"):
                    mark = "_BRAKELIGHT" if kind == "taillights" else "_HEADLIGHT"
                    sides = [marked([solid], [key(side+mark)]) for side in ("LEFT", "RIGHT")]
                    if all(sides):              # Without a mark of its own a light glows where the one before it does.
                        lamps[kind] = [np.mean([matrix[3, :3] for matrix in side], axis=0) for side in sides]
                    require(kind in lamps or kind == "headlights", f"{self.name} has no brake lights")
                    more["mounts"] = lamps.get(kind, ())
                found[kind].append(Piece(part, own, surface(*faces), more))
        # A few cars could have their plate on the boot.
        rear = found["rear bumper"][0]
        require(rear.surface is not None, f"{self.name} has no rear bumper")
        more = [] if (rear.surface.mat == art.PLATE).any() else plates(shell, look)
        found["body"] = [Piece(None, look, surface(*(corners(solid, look, cover=False) for solid in shell), *more), {})]
        rest = self.shell([slot for slot in FIXED if slot != SIDES])
        for part in self.offers["body"][1:]:
            solid, look = self.model(part), self.look("body", part)
            if solid is not None:
                whole = surface(*(corners(one, look, cover=False) for one in (solid, *rest)), *plates([solid, *rest], look))
                found["body"].append(Piece(part, look, whole, dict(pipes=holes([solid, *rest]), mounts=[(*self.further, self.ground)])))
        return {kind: found[kind] for kind in shapes.BLOCKS if kind in found}


def trim(pieces, turning):
    """Leave out the faces that nobody sees with any choice of the other parts, simplify the rest, and mark what
    a race shows. turning has the surface of the wheels, and the one for a wide body."""
    rows = [(kind, piece) for kind, found in pieces.items() for piece in found]
    wide = [i for i, piece in enumerate(pieces["body"]) if piece.part is not None]
    groups = [{"body": [0], "rims": [0]}, *([{"body": wide, "rims": [1], **{kind: [] for kind in shapes.OWN}}] if wide else [])]

    def shown(views, least=1):
        found = shapes.visible({**{kind: [piece.surface for piece in row] for kind, row in pieces.items()}, "rims": list(turning[:len(groups)])},
                               views, least, groups)
        return [mask for kind in pieces for mask in found[kind]]

    for (_, piece), near, rest in zip(rows, shown(shapes.CHASE), shown(shapes.ROUND+ABOVE)):
        if piece.surface is not None:
            seen = near | rest
            piece.surface, piece.near = (shapes.only(piece.surface, seen), near[seen]) if seen.any() else (None, None)
    left, first = [(kind, piece) for kind, piece in rows if piece.surface is not None], {}
    for kind, piece in left:
        first.setdefault(kind, piece.surface)
    seams, budget = Seams(first), budgets(first)
    # A wide body meets the hood, the roof and the lights where these have their borders by then.
    for kind, piece in sorted(left, key=lambda row: row[0] == "body" and row[1].part is not None):
        whole = piece.surface.xyz
        piece.surface = reduced(piece.surface, piece.near, kind, seams, budget, kind == "body" and piece.part is not None)
        piece.off = np.percentile(distance(whole, piece.surface), 98)
        if kind not in seams.after:
            seams.set(kind, piece.surface)
    for (_, piece), near in zip(rows, shown(shapes.CHASE, LEAST)):
        piece.near = near


def convert_car(shared, car, rims, pipes):
    """Every block of a car, as bodywork.keep() takes them, and what the largest of each kind hold.

    rims has the rings and the page of each rim of the car's size, pipes the packed exhausts that all cars
    share, both by the keys of their models.
    """
    it = Car(shared, car)
    pieces, standard = it.pieces(), it.offers["rims"][0]
    require(standard is not None, f"{car} has no wheels")
    rims = {**rims, standard.model: rim(it.model(standard), it.look())}  # The game only paints rims from the shop.
    trim(pieces, [wheels(rims[standard.model][0], mounts)[0] for mounts in (it.mounts, further(it.mounts, *it.further))])
    makers = {part.key: re.sub("[^A-Z0-9 ./-]", "", part.name.upper())[:11].strip() for part in shared.parts if part.slot == RIM_BRANDS}
    kinds, facts = {kind: [] for kind in shapes.BLOCKS}, {}

    def add(kind, part, block, brand=""):
        raw, about = block
        kinds[kind].append(dict(raw=raw, level=0 if part is None else part.level, brand=brand, key=0 if part is None else part.key))
        known = facts.setdefault("wide body" if kind == "body" and part is not None else kind, dict(parts=0))
        known["parts"] += 1
        for name, value in about.items():
            known[name] = max(known.get(name, 0), value)

    for kind, row in pieces.items():
        for piece in row:
            block = None, {}
            if piece.surface is not None:
                role = piece.look.roles(piece.surface.mat)
                if kind == "body":
                    piece.more["panes"] = it.panes(piece.surface)
                if kind == "spoiler":
                    role[role == shapes.PAINT] = SPOILER
                block = shapes.block(piece.surface, piece.near, piece.look.colour, shapes.PAGES[kind], ground=it.ground, role=role, **piece.more)
                block[1]["off"] = round(1000*float(piece.off), 1)
            add(kind, piece.part, block)
    for part in it.offers["rims"]:
        if part.model in rims:
            rings, page, accents = rims[part.model]
            whole, near, label, spots = wheels(rings, it.mounts)
            add("rims", part, shapes.pack(whole, near, label, spots, page, ground=it.ground, accents=accents),
                makers.get(part.brand, "") if part.level else "")
    for part in it.offers["exhaust"]:
        if part is not None and part.model in pipes:
            add("exhaust", part, pipes[part.model])
        elif part is not None and part.car == key(car) and it.model(part) is not None:
            add("exhaust", part, pipe(it.model(part), it.look()))
    require(kinds["exhaust"] and not kinds["exhaust"][0]["level"], f"{car} has no exhaust")
    for kind, count in it.left_out.items():
        if count:
            facts[kind]["left_out"] = count
    return [kinds[kind] for kind in shapes.BLOCKS], facts


def pipe(solid, look):
    """An exhaust, around the place where a rear bumper has it."""
    whole = surface(corners(solid, look))
    require(whole is not None, "an exhaust without faces")
    small = reduced(whole, np.ones(len(whole.faces), bool), "exhaust")
    return shapes.block(small, np.ones(len(small.faces), bool), look.colour, shapes.PAGES["exhaust"], copies=2, mounts=[(0, 0, 0)],
                        role=look.roles(small.mat))


def shared_wheels(data, tyre):
    """The rings and the page of every rim for one size of tyres, by the key of its model."""
    shared = Shared(data)
    models, textures = Models(data, "Cars/WHEELS/GEOMETRY.BIN"), _textures(data, "WHEELS")
    parts = [part for part in shared.parts if part.slot == SLOTS["rims"] and part.car == key("WHEELS") and
             1 <= part.level <= BEST and part.more.get(TYRE) == tyre]
    return {part.model: rim(models.of(part), Look(shared, textures, _rubber(textures)), part.more.get(TEXTURE))
            for part in parts if models.of(part)}


def shared_pipes(data):
    """The packed exhausts that fit every car, by the keys of their models."""
    shared = Shared(data)
    models, textures = Models(data, "Cars/EXHAUST/GEOMETRY.BIN"), _textures(data, "EXHAUST")
    parts = [part for part in shared.parts if part.slot == SLOTS["exhaust"] and part.car == key("EXHAUST") and 1 <= part.level <= BEST]
    return {part.model: pipe(models.of(part), Look(shared, textures, _rubber(textures))) for part in parts if models.of(part)}


def _textures(data, folder):
    """The textures of the shared parts. Not every folder has a file of its own."""
    own = [f"Cars/{folder}/TEXTURES.BIN"] if (Path(data)/f"Cars/{folder}/TEXTURES.BIN").is_file() else []
    return TextureIndex(data, [*own, GLOBAL, "Cars/TEXTURES.BIN"])


def _rubber(textures):
    """What shared parts have in common with a car: nothing on their paint, and the picture of a tyre."""
    found = next((textures.get(name) for name in textures.names if name.endswith("_TIRE")), None)
    plain = np.array([[[90, 90, 90, 255]]], np.uint8)
    return {art.PAINT: np.zeros((1, 1, 4), np.uint8), art.TIRE: plain if found is None else np.asarray(found)}


# ----------------------------------------------------------------- package

SCRIPTS = "kits.py", "shapes.py", "stickers.py", "skins.py", "mesh.py", "car_art.py", "looks.py"
ROW = "level", "brand", "key"


def _kept(library, label, folders, make, more=()):
    """What make() returns, a description and some blobs, unless the cache has it from the same files and scripts."""
    files = [name for folder in folders for name in (f"Cars/{folder}/GEOMETRY.BIN", f"Cars/{folder}/TEXTURES.BIN")
             if (library.root/name).is_file()]
    stamp = library.key([*SCRIPTS, GLOBAL, "Cars/TEXTURES.BIN", *files, *more])

    def build():
        rows, blobs = make()
        return b"".join(blobs), dict(rows=rows, sizes=[len(blob) for blob in blobs])
    raw = library.cached(label, digest(f"{stamp} {label}".encode()), build, 1 << 27)
    ends = np.cumsum([0, *library.metadata[label]["sizes"]]).tolist()
    return library.metadata[label]["rows"], [raw[a:b] for a, b in zip(ends, ends[1:])]


def _rims(library, tyre):
    """The rings and the page of every rim for one size of tyres, by the keys of their parts."""
    def make():
        found = shared_wheels(library.root, tyre)
        return [[part, rings] for part, (rings, *_) in found.items()], [page.tobytes()+accents.tobytes() for _, page, accents in found.values()]
    rows, pages = _kept(library, f"rims-{tyre}", ["WHEELS"], make)
    return {part: (rings, np.frombuffer(raw, "<u2", PAGE*PAGE).reshape(PAGE, PAGE), np.frombuffer(raw, np.uint8, offset=2*PAGE*PAGE).reshape(PAGE, PAGE))
            for (part, rings), raw in zip(rows, pages, strict=True)}


def _pipes(library):
    """The packed exhausts that fit every car, by the keys of their parts."""
    def make():
        found = shared_pipes(library.root)
        return [[part, about] for part, (_, about) in found.items()], [raw for raw, _ in found.values()]
    rows, blocks = _kept(library, "exhausts", ["EXHAUST"], make)
    return {part: (raw, about) for (part, about), raw in zip(rows, blocks, strict=True)}


def job(data, cache, what):
    """One piece of work for a process of its own: a car, a size of tyres, or the exhausts."""
    library = visuals.Library(data, cache)
    if what == "exhausts":
        return len(_pipes(library))
    if isinstance(what, int):
        return len(_rims(library, what))

    def make():
        shared = Shared(library.root)
        kinds, facts = convert_car(shared, what, _rims(library, art._car_type(shared.raw, what)[0][TYRES]), _pipes(library))
        return dict(facts=facts, parts=[[[part[name] for name in ROW] for part in parts] for parts in kinds]), \
            [part["raw"] or b"" for parts in kinds for part in parts]
    rows, blocks = _kept(library, "kit-"+what, [what, "WHEELS", "EXHAUST", "PLATES"], make)
    blocks = iter(blocks)
    return [[dict(zip(ROW, row), raw=next(blocks) or None) for row in parts] for parts in rows["parts"]], rows["facts"]


def write(package, data, jobs=1):
    """Put the parts of all cars of a v19 package into it. Returns for each car what its largest parts hold."""
    root, data = Path(package).resolve(strict=True), Path(data).resolve(strict=True)
    require(not (root/bodywork.FOLDER).exists(), "the package has its body parts already")
    base = json.loads(local(root, "diagnostics/course.manifest.json").read_bytes())
    require(digest(local(data, visuals.STREAM).read_bytes()) == base["sha256"][visuals.STREAM],
            "select the game data that the package was built from")
    cars, cache = json.loads(local(root, "garage/index.json").read_bytes())["cars"], root.parent/"art-cache"
    raw = art.source(data, GLOBAL)
    sizes = sorted({art._car_type(raw, car)[0][TYRES] for car in cars})
    with ProcessPoolExecutor(jobs) as pool:
        for some in ([*sizes, "exhausts"], cars):
            made = [pool.submit(job, data, cache, what) for what in some]
            made = [work.result() for work in made]
    bodywork.keep(root, digest(local(root, "nsfu.images.json").read_bytes()), {car: kinds for car, (kinds, _) in zip(cars, made)})
    return {car: facts for car, (_, facts) in zip(cars, made)}


def sheet(kinds):
    """A picture of one car from four sides, and one of it with each of its other parts."""
    size, across = (320, 200), 6
    parts = {kind: [None if part["raw"] is None else shapes.unpack(part["raw"]) for part in row] for kind, row in zip(shapes.BLOCKS, kinds)}

    def tile(turn, eye=1.5, zoom=1., **worn):
        return shapes.picture(shapes.worn({kind: worn.get(kind, row[0]) for kind, row in parts.items()}), turn, size, eye, 6., zoom)

    rows = [[tile(turn) for turn in (0, 30, 100, 150, 180, 215)]]
    for kind, row in parts.items():
        views = [tile(*VIEWS[kind], **{kind: part}) for part in row[1:]]
        rows += [views[i:i+across] for i in range(0, len(views), across)]
    blank = np.zeros((*size[::-1], 3), np.uint8)
    return np.vstack([np.hstack((row+[blank]*across)[:across]) for row in rows])


def draw(folder, data, cache, car):
    """Write the sheet of one car, which the cache has already."""
    Image.fromarray(sheet(job(data, cache, car)[0])).save(Path(folder)/f"{car}.png")


def total(facts, name):
    """The most that all blocks of a car can have together. An exhaust shows twice, and a wide body is there instead of other parts."""
    def of(*without):
        return sum((2 if kind == "exhaust" else 1)*about[name] for kind, about in facts.items() if kind not in without)
    return max(of("wide body"), of("body", *shapes.OWN) if "wide body" in facts else 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, type=Path, help="a v19 package with a garage")
    parser.add_argument("--data", required=True, type=Path, help="the folder with the PC game's data")
    parser.add_argument("--jobs", type=int, default=min(6, os.cpu_count()), help="cars to convert at the same time")
    parser.add_argument("--pictures", type=Path, help="a new folder for pictures of every car with each part")
    args = parser.parse_args()
    found = write(args.package, args.data, args.jobs)
    for car, facts in found.items():
        print(json.dumps(dict(car=car, parts=sum(about["parts"] for about in facts.values()), wide=facts.get("wide body", {}).get("parts", 0),
                              left_out={kind: about["left_out"] for kind, about in facts.items() if "left_out" in about},
                              **{name: total(facts, name) for name in ("near_points", "near_records", "points", "records")},
                              millimetres_off={kind: about["off"] for kind, about in facts.items() if "off" in about})))
    if args.pictures:
        args.pictures.mkdir(parents=True)
        with ProcessPoolExecutor(args.jobs) as pool:
            list(pool.map(draw, *zip(*[(args.pictures, args.data, args.package.resolve().parent/"art-cache", car) for car in found])))


if __name__ == "__main__":
    main()
