# SPDX-License-Identifier: Apache-2.0
"""Every mix of a car's performance parts, for the menu of board v22.

A race program reads its car's tune from a table of words. The nine parts
change it in two groups, which share only the weight. Each of them has four
levels, and a unique part comes on top of any level. So the disc holds one row
for every mix within a group, and src/parts.h makes a tune of two rows.
"""
from concurrent.futures import ProcessPoolExecutor
from itertools import product
import os
import struct

if __package__:
    from . import garage as g, powertrain
    from .chassis import FIELDS, UNIQUE, Levels, compile_chassis
    from .convert import require
else:
    import garage as g
    import powertrain
    from chassis import FIELDS, UNIQUE, Levels, compile_chassis
    from convert import require

ENGINE = ("weight", "engine", "turbo", "ecu", "gearbox")
CHASSIS = ("weight", "suspension", "tyres", "brakes")
ENGINE_ROW, CHASSIS_ROW = 512, 64  # Bytes, so that a row never lies in two sectors.
# In words of a tune image: the boost of every gear, the chassis and the end.
BOTTLE = len(g.PARAMS)+sum(size for _, size in g.TABLES[:[name for name, _ in g.TABLES].index("nitro_q8")])
GRIP = len(g.PARAMS)+sum(size for _, size in g.TABLES)
TUNE = GRIP+len(FIELDS)+1+g.TARGETS


def special(paths):
    """The parts of a group that can be unique."""
    return [path for path in paths if path in UNIQUE]


def count(paths):
    return 4**len(paths) << len(special(paths))


BYTES = count(ENGINE)*ENGINE_ROW+count(CHASSIS)*CHASSIS_ROW


def mixes(paths):
    """The levels and the unique parts of every row. The level of the first path changes fastest, and whether the last part is
    unique changes last."""
    for unique in product((False, True), repeat=len(special(paths))):
        names = [path for path, is_unique in zip(special(paths), reversed(unique)) if is_unique]
        for levels in product(range(4), repeat=len(paths)):
            yield Levels(**dict(zip(paths, reversed(levels)))), names


def row(paths, levels, unique=()):
    """The place of a mix among the rows of its group."""
    return sum(getattr(levels, path) << 2*i for i, path in enumerate(paths)) | \
        sum((path in unique) << 2*len(paths)+i for i, path in enumerate(special(paths)))


def push(car, nitro):
    """What a bottle of this strength does in every gear."""
    return [round(ratio*car.drive/car.mass*nitro*256) for ratio in car.ratios]+[0]*(6-len(car.ratios))


def fit(raw, levels, unique=()):
    """The tune that src/parts.h makes of a car's table."""
    engine = struct.unpack_from(f"<{ENGINE_ROW//4}i", raw, ENGINE_ROW*row(ENGINE, levels, unique))
    chassis = struct.unpack_from(f"<{CHASSIS_ROW//4}i", raw, count(ENGINE)*ENGINE_ROW+CHASSIS_ROW*row(CHASSIS, levels, unique))
    words = list(engine[:TUNE])
    words[GRIP:GRIP+len(FIELDS)] = chassis[:len(FIELDS)]
    # The gearbox divides the force between the axles.
    words[GRIP+FIELDS.index("DRIVE_REAR")] = engine[GRIP+FIELDS.index("DRIVE_REAR")]
    if levels.nitrous >= 2:
        words[BOTTLE:BOTTLE+6] = engine[TUNE+6*(levels.nitrous-2):][:6]
    if "nitrous" in unique:
        words[BOTTLE:BOTTLE+6] = map(sum, zip(words[BOTTLE:], engine[TUNE+12:][:6]))
    return struct.pack(f"<{TUNE}i", *words)


def tables(record):
    """All rows of a car: its engine group, then its chassis group."""
    rows, bottles = [], [powertrain.driveline(record, Levels(nitrous=level)).nitro for level in (2, 3)]
    extra = powertrain.driveline(record, unique=["nitrous"]).boost
    for levels, unique in mixes(ENGINE):
        # The tune itself has the smallest bottle. The two bigger ones follow it, and what a unique one adds to any.
        raw, car = g.tune_image(powertrain.compile_record(record, levels, unique)[0]), powertrain.driveline(record, levels, unique)
        for nitro in (*bottles, extra):
            raw += struct.pack("<6i", *push(car, nitro))
        require(len(raw) <= ENGINE_ROW, "a tune is too big for its row")
        rows.append(raw.ljust(ENGINE_ROW, b"\0"))
    for levels, unique in mixes(CHASSIS):
        values = compile_chassis(record, levels, unique)
        rows.append(struct.pack(f"<{len(FIELDS)}i", *(values[name] for name in FIELDS)).ljust(CHASSIS_ROW, b"\0"))
    raw = b"".join(rows)
    require(len(raw) == BYTES, "unexpected size of the parts")
    return raw


def every(records):
    """The rows of several cars, by their names. One car takes some seconds."""
    if not records:
        return {}
    with ProcessPoolExecutor(min(6, os.cpu_count(), len(records))) as pool:
        return dict(zip(records, pool.map(tables, records.values())))
