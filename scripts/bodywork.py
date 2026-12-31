# SPDX-License-Identifier: Apache-2.0
"""Keep the blocks of every car in a v19 package, for the menu disc of hub.py.

shapes.py makes the blocks. A package has them in the folder bodywork, each one once under the name of its
digest, with a list of the parts to choose from for each car.
"""
import json
from pathlib import Path
import struct

if __package__:
    from . import shapes
    from .convert import require
    from .garage import digest
else:
    import shapes
    from convert import require
    from garage import digest

FOLDER = "bodywork"
KINDS = len(shapes.BLOCKS)
BRANDS, MOST = 16, 484              # HubShapes of src/hub.h has room for these.
HEAD = struct.Struct(f"<4sI{KINDS+1}H{12*BRANDS}s")
SHAPE = struct.Struct("<IH2B")
CHOICES = (4, 64, 64, 64, 64, 64, 128, 64, 64, 256, 32)  # As many as the save page of src/bodywork.h can tell apart.
SPECIAL = 4                         # The level of parts that are prizes. All wide bodies are.
OWNED = 16                          # Words of the save with a bit for each part that belongs to the player.


def fields():
    """Where the save page keeps the number of the part of each kind: one of two words, a shift and a mask. The body itself
    has what the others leave of the first word, because it could not be exchanged at first."""
    shift, found = [0, 0], []
    for most in CHOICES[1:]:
        size = most.bit_length()-1
        word = int(shift[0]+size > 32 or shift[1] > 0)
        found.append((word, shift[word], most-1))
        shift[word] += size
    return [(0, shift[0], CHOICES[0]-1), *found]


def place(levels, kind, number):
    """The bit of a part among those that belong to the player, as in coat_place() of src/bodywork.h. levels has a row for each
    kind. Prizes count from the last bit down, and all others as if there were no prizes."""
    prize = levels[kind][number] == SPECIAL
    before = sum((level == SPECIAL) == prize for row in (*levels[:kind], levels[kind][:number]) for level in row)
    return 32*OWNED-1-before if prize else before


def words(numbers, levels):
    """What the save page has for a car: those two words, and one for the levels of its parts. Both lists begin with the body itself."""
    found = [0, 0, sum((level & 3) << 2*kind | (level >> 2) << 2*KINDS-1+kind for kind, level in enumerate(levels) if kind)]
    for number, (word, shift, mask) in zip(numbers, fields(), strict=True):
        require(0 <= number <= mask, "nobody can wear such a part")
        found[word] |= number << shift
    return found


def keep(package, base, cars):
    """Write the blocks of all cars. cars has a list of parts for each kind of block of shapes.BLOCKS.

    A part has its raw block, or None if nobody sees it, its level, maybe a brand, and the key by which the game knows it.
    The first one is stock.
    """
    folder = Path(package)/FOLDER
    folder.mkdir()
    index = dict(version=1, base_sha256=base, cars={})
    for car, kinds in cars.items():
        require(len(kinds) == KINDS, f"{car} needs a list for each kind of block")
        rows = []
        for kind, parts, most in zip(shapes.BLOCKS, kinds, CHOICES):
            require(0 < len(parts) <= most, f"{car} has too many or no parts of the kind {kind}")
            row = []
            for part in parts:
                raw, name = part["raw"], None
                if raw is not None:
                    shapes.about(raw)
                    require(len(raw) <= shapes.ROOM[kind], f"a part of the kind {kind} of {car} is too large")
                    name = digest(raw)
                    if not (folder/f"{name}.bin").exists():
                        (folder/f"{name}.bin").write_bytes(raw)
                row.append(dict(sha256=name, level=part.get("level", 0), brand=part.get("brand", ""), key=part.get("key", 0)))
            rows.append(row)
        require(rows[0][0]["sha256"] and rows[2][0]["sha256"], f"{car} has no body")
        require(all(part["sha256"] and part["level"] == SPECIAL for part in rows[0][1:]), f"a wide body of {car} is no prize")
        index["cars"][car] = rows
    (folder/"index.json").write_text(json.dumps(index, indent=1)+"\n", encoding="utf-8")


def load(package, base):
    """The parts of every car, and the brands among them. It is empty for a package without blocks."""
    path = Path(package)/FOLDER/"index.json"
    if not path.is_file():
        return {}
    index = json.loads(path.read_text("utf-8"))
    require(index["version"] == 1 and index["base_sha256"] == base, "the blocks belong to another package")
    return {car: (kinds, list(dict.fromkeys(part["brand"] for parts in kinds for part in parts)))
            for car, kinds in index["cars"].items()}


def listed(kinds, brands, places, target):
    """The HubShapes of a car. places has the first sector and the number of sectors of each block."""
    rows, first = [], []
    for parts in kinds:
        first.append(len(rows))
        for part in parts:
            lba, sectors = places.get(part["sha256"], (0, 0))
            rows.append(SHAPE.pack(lba, sectors, part["level"], brands.index(part["brand"])))
    require(len(rows) <= MOST and len(brands) <= BRANDS, "a car has too many parts")
    names = b"".join(name.encode("ascii").ljust(12, b"\0") for name in brands)
    require(len(names) == 12*len(brands), "the name of a brand is too long")
    return (HEAD.pack(b"NHS1", target, *first, len(rows), names)+b"".join(rows)).ljust(HEAD.size+SHAPE.size*MOST, b"\0")
