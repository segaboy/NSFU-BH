# SPDX-License-Identifier: Apache-2.0
"""Write made-up cars into files like those of the PC game, so that the converters can be tested without it."""
from dataclasses import replace
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import struct
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import car_art as art
import career
import convert
import covers
import demo_car
import demo_covers
import demo_decals
import demo_sounds
import demo_vinyls
import kits
import looks
import papers
import screens
import songs
import soundbank
import sounds
import visuals

key = art.key
RECORD, TYPE = 0x30, 3216


def chunk(tag, raw):
    return struct.pack("<2I", tag, len(raw))+raw


def squeezed(raw):
    """A file from the game's packer, which has found nothing that repeats."""
    body = b"\0\0"+b"\0".join(raw[at:at+8] for at in range(0, len(raw), 8))
    return struct.pack("<4s3I", b"JDLZ", 0x1002, len(raw), 16+len(body))+body


class Geometry:
    """A GEOMETRY.BIN. Its sections begin at multiples of up to 128 bytes in the file."""
    def __init__(self):
        self.raw = bytearray()

    def add(self, name, surface, markers=()):
        """One solid. The materials of its surface are pairs of a material and a texture, by name or key."""
        corners = np.zeros(surface.faces.size, art.VERTEX)
        corners["p"] = surface.xyz[surface.faces.ravel()]
        corners["n"], corners["uv"] = surface.normals.reshape(-1, 3), surface.uv.reshape(-1, 2)
        vertices, index = np.unique(corners, return_inverse=True)
        pairs = sorted(set(surface.mat), key=str)
        tables = [list(dict.fromkeys(_key(pair[i]) for pair in pairs)) for i in (0, 1)]
        start = len(self.raw)
        self.raw += bytes(8)

        def section(tag, raw, alignment=1):
            pad = bytes(-(len(self.raw)+8) % alignment)
            self.raw += chunk(tag, pad+raw)

        section(0x134011, struct.pack("<16xI128x", key(name))+name.encode()[:27]+b"\0", 16)
        for tag, table in zip((0x134013, 0x134012), tables):
            section(tag, b"".join(struct.pack("<2I", entry, 0) for entry in table))
        if markers:
            section(0x13401a, b"".join(struct.pack("<I12x", _key(marker))+np.asarray(matrix, "<f4").tobytes() for marker, matrix in markers), 16)
        section(0x134900, struct.pack("<52xI8x", len(vertices)), 16)
        section(0x134b01, vertices.tobytes(), 128)
        groups, order = b"", []
        which = np.array([pairs.index(pair) for pair in surface.mat])
        for i, pair in enumerate(pairs):
            mine = index.reshape(-1, 3)[which == i].ravel()
            groups += struct.pack("<12xI12xII16xI4x", len(mine), tables[1].index(_key(pair[1])), tables[0].index(_key(pair[0])),
                                  sum(map(len, order)))
            order.append(mine)
        section(0x134b02, groups, 16)
        section(0x134b03, np.concatenate(order).astype("<u2").tobytes(), 16)
        struct.pack_into("<2I", self.raw, start, 0x80134010, len(self.raw)-start-8)


def _key(name):
    return name if isinstance(name, int) else key(name)


def textures(pictures, before=0, paletted=False):
    """A TEXTURES.BIN of RGBA pictures. A picture may come with what its transparency is for and how it blends.
    before is the number of bytes in front of it in its file. A paletted one has up to 256 colours, as all vinyls."""
    records, formats, hashes, pixels = b"", b"", b"", b""
    for name, picture in pictures.items():
        picture, alpha, blend = picture if isinstance(picture, tuple) else (picture, 0, 0)
        raw, colours = np.asarray(picture, np.uint8)[:, :, [2, 1, 0, 3]], b""
        height, width = raw.shape[:2]
        if paletted:
            found, index = np.unique(raw.reshape(-1, 4), axis=0, return_inverse=True)
            assert len(found) <= 256, name
            raw, colours = index.astype(np.uint8), found.tobytes().ljust(1024, b"\0")
        raw = raw.tobytes()
        records += struct.pack("<12x24sI8x5IHH6xB6xBB37x", name.encode()[:23], key(name), len(pixels), len(pixels)+len(raw), len(raw), len(colours), len(raw),
                               width, height, 1, alpha, blend)
        hashes += struct.pack("<I4x", key(name))
        formats += struct.pack("<20xI8x", 41 if paletted else 21)
        pixels += raw+colours
    head = chunk(0x33310001, struct.pack("<I28s64xI", 4, b"MADEUP", 17))+chunk(0x33310002, hashes)+chunk(0x33310004, records)
    head = chunk(0xb3310000, head+chunk(0x33310005, formats))
    node = chunk(0x33320001, struct.pack("<12xI", 17))
    pad = bytes(-(before+8+len(head)+8+len(node)+8) % 128)
    return chunk(0xb3300000, head+chunk(0xb3320000, node+chunk(0x33320002, pad+pixels)))


def presets(rows):
    """The cars of the rivals in a FrontB.lzc: name, car and pairs of a slot and a part, by name or key."""
    raw = b""
    for name, car, parts in rows:
        pairs = b"".join(struct.pack("<2I", slot, _key(part)) for slot, part in parts)
        raw += struct.pack("<8x32s32s", car.encode(), name.encode())+pairs.ljust(960, b"\0")
    return chunk(0x30220, raw)


def material(name, low=.4, high=(.8, .8, .8), sheen=.2):
    values = [1., low, low, low, 1., *high, 0., .5, 9., 0., 0., 0., 0., 1., .5, .5, .5, 3., 0., 0., 0., 0., 1., sheen, sheen, sheen]
    return chunk(0x135200, struct.pack("<12xI4x28s28f", key(name), name.encode(), *values))


