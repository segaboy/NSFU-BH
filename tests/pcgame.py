# SPDX-License-Identifier: Apache-2.0
"""Write made-up cars into files like those of the PC game, so that the converters can be tested without it."""
from pathlib import Path
import struct
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import car_art as art
import convert
import demo_car
import kits
import looks

key = art.key
RECORD, TYPE = 0x30, 3216


def chunk(tag, raw):
    return struct.pack("<2I", tag, len(raw))+raw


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


def textures(pictures, before=0):
    """A TEXTURES.BIN of RGBA pictures. A picture may come with what its transparency is for and how it blends.
    before is the number of bytes in front of it in its file."""
    records, formats, hashes, pixels = b"", b"", b"", b""
    for name, picture in pictures.items():
        picture, alpha, blend = picture if isinstance(picture, tuple) else (picture, 0, 0)
        raw = np.asarray(picture, np.uint8)[:, :, [2, 1, 0, 3]].tobytes()
        height, width = np.shape(picture)[:2]
        records += struct.pack("<12x24sI8x5IHH6xB6xBB37x", name.encode()[:23], key(name), len(pixels), 0, len(raw), 0, len(raw),
                               width, height, 1, alpha, blend)
        hashes += struct.pack("<I4x", key(name))
        formats += struct.pack("<20xI8x", 21)
        pixels += raw
    head = chunk(0x33310001, struct.pack("<I28s64xI", 4, b"MADEUP", 17))+chunk(0x33310002, hashes)+chunk(0x33310004, records)
    head = chunk(0xb3310000, head+chunk(0x33310005, formats))
    node = chunk(0x33320001, struct.pack("<12xI", 17))
    pad = bytes(-(before+8+len(head)+8+len(node)+8) % 128)
    return chunk(0xb3300000, head+chunk(0xb3320000, node+chunk(0x33320002, pad+pixels)))


def material(name, low=.4, high=.8, sheen=.2):
    values = [1., low, low, low, 1., high, high, high, 0., .5, 9., 0., 0., 0., 0., 1., .5, .5, .5, 3., 0., 0., 0., 0., 1., sheen, sheen, sheen]
    return chunk(0x135200, struct.pack("<12xI4x28s28f", key(name), name.encode(), *values))


def globalb(parts, cars, materials, pictures):
    """GLOBALB.BUN. A part is its name, car, key, brand, slot, level, number, models and attributes. A car is its
    name, the size of its tyres and four wheels: place of the hub, radius, width and track."""
    names, records, attributes = b"\0", b"", b""
    for name, car, part, brand, slot, level, number, models, more in parts:
        records += kits.RECORD.pack(len(names), key(car), key(part), key(brand), slot, level, number, len(attributes)//8, len(more),
                                    *(key(model) if model else 0 for model in [*models, None, None, None, None][:4]))
        names += name.encode()+b"\0"
        attributes += b"".join(struct.pack("<2I", key(entry), value) for entry, value in more.items())
    boxes = ((0x34603, struct.pack("<8I", 0, 0, 0, 0, len(parts), 0, len(attributes)//8, 0)), (0x34604, records), (0x34605, attributes),
             (0x34606, names))
    rows = b""
    for name, tyre, wheels in cars:
        row = bytearray(TYPE)
        row[:len(name)] = name.encode()
        row[0xdc] = tyre
        for i, (hub, radius, width, track) in enumerate(wheels):
            struct.pack_into("<3f4x2f4xf", row, 0x120+0x30*i, *hub, radius, width, track)
        rows += bytes(row)
    raw = chunk(0x34600, bytes(8)+rows)+b"".join(materials)+chunk(0x80034602, b"".join(chunk(*box) for box in boxes))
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
    """A wheel around the origin. Its outer side is at y = 0 and faces to -y."""
    turn, middle = np.linspace(0, 2*np.pi, 25), (0, .09, 0)

    def circle(r, y):
        return [(r*np.cos(a), y, r*np.sin(a)) for a in turn]
    pieces = [demo_car.patch([circle(radius, .184), circle(radius, .02)], art.TIRE, middle), demo_car.patch([circle(radius, .02), circle(.7*radius, 0)], art.TIRE, middle),
              demo_car.patch([circle(.7*radius, 0), circle(.6*radius, .01)], art.RIM, middle), demo_car.patch([circle(.99*radius, .17), circle(.01, .17)], art.WHEEL_BACK, middle)]
    for i in range(spokes):
        a, wide = 2*np.pi*i/spokes, .05*radius
        out, side = np.array([np.cos(a), 0, np.sin(a)]), np.array([-np.sin(a), 0, np.cos(a)])*wide
        pieces.append(demo_car.patch([[out*r+side*s+[0, y, 0] for s in (-1, 1)] for r, y in ((.02, .03), (.35*radius, .02), (.62*radius, .012))], art.RIM, middle))
    return demo_car.join(*pieces)


def write(folder):
    """The files of one made-up car with two or more parts of each kind, and what it was made from."""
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

    body = car.body()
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
            whole = shape(style)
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
                whole = demo_car.join(*pieces)
                more["TEXTURE_NAME"] = key(name)
                if kind == "taillights":
                    markers = [(side+"_BRAKELIGHT", marker(place)) for side, place in zip(("LEFT", "RIGHT"), car.brakes())]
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
        shared["EXHAUST"].add(name+"_A", named(pipe(i+1), dark))
        part(name, 15, level, i, name+"_A", "EXHAUST")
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
    own = {CAR+"_DOORLINE": stock[art.PAINT], CAR+"_TIRE": stock[art.TIRE], CAR+"_BADGING": (empty, 0, 1), **lit}
    everywhere = {"CARBOTTOM": stock[art.UNDER], "LICENSE_PLATE": stock[art.PLATE], MAKER+"_WHITE_WIDE": empty}
    mounts = [((axle, side*.7, demo_car.RADIUS), demo_car.RADIUS, .2, side*.94*car.b)
              for axle, side in ((car.axles[0], 1), (car.axles[0], -1), (car.axles[1], -1), (car.axles[1], 1))]
    files = {"Global/GLOBALB.BUN": globalb(parts, [("OTHER", 25, mounts), (CAR, TYRE, mounts)],
                                           [material(name) for name in ("CARSKIN", "REGPAINTBLUE", "CHROME", "MAGSILVER", "PIPE_INSIDE", "HEADLIGHTGLASS")], everywhere),
             "Cars/TEXTURES.BIN": textures({"NOVA_WHEEL": metal}), f"Cars/{CAR}/GEOMETRY.BIN": bytes(geometry.raw), f"Cars/{CAR}/TEXTURES.BIN": textures(own),
             **{f"Cars/{name}/GEOMETRY.BIN": bytes(shape.raw) for name, shape in shared.items()}}
    for name, raw in files.items():
        (folder/name).parent.mkdir(parents=True, exist_ok=True)
        (folder/name).write_bytes(raw)
    return car
