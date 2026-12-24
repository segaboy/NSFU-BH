# SPDX-License-Identifier: Apache-2.0
"""The colours of the player's car: paints in three finishes, window tints and neon lights.

They come from the list of parts and the materials in the player's own game data. How both are stored
follows Michael Malura's re-nfsu, engine/assets/car_parts.cpp, and what a material does to the light its
shaders/car.vs.hlsl. See NOTICE. Changed for NSFU-BH: the car has one small table of light, so a paint
becomes four colours that src/looks.h mixes into it. The gloss paints look like the first four paints of
NSFU-BH, and the other finishes differ from them as they do in the original.
"""
import json
from pathlib import Path
import struct

import numpy as np

if __package__:
    from . import convert
    from .convert import require
else:
    import convert
    from convert import require

FILE = "looks.json"
FINISHES = "GLOSS", "METAL", "PEARL"
KINDS = "paint", "tint", "neon"          # In the order of the career's prices.
MOST = dict(paint=160, tint=31, neon=31)
SLOTS = dict(paint=30, tint=115, neon=116)
MATERIAL = 0x6ba02c05                    # The key of a part's material.
PART = struct.Struct("<12xI2B2xI4xH18x")  # Brand, slot, level, first attribute and their number.
HEAD = struct.Struct("<4s5B3x")
PAINT = struct.Struct("<3BB3BB3Bx3Bx")
TINT = struct.Struct("<3BBB3x")
NEON = struct.Struct("<3BB3Bx")
BYTES = HEAD.size+PAINT.size*MOST["paint"]+TINT.size*MOST["tint"]+NEON.size*MOST["neon"]


def boxes(raw):
    """The list of all parts of all cars: its records, attributes and names, and the number of parts."""
    for tag, start, end in convert.chunks(raw):
        if tag == 0x80034602:
            found = {tag: raw[start:end] for tag, start, end in convert.chunks(raw, start, end)}
            break
    else:
        raise ValueError("no list of parts in this game data")
    require({0x34603, 0x34604, 0x34605} <= set(found) and len(found[0x34603]) >= 0x14, "incomplete list of parts")
    count = struct.unpack_from("<I", found[0x34603], 0x10)[0]
    require(count*PART.size <= len(found[0x34604]), "the list of parts is too short")
    return found, count


def attributes(found, first, more):
    """What the list says about one part besides its record."""
    require(8*(first+more) <= len(found[0x34605]), "a part has attributes outside of the list")
    return dict(struct.iter_unpack("<2I", found[0x34605][8*first:8*(first+more)]))


def database(raw):
    """The parts that change the colours of every car: kind, brand, level and attributes."""
    parts, count = boxes(raw)
    kinds, found = {slot: kind for kind, slot in SLOTS.items()}, []
    for i in range(count):
        brand, slot, level, first, more = PART.unpack_from(parts[0x34604], i*PART.size)
        if slot in kinds and 1 <= level <= 3:
            found.append((kinds[slot], brand, level, attributes(parts, first, more)))
    return found


def materials(raw):
    """What each material shows of its own colour, seen from the side and from the front, and what it reflects."""
    found = {}
    for tag, start, end in convert.chunks(raw):
        if tag != 0x135200:
            continue
        require(end-start >= 0xa0, "a material is too short")
        key, *value = struct.unpack_from("<I32x28f", raw, start+12)
        value = np.array(value)
        require(np.isfinite(value).all(), "invalid material")
        found[key] = dict(name=raw[start+0x14:start+0x30].split(b"\0")[0].decode("ascii", "replace"),
                          side=value[0]*value[1:4], front=value[4]*value[5:8], solid=value[9],
                          shine=value[15]*value[16:19], sheen=value[24]*value[25:28])
    return found


def colour(attributes, suffix=""):
    return np.array([attributes.get(convert.solid_key((name+suffix).encode()), 128) & 255
                     for name in ("RED", "GREEN", "BLUE")], float)


def whole(values, most=255.):
    """As bytes. A colour that is too bright keeps its hue."""
    values = np.maximum(0, values)
    return np.rint(values*min(1, most/max(values.max(), 1e-9))).astype(int).tolist()