def globalb(parts, cars, materials, pictures):
    """GLOBALB.BUN. A part is its name, car, key, brand, slot, level, number, models and attributes. A car is its
    name, the size of its tyres and four wheels: place of the hub, radius, width, and the track without and with
    a wide body. One of the traffic also has how often it comes and the numbers of its skins."""
    names, records, attributes = b"\0", b"", b""
    for name, car, part, brand, slot, level, number, models, more in parts:
        records += kits.RECORD.pack(len(names), key(car), key(part), key(brand), slot, level, number, len(attributes)//8, len(more),
                                    *(key(model) if model else 0 for model in [*models, None, None, None, None][:4]))
        names += name.encode()+b"\0"
        for entry, value in more.items():
            if isinstance(value, str):    # The list says where in the names this one begins.
                names, value = names+value.encode()+b"\0", len(names)
            attributes += struct.pack("<2I", looks.MATERIAL if entry == "MATERIAL" else key(entry), value)
    boxes = ((0x34603, struct.pack("<8I", 0, 0, 0, 0, len(parts), 0, len(attributes)//8, 0)), (0x34604, records), (0x34605, attributes),
             (0x34606, names))
    rows = b""
    for name, tyre, wheels, *street in cars:
        row = bytearray(TYPE)
        row[:len(name)] = name.encode()
        row[0xdc] = tyre
        for weight, skins in street:
            struct.pack_into("<I", row, 0xc54, 2)
            struct.pack_into("<f", row, 0xc60, weight)
            row[0xd9], row[0xc80:0xc80+len(skins)] = len(skins), bytes(skins)
        for i, (hub, radius, width, *tracks) in enumerate(wheels):
            struct.pack_into("<3f4x2f4x2f", row, 0x120+0x30*i, *hub, radius, width, *tracks)
        rows += bytes(row)
    prizes = chunk(0x34a08, bytes(8)+b"".join(struct.pack("<iH2xI20x", points, kind, key(name)) for points, kind, name in PRIZES))
    raw = chunk(0x34600, bytes(8)+rows)+b"".join(materials)+chunk(0x80034602, b"".join(chunk(*box) for box in boxes))+prizes
    return raw+textures(pictures, len(raw))


assert kits.RECORD.size == looks.PART.size == RECORD and convert.aligned(8, 16) == 16


# --------------------------------------------------------- a car and its parts

CAR, MAKER = "RX7", "MAZDA"
TYRE = 23                         # Inches.
OFFERS = {"front bumper": (1, 2, 4), "rear bumper": (1, 3), "skirts": (2,), "hood": (1, 3), "roof scoop": (2,), "spoiler": (1, 2, 3),
          "headlights": (3,), "taillights": (2,)}


def split(surface, steps):
    """The same surface with more triangles, as in the original."""
    for _ in range(steps):
        corners, uv, normals = surface.xyz[surface.faces], surface.uv, surface.normals
        halves = [(values+np.roll(values, -1, axis=1))/2 for values in (corners, uv, normals)]
        pieces = [[np.stack((values[:, i], half[:, i], half[:, i-1]), 1) for i in range(3)]+[half]
                  for values, half in zip((corners, uv, normals), halves)]
        corners, uv, normals = (np.concatenate(piece) for piece in pieces)
        surface = demo_car.mesh.Surface(corners.reshape(-1, 3), np.arange(corners.size//3).reshape(-1, 3), np.tile(surface.mat, 4), uv, normals)
    return surface


def named(surface, names):
    """The surface with pairs of names instead of the materials of car_art."""
    mat = np.empty(len(surface.mat), object)
    for i, material in enumerate(surface.mat):
        mat[i] = names[int(material)]
    return demo_car.mesh.Surface(surface.xyz, surface.faces, mat, surface.uv, surface.normals)


def only(surface, keep):
    return demo_car.mesh.Surface(surface.xyz, *(getattr(surface, name)[keep] for name in ("faces", "mat", "uv", "normals")))


def marker(place):
    """A place at the tail whose own Z points backward, as the ones for exhausts and plates."""
    return [[0, 0, 1, 0], [0, 1, 0, 0], [-1, 0, 0, 0], [*place, 1]]


def wheel(spokes, radius):
    """A wheel around the origin. Its outer side is at y = 0 and faces to -y. The black disc behind it is larger than the tyre."""
    turn, middle = np.linspace(0, 2*np.pi, 25), (0, .09, 0)

    def circle(r, y):
        return [(r*np.cos(a), y, r*np.sin(a)) for a in turn]
    pieces = [demo_car.patch([circle(radius, .184), circle(radius, .02)], art.TIRE, middle), demo_car.patch([circle(radius, .02), circle(.7*radius, 0)], art.TIRE, middle),
              demo_car.patch([circle(.7*radius, 0), circle(.6*radius, .01)], art.RIM, middle), demo_car.patch([circle(1.4*radius, .17), circle(.01, .17)], art.WHEEL_BACK, middle)]
    for i in range(spokes):
        a, wide = 2*np.pi*i/spokes, .05*radius
        out, side = np.array([np.cos(a), 0, np.sin(a)]), np.array([-np.sin(a), 0, np.cos(a)])*wide
        pieces.append(demo_car.patch([[out*r+side*s+[0, y, 0] for s in (-1, 1)] for r, y in ((.02, .03), (.35*radius, .02), (.62*radius, .012))], art.RIM, middle))
    return demo_car.join(*pieces)


def van():
    """A car of the traffic: its body with a window at the back, and one of its wheels."""
    box = demo_car.box((-2.6, -.95, .35), (2.1, .95, 2.05), art.PAINT)
    pane = demo_car.patch([[(-2.61, y, z) for z in (1.2, 1.8)] for y in (-.7, .7)], art.GLASS)
    lamps = [demo_car.patch([[(-2.61, y, z) for z in (.7, .95)] for y in (side*.6, side*.85)], art.LAMP) for side in (1, -1)]
    return demo_car.join(box, pane, *lamps), wheel(4, .36)


def broad(along, across, part, i):
    """A band of the first colour over the middle of the car and along its sides, with an edge of the second one."""
    away = np.where(part == 1, abs(across)-.45, abs(abs(across)-1.95)-.13)
    return demo_vinyls.two(away < 0, abs(away) < .02)


# What the shop calls a vinyl, the names of its part and of its picture, its group and level, how many colours it takes, and
# the rule for the places it covers. One is a prize that the shop never offers, one belongs to another car, and nobody has a
# picture of the last one.
VINYLS = (("GRIDLIGHT", "BIG_LOGO", "LOGO", 16, 1, 0, demo_vinyls.maker), ("Long Stripes", "LONG_STRIPES", "STRIPES", 2, 1, 3, broad),
          ("Claws, big and small", "CLAWS_7", "CLAWS_7", 12, 3, 1, demo_vinyls.tribal), ("Claws, big and round", "CLAWS_8", "CLAWS_8", 12, 1, 1, demo_vinyls.tribal),
          ("Mazda Body 1", CAR+"_BODY_1", "BODY_1", 17, 1, 2, demo_vinyls.wild), ("Van Body 1", "VAN_BODY_1", "BODY_1", 17, 1, 2, demo_vinyls.wild),
          ("Prize", "SAMANTHA", "PRIZE", 15, 1, 0, demo_vinyls.flag), ("Lost", "LOST", "LOST", 5, 1, 2, None))
# What style points unlock: how many it takes, the kind of the prize and its name. Points never bring the big logo.
PRIZES = (1200, 0, "STRIPES1"), (700, 0, "TRIBAL1"), (3400, 0, "TRIBAL3"), (5100, 2, "ALLCARS_BODY_1"), (900, 0, "TEAR1")
CORNER = 446, 64                  # The first row of the corner of a skin that has paints of its own, and its columns.


def vinyls(car):
    """The parts and the pictures of a skin for each vinyl of the car: colours or shares of them, and how much of the paint it covers."""
    place = car.unfolded()
    found = {}
    for number, (_, part, _, _, _, _, rule) in enumerate(VINYLS):
        if rule:
            colours, cover = rule(*place, number % 2)
            around = float(rule is demo_vinyls.wild)  # This one fills the whole picture, also where no paint is.
            found[part] = np.rint(colours).astype(np.uint8), np.rint(128*np.where(place[2] < 0, around, cover)).astype(np.uint8)
    return found


# The slot of the places for stickers in each zone of a car, with the names of the parts for its layouts and the form of a place.
ZONES = {"windshield": (20, ("FRONT_WINDOW",), "WIDE"), "rear window": (21, ("REAR_WINDOW",), "WIDE"), "left door": (22, ("LEFT_DOOR",), "RECT"),
         "right door": (23, ("RIGHT_DOOR",), "RECT"), "left panel": (24, ("LEFT_QUARTER_MEDIUM", "LEFT_QUARTER_SMALL"), "RECT"),
         "right panel": (25, ("RIGHT_QUARTER_MEDIUM", "RIGHT_QUARTER_SMALL"), "RECT"), "hood": (19, ("HOOD_MEDIUM", "HOOD_SMALL"), "SQUARE")}
# The names of the makers and of their parts, what is on their stickers and whether those have a second colour, and which pictures there are.
# The first has built the car, and nobody has a picture of the last one.
MAKERS = ((MAKER, MAKER, "ring", None, None), ("NOODLES", "NOODLES", "star", None, None), ("EXTREMEDIMENSION", "EXTRDIMENSION", "kite", (226, 40, 32), None),
          ("PAPER", "PAPER", "bolt", None, ("WHITE_WIDE",)), ("LOST", "LOST", "disc", None, ()))
WHITE, BLACK = (244, 244, 244), (18, 18, 20)


def outside(surface, spots, axis):
    """Places a little above the paint of a car, where the outermost of its faces is along an axis. spots has the two other coordinates."""
    others = [i for i in range(3) if i != axis]
    a, b, c = np.moveaxis(surface.xyz[surface.faces[surface.mat == art.PAINT]], 1, 0)
    u, v, way = b-a, c-a, np.asarray(spots)[:, None]-a[None][:, :, others]
    whole = u[:, others[0]]*v[:, others[1]]-u[:, others[1]]*v[:, others[0]]
    whole = np.where(abs(whole) < 1e-9, np.inf, whole)
    s = (way[:, :, 0]*v[:, others[1]]-way[:, :, 1]*v[:, others[0]])/whole
    t = (way[:, :, 1]*u[:, others[0]]-way[:, :, 0]*u[:, others[1]])/whole
    high = np.where(np.isfinite(whole) & (s > -1e-6) & (t > -1e-6) & (s+t < 1+1e-6), a[:, axis]+s*u[:, axis]+t*v[:, axis], -np.inf).max(1)
    found = np.empty((len(high), 3))
    found[:, others], found[:, axis] = spots, high+.002
    return found


def places(car):
    """The places for stickers on a car: for each layout of each zone some surfaces a little above it, with a sticker from 0 to 1 on each."""
    body = demo_car.join(car.body(), car.hood())

    def lies(zone, left, right, top, bottom):
        side = {"left": 1, "right": -1}.get(zone.split()[0])
        along, down = np.linspace(left, right, 9), np.linspace(top, bottom, 7)
        if side is None:
            grid = outside(body, [(x, y) for y in along for x in down], 2)
        else:
            grid = outside(body, [(x, z) for x in along for z in down], 1)*[1, side, 1]
        return demo_car.patch(grid.reshape(9, 7, 3), art.PAINT, (0, 0, .4))

    def window(end):
        return demo_car.patch([[car.banner(end, u, v) for v in (0, 1)] for u in np.linspace(0, 1, 9)], art.PAINT, (0, 0, .6))

    found = {zone: [[lies(zone, *row) for row in rows] for rows in layouts] for zone, layouts in car.zones().items()}
    return {"windshield": [[window(1)]], "rear window": [[window(-1)]], **found}


def stickers():
    """The pictures of the makers, by the names of their textures."""
    found = {}
    for name, short, sign, second, some in MAKERS:
        for ink, rgb in (("WHITE", WHITE), ("BLACK", BLACK)):
            for form in demo_decals.SIZES:
                if some is None or f"{ink}_{form}" in some:
                    found[f"{short}_{ink}_{form}"] = demo_decals.picture(name[:8], sign, second, form, rgb)
    return found


def painted(colours, cover):
    """Both pictures as the game has them. The mask is grey, and the lowest byte of a texel counts."""
    rest = np.full((*cover.shape, 1), 255, np.uint8)
    return np.dstack((colours, rest)), np.dstack((cover, cover, cover, rest))


def write(folder):
    """The files of one made-up car with two or more parts of each kind, and what it was made from.

    Three rivals drive this car too, two of them with stripes or parts that no shop sells, and a van is in the traffic.
    """
    folder = Path(folder)
    car, geometry, parts = demo_car.Car("COUPE"), Geometry(), []
    names = {art.PAINT: ("CARSKIN", CAR+"_SKIN1"), art.GLASS: (art.GLASS, "WINDOW_FRONT"), art.UNDER: ("BOTTOM", "CARBOTTOM"),
             art.CHROME: ("CHROME", "CHROME_MAP"), art.TIRE: ("RUBBER", CAR+"_TIRE"), art.RIM: ("MAGSILVER", "NOVA_WHEEL"),
             art.WHEEL_BACK: ("PLAINNOTHING", "TIREBACK"), art.PLATE: ("LICENSEPLATE", "LICENSE_PLATE")}

    def part(name, slot, level=0, number=0, model=None, owner=CAR, brand="", **more):
        parts.append((name, owner, name, brand, slot, level, number, [model], more))

    def solid(name, surface, more=0, names=names, markers=()):
        geometry.add(name, named(split(surface, more), names), markers)
        return name

    body = car.dress(car.body())
    corners = body.xyz[body.faces]
    roof = (body.mat == art.PAINT) & (corners[:, :, 2].min(1) > car.h-.0451)
    mirrors = (corners[:, :, 2].min(1) > car.deck-.0201) & (abs(corners[:, :, 1]).min(1) > .839*car.b)
    left, plate = corners[:, :, 1].mean(1) > 0, body.mat == art.PLATE
    shell = (body.mat != art.PAINT) & ~plate
    part("SHELL", 0, model=solid(CAR+"_BASE_A", only(body, shell)))
    part("SIDES", 5, model=solid(CAR+"_KIT00_BODY_A", only(body, ~(shell | roof | mirrors | plate)), 1))
    part("LEFT MIRROR", 3, model=solid(CAR+"_KIT00_LEFT_SIDE_MIRROR_A", only(body, mirrors & left)))
    part("RIGHT MIRROR", 4, model=solid(CAR+"_KIT00_RIGHT_SIDE_MIRROR_A", only(body, mirrors & ~left)))
    part("ENGINE", 12, model=solid(CAR+"_KIT00_ENGINE_A", demo_car.box((.9, -.4, .4), (1.5, .4, .7), art.CHROME)))
    tail = 1.02*car.tail
    kinds = {"front bumper": ("FRONT_BUMPER", lambda i: car.bumper(1, i)), "rear bumper": ("REAR_BUMPER", lambda i: car.bumper(-1, i)),
             "skirts": ("SKIRT", car.skirts), "hood": ("HOOD", car.hood), "headlights": ("HEADLIGHT", lambda i: car.lamps(1, i)),
             "taillights": ("BRAKELIGHT", lambda i: car.lamps(-1, i)),
             "roof scoop": ("ROOF", lambda i: demo_car.join(only(body, roof), *[car.scoop()]*i)), "spoiler": ("SPOILER", lambda i: car.spoiler(i-1))}
    for kind, (word, shape) in kinds.items():
        for i, level in enumerate((0, *OFFERS[kind])):
            name, markers, dressed, more = f"{CAR}_KIT{i:02}_{word}", [], names, {}
            if kind == "spoiler" and not i:
                part(name, kits.SLOTS[kind], model=name+"_A")   # Nobody has this model, as with many stock spoilers.
                continue
            style = min(i, 2 if kind in ("skirts", "hood") else 3)
            whole = car.dress(shape(style), kind == "spoiler")
            if kind == "rear bumper":
                markers = [(side+"_EXHAUST", marker(place)) for side, place in zip(("LEFT", "RIGHT"), car.pipes(style))]
                markers.append(("REAR_LICENSE_PLATE", marker((tail, 0, .52))))
            if kind.endswith("lights"):
                word = "HEADLIGHT" if kind == "headlights" else "BRAKELIGHT"
                light = art.LAMP if kind == "taillights" else demo_car.mesh.HEADLAMP
                # A lamp and the glass before it, on either side.
                pieces, dressed = [], {}
                for number, side in enumerate(("LEFT", "RIGHT")):
                    here = only(whole, (whole.xyz[whole.faces][:, :, 1].mean(1) > 0) == (side == "LEFT"))
                    glass = demo_car.mesh.Surface(here.xyz+[.015 if kind == "headlights" else -.015, 0, .01], here.faces, here.mat*0+10+number, here.uv, here.normals)
                    pieces += [demo_car.mesh.Surface(here.xyz, here.faces, here.mat*0+20+number, here.uv, here.normals), glass]
                    dressed[20+number] = (word, key(f"{name}_{side}"))
                    dressed[10+number] = (word+"GLASS", key(f"{name}_GLASS_{side}"))
                    if kind == "taillights" and i:  # Behind the lamp is a dark frame that names the lamp's own picture.
                        x, y, z = car.brakes()[number]
                        pieces.append(demo_car.patch([[(x+.02, across, up) for up in (z-.07, z+.07)] for across in (y-.24, y+.24)], 30+number, (0, 0, .7)))
                        dressed[30+number] = ("CARBONFIBER", key(f"{name}_{side}"))
                if kind == "taillights" and i:      # The third brake light is a thin strip on its own.
                    x, _, z = car.brakes()[0]
                    pieces.append(demo_car.patch([[(x-.01, across, z+up) for across in np.linspace(-.2, .2, 9)] for up in (.1, .115)], 29, (0, 0, .7)))
                    dressed[29] = (word, key(f"{name}_CENTRE"))
                whole = demo_car.join(*pieces)
                more["TEXTURE_NAME"] = key(name)
                lit = car.brakes() if kind == "taillights" else car.beams(style)
                markers = [(f"{side}_{word}", marker(place)) for side, place in zip(("LEFT", "RIGHT"), lit)]
                assert light
            solid(name+"_A", whole, 1, dressed, markers)
            part(name, kits.SLOTS[kind], level, i, name+"_A", brand="NOHATCHBACK" if kind == "spoiler" and i == 3 else "", **more)
    part("LOST BUMPER", 1, 1, 9, "NOBODY_HAS_THIS")
    hub = np.eye(4)
    hub[3, 1] = .15
    part("WHEEL", 17, model=solid(CAR+"_KIT00_WHEEL_A", wheel(5, demo_car.RADIUS), markers=[(0xea8dfb05, hub)]))

    def pipe(style):
        shape = car.exhaust(style)
        return demo_car.mesh.Surface(shape.xyz+[.02, 0, 0], shape.faces, shape.mat, shape.uv, shape.normals)
    dark = {**names, art.UNDER: ("PIPE_INSIDE", 0)}
    part("PIPE", 15, model=solid(CAR+"_KIT00_EXHAUST_A", pipe(0), 0, dark))
    shared = {"WHEELS": Geometry(), "EXHAUST": Geometry(), "PLATES": Geometry()}
    for brand in ("KITE", "NOVA"):
        part(brand, kits.RIM_BRANDS, owner="")
    for i, (brand, level, size) in enumerate((("NOVA", 1, TYRE), ("KITE", 2, TYRE), ("NOVA", 3, TYRE), ("NOVA", 1, 25), ("KITE", 4, TYRE))):
        name = f"{brand}_STYLE0{i}_{size}"
        shared["WHEELS"].add(name+"_A", named(wheel(6+2*i, demo_car.RADIUS*size/TYRE), names))
        part(name, 17, level, i, name+"_A", "WHEELS", brand, OUTER_RADIUS=size, TEXTURE_NAME=key(brand))
    for i, level in enumerate((1, 3)):
        name = f"EXHAUST_STYLE0{i}"
        shared["EXHAUST"].add(name+"_A", named(pipe(i+1), {**dark, art.CHROME: ("EXHAUST_TIP", "CHROME_MAP")}))
        part(name, 15, level, i, name+"_A", "EXHAUST")
    # A rival has paint, stripes in his colours, stickers on his doors and lights of his own.
    for name, rgb in (("RED", (210, 30, 40)), ("LIME", (120, 230, 20)), ("NAVY", (20, 30, 90))):
        part(name+"_PAINT", 30, 1, len(parts), owner="", brand="GLOSS", MATERIAL=key("REGPAINTBLUE"), **dict(zip(("RED", "GREEN", "BLUE"), rgb)))
        part(name+"_INK", 30, 1, len(parts), owner="", **dict(zip(("RED", "GREEN", "BLUE"), rgb)))
    for title, name, picture, group, level, colours, _ in VINYLS:
        parts.append((title, "", name, "", 31, level, group, [None], dict(TEXTURE_NAME=key(name), TEXTURE=picture, REMAP=int(colours > 0), NUMREMAPCOLOURS=colours)))
    for name, short, *_ in MAKERS:
        for ink in "BLACK", "WHITE":
            parts.append((f"{name} ({ink})", "", f"{short}_{ink}_DECAL", name, 58, 0, 0, [None], dict(NAME=key(f"{short}_{ink}"))))
    part("SMOKE", 115, 1, 1, owner="", MATERIAL=key("GREENGLASS"))
    part("GLOW", 116, 1, 1, owner="", RED=0, GREEN=200, BLUE=100, ALPHA=255)
    part("DIM GLOW", 116, 1, 2, owner="", RED=0, GREEN=0, BLUE=100, ALPHA=128)
    label = {i: ("DECAL", f"DUMMY_DECAL{i+1}") for i in range(8)}

    def area(word, slot, rows, form):
        """The places of a zone, one after the other."""
        rows = [demo_car.mesh.Surface(row.xyz, row.faces, row.mat*0+i, row.uv, row.normals) for i, row in enumerate(rows)]
        part(word, slot, model=solid(f"{CAR}_{word}_A", demo_car.join(*rows), names=label), SIZE=key("MEDIUM"), SHAPE=key(form))
    for zone, layouts in places(car).items():
        slot, words, form = ZONES[zone]
        for word, rows in list(zip(words, layouts, strict=True))[::-1]:
            area(word, slot, rows, form)
    # A wide body is the sides, the bumpers and the skirts in one. It has its own places for stickers, and more room for its wheels.
    sides = [*map(car.dress, (car.bumper(1, 3), car.bumper(-1, 2), car.skirts(1))), only(body, ~(shell | roof | mirrors | plate))]
    wide = demo_car.join(*(demo_car.mesh.Surface(car.flared(s.xyz, 1), s.faces, s.mat, s.uv, s.normals) for s in sides))
    part("WIDE BODY", 6, 4, 1, solid(CAR+"_WIDE1_A", wide, markers=[
        *((side+"_EXHAUST", marker(place)) for side, place in zip(("LEFT", "RIGHT"), car.pipes(2))), ("REAR_LICENSE_PLATE", marker((tail, 0, .52)))]))
    for zone, layouts in places(car).items():
        if zone.endswith(("door", "panel")):
            slot, words, form = ZONES[zone]
            rows = [demo_car.mesh.Surface(car.flared(row.xyz, 1)+[0, .002*np.sign(row.xyz[0, 1]), 0], row.faces, row.mat, row.uv, row.normals) for row in layouts[-1]]
            area(f"WIDE1_DECAL_{words[0].removesuffix('_MEDIUM')}_RECT_MEDIUM", slot+4, rows, form)
    street, (hull, tyre) = Geometry(), van()
    street.add("VAN_BASE_A", named(hull, {art.PAINT: ("TRAFFIC", "VAN_SKIN1"), art.GLASS: ("TRAFFICWINDOWS", "WINDOW_REAR"), art.LAMP: ("BRAKELIGHT", key("VAN_BRAKELIGHT_LEFT"))}))
    street.add("VAN_TIRE_A", named(tyre, {art.TIRE: ("RUBBER", "VAN_TIRE"), art.RIM: ("MAGSILVER", "VAN_TIRE"), art.WHEEL_BACK: ("PLAINNOTHING", "TIREBACK")}))
    part("VAN BODY", 0, model="VAN_BASE_A", owner="VAN")
    part("VAN WHEEL", 17, model="VAN_TIRE_A", owner="VAN")
    # The plate faces to its own -X.
    flat = demo_car.patch([[(-.002, y, z) for z in (-.06, .06)] for y in (.26, -.26)], art.PLATE, (1, 0, 0))
    shared["PLATES"].add(kits.PLATE, named(flat, names))

    pictures = {name: demo_car.pictures(lamp=lamp) for name, lamp in (("", 0), ("KIT01", 1))}
    stock = pictures[""]
    lit = {f"{CAR}_KIT{i:02}_{word}_ON": pictures["KIT01" if i else ""][material]
           for i in (0, 1) for word, material in (("BRAKELIGHT", art.LAMP), ("HEADLIGHT", demo_car.mesh.HEADLAMP))}
    metal = np.full((16, 16, 4), 210, np.uint8)
    metal[:, :, 3] = 255
    empty = np.zeros((16, 16, 4), np.uint8)
    own = {CAR+"_DOORLINE": car.lines(), CAR+"_DOORLINE_WIDEBODY": car.lines(True), CAR+"_TIRE": stock[art.TIRE], CAR+"_BADGING": (empty, 0, 1), **lit}
    everywhere, white = {"CARBOTTOM": stock[art.UNDER], "LICENSE_PLATE": stock[art.PLATE]}, np.full((8, 8, 4), 235, np.uint8)
    yellow = white*np.array([1, .8, .1, 1])
    pictures = {part: painted(*pair) for part, pair in vinyls(car).items()}
    layers = {f"{CAR}_{picture}{end}": image for _, name, picture, *_ in VINYLS if name in pictures and not name.startswith("VAN")
              for end, image in zip(("", "_MASK"), pictures[name])}
    # Four places in a corner of a skin are for parts with a paint of their own.
    corner = np.zeros((demo_car.SIDE, demo_car.SIDE, 4), np.uint8)
    corner[:, :, 3], (row, column) = 0xbf, CORNER
    for i, rgb in enumerate(((255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 0, 255))):
        corner[row:, i*column//4:(i+1)*column//4, :3] = rgb
    common = {"NOVA_WHEEL": metal, "NOVA_WHEEL_INNER_MASK": metal, **stickers(), "VAN_SKIN1": white, "VAN_SKIN2": white//4, "VAN_SKIN3": yellow,
              "VAN_BRAKELIGHT_ON": stock[art.LAMP], "DUMMY_SKIN1": corner}
    many = [(slot, name) for slot, name in ((1, f"{CAR}_KIT03_FRONT_BUMPER"), (11, f"{CAR}_KIT02_SPOILER"), (17, f"NOVA_STYLE00_{TYRE}"), (15, "EXHAUST_STYLE01"))]
    rides = [("Anvil_Coupe_1", CAR, [*many, (19, "LEFT_DOOR"), (30, "RED_PAINT"), (31, "LONG_STRIPES"), (32, "BIG_LOGO"), (33, "LONG_STRIPES"), (42, "LIME_INK"),
                                     (43, "NAVY_INK"), (38, "NAVY_PAINT"), (41, "LIME_PAINT"), (84, "NOODLES_WHITE_DECAL"), (115, "SMOKE"), (116, "GLOW")]),
             ("BIRCH_COUPE_2", CAR, [(6, "WIDE BODY"), (30, "NAVY_PAINT"), (100, "NOODLES_WHITE_DECAL")]), ("CEDAR_3", CAR, [(30, "LIME_PAINT")]),
             ("NOBODY", CAR, [(30, "NO SUCH PAINT")])]
    mounts = [((axle, side*.7, demo_car.RADIUS), demo_car.RADIUS, .2, side*.94*car.b, side*1.02*car.b)
              for axle, side in ((car.axles[0], 1), (car.axles[0], -1), (car.axles[1], -1), (car.axles[1], 1))]
    corners = [((x, side*.7, .36), .36, 0, side*.97, 0) for x, side in ((1.3, 1), (1.3, -1), (-1.6, -1), (-1.6, 1))]
    files = {"Global/GLOBALB.BUN": globalb(parts, [("OTHER", 25, mounts), (CAR, TYRE, mounts), ("VAN", 0, corners, (30., (1, 2, 3))),
                                                   ("BUS", 0, corners, (0., (1,)))],
                                           [*(material(name) for name in ("CARSKIN", "REGPAINTBLUE", "CHROME", "MAGSILVER", "EXHAUST_TIP", "PIPE_INSIDE", "HEADLIGHTGLASS")),
                                            material("GREENGLASS", high=(.2, .8, .4)), material("BRAKELIGHT"), material("HEADLIGHT"),
                                            material("CARBONFIBER", .02, (.04, .04, .04))], everywhere),
             "FrontEnd/FrontB.lzc": presets(rides), "Cars/VAN/GEOMETRY.BIN": bytes(street.raw), "Cars/VAN/TEXTURES.BIN": textures({"VAN_TIRE": stock[art.TIRE]}),
             f"Cars/{CAR}/VINYLS.BIN": textures(layers, paletted=True), "Cars/TEXTURES.BIN": textures(common), f"Cars/{CAR}/GEOMETRY.BIN": bytes(geometry.raw),
             f"Cars/{CAR}/TEXTURES.BIN": textures(own),
             **{f"Cars/{name}/GEOMETRY.BIN": bytes(shape.raw) for name, shape in shared.items()}}
    for name, raw in files.items():
        (folder/name).parent.mkdir(parents=True, exist_ok=True)
        (folder/name).write_bytes(raw)
    return car


# ------------------------------------------------------------------ sounds

def packed(pcm, last=0., before=0.):
    """These samples in EA's ADPCM, and the last two that somebody hears who plays them. Every frame of 28 takes the filter and
    the step with the smallest error."""
    raw = b""
    for start in range(0, len(pcm), 28):
        frame, best = [*map(float, pcm[start:start+28]), *[0.]*28][:28], None
        for which, shift in product(range(4), range(13)):
            one, two, codes, error = last, before, [], 0.
            for wanted in frame:
                guess = one*sounds.LAST[which]+two*sounds.BEFORE[which]
                code = min(max(round((wanted-guess)/2**(12-shift)), -8), 7)
                one, two, error = guess+code*2**(12-shift), one, error+(guess+code*2**(12-shift)-wanted)**2
                codes.append(code & 15)
            if best is None or error < best[0]:
                best = error, which << 4 | shift, codes, one, two
        _, head, codes, last, before = best
        raw += bytes([head, *(a << 4 | b for a, b in zip(codes[::2], codes[1::2]))])
    return raw, last, before


def tags(**values):
    """The header of a sound. A name says the number of its tag, such as x85."""
    raw = b"PT\0\0"
    for name, value in values.items():
        size = next(n for n in (1, 2, 3, 4) if -1 << 8*n-1 <= value < 1 << 8*n-1)
        raw += bytes([int(name[1:], 16), size])+value.to_bytes(size, "big", signed=True)
    return raw+b"\xff"


def engine_code(curves, slow, loud, small=(), room=0):
    """A program for the sounds of one side of an engine, with its curves as the game stores them. Nobody here runs it.

    loud says how loud each of its loops is, small which of the two tables that nobody knows have bytes, and room where the tables begin.
    """
    def along(values, count):
        return np.interp(np.linspace(0, 1, count), np.linspace(0, 1, len(values)), values)
    at = np.arange(1024)/1023
    half, full = np.linspace(200, 40, 128), 24000      # What is full, only the tables know.
    parts = [(3, 2, np.array(loud)), *((1024, 2, full*along(values, 128)) for values in (*curves.loud, *curves.slow)),
             *((1024, 1 if i in small else 2, half) for i in range(2)), (1024, 2, sounds.RECORDED*along(curves.speed, 1024)/slow),
             (1023, 2, full*np.cos(np.pi/2*at)), (32767, 1, np.arange(128) == 0), (32767, 1, np.arange(128) > 0)]
    # Some of its bytes look a little like the head of a table.
    raw = np.random.default_rng(room).integers(0, 256, 0x400+4*room, np.uint8).tobytes()+struct.pack("<2H2If", 2, 128, 0, 1024, .5)
    for most, size, values in parts:
        raw += struct.pack("<2H2If", size, len(values), 0, most, (len(values)-1)/most)+np.rint(values).astype(f"<u{size}").tobytes()
    return raw+bytes(12)


def sound_bank(clips, small=(), code=bytes(0x5c)):
    """A .abk with a clip at each place from the first on, or None. The places in small are packed. code is the program that
    plays the sounds of a bank."""
    table, heads, data, size = [0], b"", b"", 0x14+4*(len(clips)+1)
    room = size+64*len(clips)     # The samples begin behind all headers.
    for place, clip in enumerate(clips, 1):
        if clip is None:
            table.append(0)
            continue
        pcm = np.rint(clip.pcm).astype("<i2")
        loop = dict(x86=clip.loop[0], x87=clip.loop[1]-1) if clip.loop else {}
        table.append(size+len(heads)-0x14-4*place)
        heads += tags(x80=2, x84=int(clip.rate), x85=len(pcm), **loop, x88=room+len(data), **({} if place in small else dict(xa0=8)))
        data += packed(pcm)[0] if place in small else pcm.tobytes()
        data += bytes(-len(data) % 4)
    assert len(heads) <= room-size
    raw = struct.pack("<4s2HI8x", b"BNKl", 5, len(table), room+len(data))+struct.pack(f"<{len(table)}I", *table)+heads.ljust(room-size, b"\0")+data
    return struct.pack("<4s12xII8xII8x", b"ABKC", 1, 0x30+len(code)+len(raw), 0x30+len(code), len(raw))+code+raw


TUNED = 6, 1900                   # Cylinders of the last family, and the speed of its slow loops.
LOUD = 30000, 21000, 24000, 6000  # The table for the loudness of its loops.


def tuned(random, level, exhaust):
    """Four loops as the engines of the game have them: all play one note, some of them an octave higher.

    Somebody recorded them at other speeds and changed their rates. The second and the third are louder than the others.
    """
    found, (cylinders, turns) = [], TUNED
    for octave, other, loud in ((1, 1.3, .7), (2, .8, 1.), (1, .85, 1.), (2, 1.2, .7)):
        loop = demo_sounds.motor(random, cylinders, .15, octave*turns*other, level, exhaust)
        rate = round(loop.rate*octave*turns/loop.speed)
        found.append(replace(loop, pcm=np.rint(loop.pcm*loud), rate=rate, speed=loop.speed*rate/loop.rate))
    return found


def write_sounds(folder):
    """The banks of the game with the made-up sounds of demo_sounds.py, and one family of engines that somebody changed as in the game.

    Returns what the converter should make of them, for soundbank.BANKS.
    """
    found, random = demo_sounds.banks(), np.random.default_rng(21)
    engines = {name: [loops[:4], loops[4:8]] for name, loops in found.items() if name.startswith("engine")}
    loud = dict.fromkeys(engines, (0, 1, 2, 3))        # These numbers only count the loops.
    for level in range(4):
        name = f"engine 3 {level}"
        engines[name], loud[name] = [tuned(random, level, exhaust) for exhaust in (False, True)], LOUD
        shares = [max(value/max(LOUD), .25) for value in LOUD]
        found[name] = soundbank.engine(*([replace(loop, level=share) for loop, share in zip(side, shares)] for side in engines[name]), found[name][8:],
                                       found[name].curves)
    found["rivals"] = soundbank.rivals(found)
    programs = {}
    common, another = found["common"], found["nitrous"][1]
    files = {"GLOBAL/FE_COMMON": [*common[:6], *[another]*4, common[6], another], "IG_GLOBAL/WIND_00": common[7:8], "IG_GLOBAL/SCRAPE": common[8:9],
             "IG_GLOBAL/IMPACT": [*common[9:], another], **{"SKIDS/"+file: found[name] for name, file in sounds.TYRES.items()},
             **{"NOS/"+file: found[name] for name, file in sounds.NITROUS.items()}}
    for family, level in product(range(4), range(4)):
        path, name = f"CAR_{family}/ENG_UG_{level}/", f"engine {family} {level}"
        for number, (side, loops) in enumerate(zip(("ENG", "EXH"), engines[name])):
            curves, bank = found[name].curves, path+f"C{family}U{level}_M0_{side}"
            files[bank] = loops
            programs[bank] = engine_code(replace(curves, loud=curves.loud[number], slow=curves.slow[number]), loops[0].speed, loud[name],
                                         [(), (0,), (1,), (0, 1)][level], family+4*number)
        files[path+"SHIFTING_"+sounds.SHIFTS[level]] = found[name][8:]
    for name, clips in files.items():
        path = Path(folder)/sounds.BANK.format(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(sound_bank(clips, (3, 11) if "FE_COMMON" in name else (), programs.get(name, bytes(0x5c))))
    return found


def song(pcm, sizes, whole=(), rate=songs.RATE):
    """A piece of a file with streams, like the music: samples with a column for each side, in blocks of these sizes. On the left side,
    the frames with these numbers have their samples as they are. The second result is what somebody hears who plays it."""
    pcm, blocks, start = np.rint(pcm).astype(int), b"", 0
    sides = pcm.shape[1]
    raw, past, heard = [b""]*sides, [(0., 0.)]*sides, [[] for _ in range(sides)]
    assert sum(sizes) == len(pcm)
    for size in sizes:
        begins = [len(side) for side in raw]
        for side in range(sides):
            for at in range(start, start+size, 28):
                part = pcm[at:min(at+28, start+size), side]
                if side == 0 and len(heard[0]) in whole:
                    # The two samples for the next frame are others than the last ones here.
                    past[0] = float(part[-1]+90), float(part[-2]-70)
                    frame = b"\xee"+struct.pack(">30h", *map(int, past[0]), *part, *[0]*(28-len(part)))
                else:
                    frame, *past[side] = packed(part, *past[side])
                raw[side] += frame
                heard[side].append(len(part))
        parts = [whole_side[begin:] for whole_side, begin in zip(raw, begins)]
        data = struct.pack(f"<{1+sides}I", size | 1 << 31, *(sum(map(len, parts[:side])) for side in range(sides)))+b"".join(parts)
        data += bytes(-len(data) % 4)
        blocks += struct.pack("<4sI", b"SCDl", 8+len(data))+data
        start += size
    # Half of the songs leave out their rate, which stands for this one.
    head = tags(x80=2, **({} if sides == 1 else dict(x82=sides)), **({} if len(pcm) % 2 and rate == songs.RATE else dict(x84=rate)), x85=len(pcm))
    head += bytes(-len(head) % 4)
    piece = struct.pack("<4sI", b"SCHl", 8+len(head))+head+struct.pack("<4s2I", b"SCCl", 12, len(sizes))+blocks+struct.pack("<4sI", b"SCEl", 8)
    used = (np.arange(28) < np.array(heard[0])[:, None]).reshape(-1)
    return piece, np.stack([sounds.unpacked(side, 0, len(used))[used] for side in raw], 1)


def write_songs(folder):
    """The file with the music, which has 27 short pieces. Returns what somebody hears of each one."""
    random, pieces, found = np.random.default_rng(12), b"", []
    for i in range(1+len(songs.SONGS)):
        # One is longer and has a few frames of the other kind. In another one, the blocks end within a frame.
        sizes, whole = {3: ([2800, 2800, 1130], (3, 100, 101)), 5: ([1000, 1390, 500], ())}.get(i, ([560, 280+i], ()))
        t = np.arange(sum(sizes))/songs.RATE
        pcm = np.stack([6000*np.sin(2*np.pi*(180+30*i+110*side)*t)+random.normal(0, 300, len(t)) for side in (0, 1)], 1)
        piece, heard = song(pcm, sizes, whole)
        pieces += piece+bytes(-len(piece) % 128)
        found.append(heard)
    path = Path(folder)/songs.FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pieces)
    return found


# ------------------------------------------------------------------ movies

def movie(pictures, pcm, rate, after=0):
    """A MAD file. Each picture consists of flat blocks: it has the brightness of every block of eight pixels, and both colors of every
    square of sixteen, all of them between -128 and 127. The sound has plain samples and a column for each side. So many pictures come
    behind its end."""
    raw, ends = b"", np.linspace(0, len(pcm), len(pictures)-after+1).astype(int)

    def part(tag, data):
        data += bytes(-len(data) % 4)
        return struct.pack("<4sI", tag, 8+len(data))+data
    for i, (bright, blue, red) in enumerate(pictures):
        rows, columns = blue.shape
        four = bright.reshape(rows, 2, columns, 2).transpose(0, 2, 1, 3).reshape(rows, columns, 4)
        means = np.concatenate((four, blue[:, :, None], red[:, :, None]), 2).reshape(-1).astype(int) & 255
        # A block has eight bits for its mean, and two that end its waves.
        bits = means[:, None] >> np.arange(7, -3, -1).clip(0) & 1
        bits[:, 8:] = 1, 0
        stream = np.packbits(np.pad(bits.reshape(-1), (0, -bits.size % 16)).astype(np.uint8)).view(">u2").astype("<u2").tobytes()
        raw += part(b"MADk", struct.pack("<6x3HxB2x", 33, 16*columns, 16*rows, 1)+stream)
        if i == 0:
            # FFmpeg reads the tags behind the one that starts a list.
            raw += part(b"SCHl", tags(x82=2, x83=0, x84=rate, x85=len(pcm)).replace(b"PT\0\0", b"PT\0\0\xfd"))
        if i < len(ends)-1:
            raw += part(b"SCDl", np.rint(pcm[ends[i]:ends[i+1]]).astype("<i2").tobytes())
        if i == len(ends)-2:
            raw += part(b"SCEl", b"")
    return raw


def film(count, seed, rows=16, bars=0, black=0):
    """Pictures for movie(), 512 pixels wide. A bright stripe goes to the right by a block in each one. Bars are blocks at the top and at
    the bottom, and the first pictures are black."""
    random, found = np.random.default_rng(seed), []
    for i in range(count):
        bright, blue, red = np.full((2*rows, 64), -112), np.zeros((rows, 32), int), np.zeros((rows, 32), int)
        if i >= black:
            inside = slice(bars, 2*rows-bars)
            bright[inside] = -60+random.integers(0, 50)
            bright[inside, (4+i) % 64] = 100
            blue[bars//2:rows-bars//2, :16], red[bars//2:rows-bars//2, 16:] = 60, 45
        found.append((bright, blue, red))
    return found


STORY = {0: ("01_DAY", "02_FAN", "02_FAN"), 7: ("05_ENG", "", "06_SAM"), 9: ("", "07_GOD", "06_SAM")}  # Before a race, after a win and a loss.


def write_movies(data, root):
    """The movies of the game in another language, all of them short, and a career that names most of them. Returns their pictures."""
    films, events = {}, b""
    for i, (name, count, more) in enumerate((
            ("logo_ger", 12, {}), ("THX_logo", 8, {}), ("e3_title", 21, dict(black=3)), ("GR01_DAY", 14, dict(bars=4)), ("GR02FANs", 7, {}),
            ("GR02FANe", 6, {}), ("GR04GUMs", 6, dict(rows=32, bars=8)), ("GR05_ENG", 6, {}), ("GR06_SAM", 5, {}), ("GR07_GOD", 9, {}),
            ("ger_drag", 5, {}), ("GR_DRIFT", 5, {}))):
        rate = 48000 if "ger" in name and i == 0 else 44100
        t = np.arange(round(count*1001/30000*rate)+rate*(name == "THX_logo"))/rate
        pcm = np.stack([8000*np.sin(2*np.pi*(400+40*i+300*side)*t) for side in (0, 1)], 1)
        films[name] = film(count, i, **more)
        path = data/"Movies"/f"{name}.mad"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(movie(films[name], pcm, rate, 2*(name == "GR07_GOD")))
    for number, (before, won, lost) in STORY.items():
        raw = bytearray(0x14c)
        struct.pack_into("<I", raw, 0, number)
        for at, name in ((0xac, before), (0xc4, won), (0xb8, lost)):
            struct.pack_into("<12s", raw, at, name.encode())
        events += raw
    front = data/"FrontEnd/FrontB.lzc"
    front.write_bytes(front.read_bytes()+chunk(0x80034a00, chunk(0x34a02, events)))
    titles = {0: "THE FIRST ONE", 7: "", 9: "NOODLES & NEON"}
    (root/"career.json").write_text(json.dumps(dict(events=[dict(id=number, title=title) for number, title in titles.items()])))
    return films


def write_papers(data, made):
    """The rankings, magazines, records and credits of scripts/papers.py in the files of the game. made is what papers.read()
    returns. The language has other texts too, and so has every table rows for something else."""
    names = b"".join(struct.pack("<I8s", i, name.lower().encode("ascii")) for i, name in enumerate(made["racers"]))
    maps = b""
    for event, row in enumerate(made["lists"]):
        cells = bytearray(40)
        for first, page in zip(papers.LISTS, row):
            cells[first:first+papers.PLACES] = bytes(page[::-1])
        maps += struct.pack("<I", event)+cells
    events = b""
    for event in range(career.SLOTS):
        raw = bytearray(career.RECORD)
        page, place = made["ranks"].get(str(event), (0, 0))
        # The kind of race of a page comes from its events, and an event of another kind gives no place.
        struct.pack_into("<3I", raw, 0, event, papers.RANKED if place else 0, career.MODES.index(made["modes"][page] if place else "drag"))
        struct.pack_into("<2h", raw, 0x34, page, place or 3)
        rewards = [(0, _key("SOMETHING"))]
        if str(event) in made["issues"]:
            rewards.append((1, _key(f"MAGAZINE_RACE_{made['issues'][str(event)]+1}")))
        struct.pack_into("<I", raw, 0x74, len(rewards))
        for i, row in enumerate(rewards):
            struct.pack_into("<2I", raw, 0x38+12*i, *row)
        events += raw
    tracks = b""
    for track in sorted({1000+int(course) % 1000 for course in made["records"]}):
        raw, drift = bytearray(0xfc), 1300 < track < 1400
        struct.pack_into("<h", raw, 0x6c, track)
        for back in (0, 1):
            goal = made["records"].get(str(track+convert.BACKWARD*back), 0)
            struct.pack_into("<i" if drift else "<f", raw, (0x88 if drift else 0x80)-4*back, 4*goal if drift else goal/.06-1)
        tracks += raw
    texts = {_key("EVENT_1_TITLE"): "Something else"}
    for issue, row in enumerate(made["magazines"]):
        name, about, number = (papers.NAME, papers.TEXT, issue+1) if issue < papers.RACES else (papers.TASK_NAME, papers.TASK_TEXT, issue-papers.RACES+1)
        texts[papers.numbered(*papers.SWAPPED.get(issue, (name, number)))] = row["title"].title()
        texts[papers.numbered(about, number)] = " ".join(row["text"]).capitalize()
    heads = {size: head for head, size in papers.HEADS.items()}
    for number, (size, line) in enumerate(made["credits"]):
        texts[_key(f"CREDITS_LINE_{number:05}")] = heads.get(size, "")+line
    texts[_key("CREDITS_LINE_00770")] = "Left out by the game"
    table, words = b"", b""
    for key, text in texts.items():
        table += struct.pack("<II", key, len(words))
        words += text.encode("cp1252")+b"\0"
    for name, raw in {"FrontEnd/FrontB.lzc": chunk(0x80034a00, chunk(0x34a02, events)+chunk(0x34a03, names+maps)), "Global/GLOBALB.BUN": chunk(0x34201, tracks),
                      "Languages/English.bin": chunk(0x39000, struct.pack("<IIII", 16, len(texts), 16, 16+len(table))+table+words)}.items():
        path = Path(data)/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)


def screen(name, things, files):
    """A screen of the menu with these objects, as screens.parse() returns them. files has the paths of the pictures that it asks for."""
    def field(tag, raw):
        return struct.pack("<2sH", tag, len(raw))+raw

    def part(tag, raw):
        return tag+struct.pack("<I", len(raw))+raw

    names, wanted, spots = b"", b"", {}
    for number, file in enumerate(files):
        spots[screens.key(file.rpartition("\\")[2].partition(".")[0])] = number
        wanted += struct.pack("<4x2I12x", len(names), 1)
        names += file.encode("ascii")+b"\0"
    objects = b""
    for thing in things:
        raw = field(b"Ot", struct.pack("<I", thing.kind))+field(b"On", thing.name.encode("ascii")+b"\0") + \
            field(b"OP", struct.pack("<3Ih", thing.number, thing.key, thing.flags, spots.get(thing.texture, -1))) + \
            (field(b"PA", struct.pack("<I", thing.parent)) if thing.parent else b"")+field(b"SA", thing.words.rstrip(b"\0"))
        raw = part(b"ObjD", raw)
        for key_, (length, then, tracks) in thing.scripts.items():
            body = field(b"Sh", struct.pack("<2I", key_, 0))+field(b"Sl", struct.pack("<I", length))+(field(b"Sc", struct.pack("<I", then)) if then else b"")
            for kind, at, size, ((time, base), *others) in tracks:
                body += field(b"FI", bytes([kind, size]))+field(b"To", struct.pack("<I", at))+field(b"Tb", struct.pack("<i", time)+base)
                if others:
                    body += field(b"Kd", b"".join(struct.pack("<i", time)+value for time, value in [(time, base), *others]))
            raw += part(b"Scrp", body)
        objects += part(b"FOb\xea", raw)
    body = part(b"PkHd", bytes(0x18)+name.encode("ascii")+b"\0")+part(b"Res\xcc", part(b"RsNm", names)+part(b"RsRq", struct.pack("<I", len(files))+wanted)) + \
        part(b"Obj\xcc", objects)
    return screens.MAGIC+struct.pack("<I", len(body))+body


def cover_tables(heads, models, backs, poses, variants, places):
    """The list of the covers. The first three have the keys of textures. A variant has the numbers of the heads, headlines, models, backgrounds and
    poses that it may have, and a place has those of its variants."""
    def options(row):
        return struct.pack("<16i", *row, *[-1]*(16-len(row)))

    rows = [[bytes(0xc)]*2, [struct.pack("<12xI", key_) for key_ in heads], [bytes(0xa8)], [struct.pack("<12xI", key_) for key_ in models],
            [struct.pack("<12xI4x", key_) for key_ in backs], [struct.pack("<12x11f", *pose) for pose in poses],
            [struct.pack("<16x5i4x", *map(len, lists))+b"".join(map(options, lists)) for lists in variants],
            [struct.pack("<12xi", len(row))+options(row) for row in places]]
    for table, size in zip(rows, covers.RECORDS, strict=True):
        assert all(len(row) == size for row in table)
    return chunk(covers.TABLES, struct.pack("<8I", *map(len, rows))+b"".join(b"".join(table) for table in rows))


def write_covers(data):
    """The covers of demo_covers.py in the files of the game, which write_papers() has made before, but each texture is only a small one.
    Returns what they are made of. One of the screens is packed."""
    random, (back, front), looks_ = np.random.default_rng(9), demo_covers.objects(), demo_covers.looks()
    pictures = {name: random.integers(0, 256, (16, 16, 4), np.uint8) for name in demo_covers.pictures()}
    pictures["SOLID"][:] = 255
    numbers = {screens.key(name): name for name in pictures}
    heads, models, backs = (list(dict.fromkeys(getattr(look, part) for look in looks_ if getattr(look, part))) for part in ("head", "model", "back"))
    variants = [[[heads.index(look.head)], [], [models.index(look.model) if look.model else -1], [backs.index(look.back)], [demo_covers.POSES.index(look.pose)]]
                for look in looks_]
    table = cover_tables(heads, models, backs, demo_covers.POSES, variants, [[number] for number in range(len(variants))])
    files = ["C:\\menu\\Solid.tga", "D:\\more\\blank.TGA"]
    root = Path(data)
    for name, raw in {"FrontEnd/FrontB.lzc": chunk(0x30203, screen("Other.fng", back[:1], files))+chunk(0x30203, screen(covers.BACK, back, files)) +
                      chunk(0x30210, bytes(4)+squeezed(screen(covers.FRONT, front, files))), "Global/GLOBALB.BUN": table}.items():
        (root/name).write_bytes((root/name).read_bytes()+raw)
    (root/covers.TEXTURES).write_bytes(textures(pictures))
    return covers.Design(back, front, lambda key_: pictures[numbers[key_]] if key_ in numbers else None, looks_)


def package(folder):
    """The same files in folder/data, and in folder/package what the converters need of a v19 package with this car."""
    data, root = Path(folder)/"data", Path(folder)/"package"
    car, stream = write(data), data/visuals.STREAM
    stream.parent.mkdir()
    stream.write_bytes(b"a city")
    for name, value in {"diagnostics/course.manifest.json": dict(sha256={visuals.STREAM: sha256(b"a city").hexdigest()}),
                        "garage/index.json": dict(cars=[CAR]), "nsfu.images.json": {}}.items():
        (root/name).parent.mkdir(parents=True, exist_ok=True)
        (root/name).write_text(json.dumps(value))
    return car, data, root


def another(root, folder):
    """The same package, but built from another city."""
    folder = Path(folder)/"package"
    for name in ("diagnostics/course.manifest.json", "garage/index.json", "nsfu.images.json"):
        (folder/name).parent.mkdir(parents=True, exist_ok=True)
        (folder/name).write_bytes((root/name).read_bytes())
    (folder/"diagnostics/course.manifest.json").write_text(json.dumps(dict(sha256={visuals.STREAM: sha256(b"another city").hexdigest()})))
    return folder
