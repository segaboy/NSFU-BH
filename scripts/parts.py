# SPDX-License-Identifier: Apache-2.0
"""Every mix of a car's performance parts, for the menu of board v21.

A race program reads its car's tune from a table of words. The nine parts
change it in two groups, which share only the weight. So the disc holds one
row for every mix within a group, and src/parts.h makes a tune of two rows.
"""
from itertools import product
import re
import struct

if __package__:
    from . import garage as g, powertrain
    from .chassis import FIELDS, Levels, compile_chassis
    from .convert import require
else:
    import garage as g
    import powertrain
    from chassis import FIELDS, Levels, compile_chassis
    from convert import require

ENGINE = ("weight", "engine", "turbo", "ecu", "gearbox")
CHASSIS = ("weight", "suspension", "tyres", "brakes")
ENGINE_ROW, CHASSIS_ROW = 512, 64  # Bytes, so that a row never lies in two sectors.
BYTES = 4**len(ENGINE)*ENGINE_ROW+4**len(CHASSIS)*CHASSIS_ROW
# In words of a tune image: the boost of every gear, the chassis and the end.
BOTTLE = len(g.PARAMS)+sum(size for _, size in g.TABLES[:[name for name, _ in g.TABLES].index("nitro_q8")])
GRIP = len(g.PARAMS)+sum(size for _, size in g.TABLES)
TUNE = GRIP+len(FIELDS)+1+g.TARGETS


def mixes(paths):
    """The levels of every row. The first path changes fastest."""
    for levels in product(range(4), repeat=len(paths)):
        yield Levels(**dict(zip(paths, reversed(levels))))


def nitrous(record, levels):
    """The push of the bottle in every gear, which also depends on the gearbox and the weight."""
    header, _ = powertrain.compile_record(record, levels)
    row, = re.findall(r"drive_nitro_q8\[\] = \{([\d,]+)\};", header)
    row = list(map(int, row.split(",")))
    return row+[0]*(6-len(row))


def fit(raw, levels):
    """The tune that src/parts.h makes of a car's table."""
    def row(start, size, paths):
        at = start+size*sum(getattr(levels, path) << 2*i for i, path in enumerate(paths))
        return list(struct.unpack_from(f"<{size//4}i", raw, at))

    engine = row(0, ENGINE_ROW, ENGINE)
    chassis = row(4**len(ENGINE)*ENGINE_ROW, CHASSIS_ROW, CHASSIS)
    words = engine[:TUNE]
    words[GRIP:GRIP+len(FIELDS)] = chassis[:len(FIELDS)]
    # The gearbox divides the force between the axles.
    words[GRIP+FIELDS.index("DRIVE_REAR")] = engine[GRIP+FIELDS.index("DRIVE_REAR")]
    if levels.nitrous >= 2:
        words[BOTTLE:BOTTLE+6] = engine[TUNE+6*(levels.nitrous-2):][:6]
    return struct.pack(f"<{TUNE}i", *words)


def tables(record):
    """All rows of a car: its engine group, then its chassis group."""
    rows = []
    for levels in mixes(ENGINE):
        # The tune itself has the smallest bottle. The two bigger ones follow it.
        row = g.tune_image(powertrain.compile_record(record, levels)[0])
        for bottle in (2, 3):
            row += struct.pack("<6i", *nitrous(record, levels._replace(nitrous=bottle)))
        require(len(row) <= ENGINE_ROW, "a tune is too big for its row")
        rows.append(row.ljust(ENGINE_ROW, b"\0"))
    for levels in mixes(CHASSIS):
        values = compile_chassis(record, levels)
        rows.append(struct.pack(f"<{len(FIELDS)}i", *(values[name] for name in FIELDS)).ljust(CHASSIS_ROW, b"\0"))
    raw = b"".join(rows)
    require(len(raw) == BYTES, "unexpected size of the parts")
    return raw