def convert_looks(raw):
    """Every paint, tint and neon light in an unpacked GLOBALB.BUN."""
    parts, stuff = database(raw), materials(raw)
    brands = {convert.solid_key(name.encode()): i for i, name in enumerate(FINISHES)}

    def made_of(attributes):
        require(attributes.get(MATERIAL) in stuff, "a paint has an unknown material")
        return stuff[attributes[MATERIAL]]

    paints = sorted(((brands[brand], level, i, colour(more), made_of(more)) for i, (kind, brand, level, more)
                     in enumerate(parts) if kind == "paint" and brand in brands), key=lambda row: row[:3])
    require(paints and paints[0][0] == 0, "no gloss paints in this game data")
    gloss = paints[0][4]
    # White gloss paint gets all the light. A gloss paint also keeps its brightness when it is seen from the side.
    gain = 255/max(max((rgb*of["front"]).max() for finish, _, _, rgb, of in paints if not finish), 1e-3)
    even = gloss["front"].mean()/max(gloss["side"].mean(), 1e-3)
    looks = dict(paints=[dict(finish=finish, level=level, facing=whole(rgb*of["front"]*gain),
                              turned=whole(rgb*of["side"]*gain*even),
                              **{name: whole(128*of[name]/max(gloss[name].max(), 1e-3)) for name in ("shine", "sheen")})
                         for finish, level, _, rgb, of in paints])
    glass = [(level, made_of(more)) for kind, _, level, more in parts if kind == "tint"]
    brightest = max([of["front"].max() for _, of in glass], default=1)
    looks["tints"] = [dict(level=level, glass=whole(255*of["front"]/max(brightest, 1e-3)),
                           depth=int(np.clip(255*of["solid"], 0, 255))) for level, of in glass]
    lights = [(level, *(colour(more, suffix)*(more.get(convert.solid_key(b"ALPHA"+suffix.encode()), 255) & 255)
                        for suffix in ("", "2"))) for kind, _, level, more in parts if kind == "neon"]
    brightest = max([max(light.max(), other.max()) for _, light, other in lights], default=1)
    looks["neons"] = [dict(level=level, light=whole(255*light/max(brightest, 1)), other=whole(255*other/max(brightest, 1)))
                      for level, light, other in lights]
    check(looks)
    return looks


def check(looks):
    """Refuse a table that the guest cannot hold."""
    def valid(row, *names):
        return row["level"] in (1, 2, 3) and all(len(row[name]) == 3 and all(0 <= v <= 255 for v in row[name]) for name in names)

    paints = looks["paints"]
    require(all(len(looks[kind+"s"]) <= most for kind, most in MOST.items()) and paints, "too many colours for the menu")
    require([row["finish"] for row in paints] == sorted(row["finish"] for row in paints) and
            all(0 <= row["finish"] < len(FINISHES) for row in paints), "the paints need the order of their finishes")
    require(all(valid(row, "facing", "turned", "shine", "sheen") for row in paints) and
            all(valid(row, "glass") and 0 <= row["depth"] <= 255 for row in looks["tints"]) and
            all(valid(row, "light", "other") for row in looks["neons"]), "invalid colour")


def pack(looks):
    """The table of src/looks.h."""
    check(looks)
    paints, tints, neons = (looks[kind+"s"] for kind in KINDS)
    counts = [sum(row["finish"] == i for row in paints) for i in range(len(FINISHES))]
    return b"".join([
        HEAD.pack(b"NHL1", *counts, len(tints), len(neons)),
        *(PAINT.pack(*row["facing"], row["finish"], *row["turned"], row["level"], *row["shine"], *row["sheen"]) for row in paints),
        bytes(PAINT.size*(MOST["paint"]-len(paints))),
        *(TINT.pack(*row["glass"], row["level"], row["depth"]) for row in tints), bytes(TINT.size*(MOST["tint"]-len(tints))),
        *(NEON.pack(*row["light"], row["level"], *row["other"]) for row in neons), bytes(NEON.size*(MOST["neon"]-len(neons)))])


def write(package, data):
    """Put the colours of the PC game into a private v19 package. scripts/hub.py takes them from there."""
    raw = convert.unpack((Path(data).resolve(strict=True)/"Global/GLOBALB.BUN").resolve(strict=True).read_bytes())
    looks = convert_looks(raw)
    (Path(package)/FILE).write_text(json.dumps(looks)+"\n", encoding="utf-8")
    return {name: len(rows) for name, rows in looks.items()}
