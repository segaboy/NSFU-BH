# SPDX-License-Identifier: Apache-2.0
"""Keep the other cars of the races in a v19 package, for the menu disc of hub.py.

rivals.py makes the cars. A package has them in the folder rivals, each one once under the name of its digest, with
a list of who drives them: the rivals, by the keys that the career has for them, and the traffic.
"""
import json
from pathlib import Path
import struct

if __package__:
    from .convert import require
    from .garage import digest
else:
    from convert import require
    from garage import digest

FOLDER = "rivals"
PAGE_BYTES, LIST_BYTES = 256*256*2, 22528
BYTES = PAGE_BYTES+LIST_BYTES     # A page of pictures, then a list as grid.listed() makes it.
SECTORS, MOST = BYTES//2048, 253  # HubCast of src/hub.h has room for so many cars.
RIVALS = 3                        # In a race, and as many of the traffic.
HEAD, RIDE = struct.Struct("<4sI2HI"), struct.Struct("<2I")


def keep(package, base, rivals, traffic):
    """Write the cars. Each has the name of its model, its raw block and the colour of its mark on the map.

    A rival also has the key of his car, and one of the traffic has how often it comes.
    """
    require(len(rivals) >= RIVALS and len(traffic) >= RIVALS and len(rivals)+len(traffic) <= MOST, "too few or too many other cars")
    require(len({row["key"] for row in rivals}) == len(rivals) and all(row["weight"] > 0 for row in traffic), "bad rows for the other cars")
    folder = Path(package)/FOLDER
    folder.mkdir()
    index = dict(version=1, base_sha256=base, rivals=[], traffic=[])
    for name, rows in (("rivals", rivals), ("traffic", traffic)):
        for row in rows:
            row, raw = dict(row), row["raw"]
            require(len(raw) == BYTES and len(row["mark"]) == 3 and all(0 <= v <= 255 for v in row["mark"]), f"a bad {row['car']}")
            del row["raw"]
            row["sha256"] = digest(raw)
            path = folder/f"{row['sha256']}.bin"
            if not path.exists():
                path.write_bytes(raw)
            index[name].append(row)
    (folder/"index.json").write_text(json.dumps(index, indent=1)+"\n", encoding="utf-8")


def load(package, base):
    """The lists of rivals and traffic. They are empty for a package without such cars."""
    path = Path(package)/FOLDER/"index.json"
    if not path.is_file():
        return dict(rivals=[], traffic=[])
    index = json.loads(path.read_text("utf-8"))
    require(index["version"] == 1 and index["base_sha256"] == base, "the other cars belong to another package")
    return index


def listed(rows, sectors, cars, target):
    """The HubCast of these rows. sectors has the first sector of each block, cars the models of the garage."""
    rivals, traffic = rows["rivals"], rows["traffic"]
    others = [car for car in dict.fromkeys(row["car"] for row in rivals+traffic) if car not in cars]
    models = {car: 128+i for i, car in enumerate(others)} | {car: i for i, car in enumerate(cars)}
    scale, table = 200/max((row["weight"] for row in traffic), default=1), b""
    weights = [0]*len(rivals)+[max(1, round(row["weight"]*scale)) for row in traffic]
    for row, weight in zip(rivals+traffic, weights, strict=True):
        red, green, blue = row["mark"]
        table += RIDE.pack(sectors[row["sha256"]] | models[row["car"]] << 24, red << 16 | green << 8 | blue | weight << 24)
    require(len(rivals)+len(traffic) <= MOST and len(others) < 128, "too many other cars for the menu")
    return (HEAD.pack(b"NHF1", target, len(rivals), len(traffic), sum(weights))+table).ljust(HEAD.size+RIDE.size*MOST, b"\0")
