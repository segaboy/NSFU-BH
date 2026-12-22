# SPDX-License-Identifier: Apache-2.0
"""Write the course disc that src/disc.h reads through BootHush's media drive.

Sector 0 is an index. Each course has one block: a header sector, then its
road at eight bytes per 8 m segment. The header can list further loads that
the guest sends straight to other memories.
"""
from dataclasses import dataclass, field
import math
import re
import struct

if __package__:
    from . import convert
    from .convert import require
else:
    import convert
    from convert import require

SECTOR = 2048
DISC_MAGIC, COURSE_MAGIC = b"NBD1", b"NBC1"
ENTRIES, LOADS, ROADS = 63, 16, 4096
NAME = re.compile(r"[A-Z0-9 ./:-]{1,16}")
SPLITS = (5536481, 11072963)  # Thirds of a lap in Q24, as in driving.h.


@dataclass
class Course:
    name: str
    road: list
    fixture: bool = False
    splits: tuple = SPLITS
    # (media target index, byte offset, bytes, bank size)
    loads: list = field(default_factory=list)


def _sectors(raw):
    return raw + bytes(-len(raw) % SECTOR)


def _loads(course):
    """The drive writes whole sectors. Refuse a tail that would land on other data."""
    spans = []
    for target, offset, raw, bank in course.loads:
        end = offset + len(_sectors(raw))
        require(raw and offset >= 0 and end <= bank, f"{course.name}: load outside target {target}")
        require(all(t != target or end <= a or offset >= b for t, a, b in spans),
                f"{course.name}: loads overlap in target {target}")
        spans.append((target, offset, end))
        yield target, offset, _sectors(raw)


def build(courses):
    require(0 < len(courses) <= ENTRIES, "expected 1 to 63 courses")
    require(len({c.name for c in courses}) == len(courses), "duplicate course name")
    index = bytearray(struct.pack("<4sI24x", DISC_MAGIC, len(courses)))
    body = bytearray()
    for course in courses:
        require(NAME.fullmatch(course.name) is not None, f"unsupported course name: {course.name!r}")
        require(32 <= len(course.road) <= ROADS, f"{course.name}: expected 32 to 4096 segments")
        require(0 < course.splits[0] < course.splits[1] < 1 << 24, f"{course.name}: invalid splits")
        require(len(course.loads) <= LOADS, f"{course.name}: too many loads")
        road = _sectors(b"".join(struct.pack("<hhhH", *row) for row in course.road))
        lba = 1 + len(body)//SECTOR
        size = 1 + len(road)//SECTOR
        name = course.name.encode("ascii")
        header = bytearray(struct.pack("<4s5I24s", COURSE_MAGIC, len(course.road), *course.splits,
                                       int(course.fixture), len(course.loads), name))
        data = bytearray()
        for target, offset, raw in _loads(course):
            header += struct.pack("<4I", lba + size + len(data)//SECTOR, len(raw)//SECTOR, target, offset)
            data += raw
        index += struct.pack("<II24s", lba, size, name)
        body += _sectors(bytes(header)) + road + data
    return bytes(_sectors(bytes(index)) + body)


def fixtures():
    """Three original roads with clearly different length, curves and hills."""
    road, _, meta = convert.fixture()

    def synthetic(count, bends, bend, hills, slope, width):
        rows = []
        for i in range(count):
            turn = 0 if i < 12 else round(bend*math.sin((i-12)*2*math.pi*bends/(count-12)))
            rise = round(slope*math.sin(i*2*math.pi*hills/count))
            rows.append((turn, rise, width, (3 if i % 4 == 1 else 0) | (4 if i % 3 == 0 else 0)))
        return rows

    return [Course(meta["course"], road, True),
            Course("HARBOR", synthetic(192, 3, 22, 1, 4, 980), True),
            Course("RIDGE", synthetic(96, 4, 34, 3, 26, 760), True)]
