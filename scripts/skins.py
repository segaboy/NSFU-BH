# SPDX-License-Identifier: Apache-2.0
"""Pack the vinyls that the player can put on a car, and keep them in a v19 package for the menu disc of hub.py.

A vinyl is a picture as large as the car's own skin. It has the shares of up to three colours that the player
picks, or colours of its own, and says how much of the paint it covers. On the disc it has 16 entries and
lies in tiles of 16 by 16 texels: empty ones, ones with a single entry, and ones with four bits for each texel.
src/skin.h mixes the paint, four such layers and the lines of the doors into one texture. mixed() does the same
here, to the last bit, for the tests and for pictures.
Nothing in here knows a file of the PC game, so demo.py uses it too.
"""
import json
from pathlib import Path
import struct

import numpy as np

if __package__:
    from .convert import require
    from .garage import digest
    from . import looks
else:
    from convert import require
    from garage import digest
    import looks

FOLDER = "vinyls"
SIDE, TILE, ENTRIES = 512, 16, 16
ROW = SIDE//TILE
HEAD = struct.Struct("<4s3I")                    # SkinLayer of src/skin.h.
FIRST = HEAD.size+4*ENTRIES+2*ROW*ROW            # Its first tile.
BYTES = FIRST+128*ROW*ROW                        # The most that a layer can have.
LAYERS, INKS = 4, 3
MOST = 512                                       # Vinyls of a car: HubVinyls of src/hub.h has room for these.
LIST = struct.Struct("<4s2I2H")
VINYL = struct.Struct("<14sHI4B")
NUMBERS = 1023                                   # Of all cars together. A layer in the save has ten bits for one.
DARKEST = 16                                     # Of the colours in a layer, see looks.shown().
# In the order of the original's shop. The last three are single pieces, the names of makers, and ones made for one car.
GROUPS = ("TEAR", "TEAR HOOD", "STRIPES", "STRIPES HOOD", "SPLASH", "MODERN", "MODERN HOOD", "FLAMES", "FLAMES HOOD", "LIGHTNING",
          "LIGHTNING HOOD", "FLAGS", "TRIBAL", "TRIBAL HOOD", "WILD", "UNIQUE", "MAKERS", "BODY")


def _sized(values):
    """A square picture in the size of the skin."""
    side = len(values)
    require(values.shape[:2] == (side, side) and side >= 64 and side & side-1 == 0 and side <= 4096, "a vinyl needs a square picture")
    if side < SIDE:
        return np.repeat(np.repeat(values, SIDE//side, 0), SIDE//side, 1)
    step = side//SIDE
    return values.reshape(SIDE, step, SIDE, step, -1).mean((1, 3))


def _entries(points, weight, count):
    """Up to so many of the points or their means, so that every point has one near it."""
    if len(points) <= count:
        return points
    chosen = [int(weight.argmax())]
    away = ((points-points[chosen[0]])**2).sum(1)
    while len(chosen) < count:
        chosen.append(int((away*np.sqrt(weight)).argmax()))
        away = np.minimum(away, ((points-points[chosen[-1]])**2).sum(1))
    found = points[chosen]
    for _ in range(12):
        near = ((points[:, None]-found)**2).sum(2).argmin(1)
        total = np.bincount(near, weight, count)
        mean = np.stack([np.bincount(near, weight*values, count) for values in points.T], 1)
        found = np.where(total[:, None] > 0, mean/np.maximum(total, 1e-9)[:, None], found)
    # What most of the texels of an entry have stays as it is.
    for i in range(count):
        mine = np.flatnonzero(near == i)
        if len(mine) and weight[mine].max() > weight[mine].sum()/2:
            found[i] = points[mine[weight[mine].argmax()]]
    return found


def coloured(rgb, cover, inks=INKS):
    """Entries of a palette: colours, or the shares of so many inks. None of them is black."""
    rgb = np.where(np.arange(INKS) < inks, looks.shown(rgb, DARKEST), rgb)
    return np.clip(np.rint(np.column_stack((rgb, cover))), 0, 255).astype(int)


def pack(parts, cover, inks=0):
    """One layer. parts has a colour for each texel, or with inks the shares of these, from 0 to 255. cover goes from 0 to 1."""
    parts, cover = _sized(np.asarray(parts, float)), _sized(np.asarray(cover, float)[:, :, None])
    require(parts.shape[2] == 3 and 0 <= inks <= INKS and parts.min() >= 0 and parts.max() <= 255 and cover.min() >= 0 and
            cover.max() <= 1, "bad values in a vinyl")
    parts, cover = parts.reshape(-1, 3), cover.reshape(-1)
    seen = cover >= 1/32
    # What counts is what a texel adds to the picture and what it leaves of the paint.
    values = np.column_stack((parts*cover[:, None], 255*(1-cover)))[seen]
    bins = (values.astype(int) >> 3) @ [1 << 15, 1 << 10, 1 << 5, 1]
    count = np.bincount(bins, minlength=1 << 20)
    used = np.flatnonzero(count)
    points = np.stack([np.bincount(bins, column, 1 << 20)[used] for column in values.T], 1)/count[used][:, None]
    index = np.zeros(SIDE*SIDE, np.uint8)
    colours = np.zeros((ENTRIES, 4), int)
    if len(used):
        found = _entries(points, count[used].astype(float), ENTRIES-1)
        near = np.zeros(1 << 20, np.uint8)
        near[used] = ((points[:, None]-found)**2).sum(2).argmin(1)+1
        index[seen] = near[bins]
        much = 1-found[:, 3:]/255
        colours[1:len(found)+1] = coloured(found[:, :3]/np.maximum(much, 1e-3), 255*much, inks or INKS)
    tiles = index.reshape(ROW, TILE, ROW, TILE).transpose(0, 2, 1, 3).reshape(ROW*ROW, TILE*TILE)
    one = (tiles == tiles[:, :1]).all(1)
    several, which = np.unique(tiles[~one], axis=0, return_inverse=True)
    code = tiles[:, 0].astype("<u2")
    code[~one] = ENTRIES+which.reshape(-1)
    packed = several[:, ::2] | several[:, 1::2] << 4
    return (HEAD.pack(b"NSK1", inks, len(several), 0)+colours.astype(np.uint8).tobytes()+code.tobytes()+packed.astype(np.uint8).tobytes())


def away(raw, parts, cover):
    """How far a packed layer is from what it was made of, as a mean over the texels that either of them covers."""
    layer, parts, cover = unpack(raw), _sized(np.asarray(parts, float)), _sized(np.asarray(cover, float)[:, :, None])
    colours = np.array(layer["colours"], float)
    colours[0] = 0
    share = colours[:, 3:]/255
    found = np.column_stack((colours[:, :3]*share, 255*share))[layer["index"]]
    seen = (layer["index"] > 0) | (cover[:, :, 0] >= 1/32)
    return float(abs(found-np.dstack((parts*cover, 255*cover)))[seen].mean()) if seen.any() else 0.


def doors(picture):
    """The lines of the doors as a layer. How much of a texel they cover follows mesh.py."""
    picture = np.asarray(picture, float)
    return pack(picture[:, :, :3]*.91+6, np.clip((picture[:, :, 3]-58)/190, 0, 1))


def about(raw):
    """What a layer says about itself: how many colours it takes and how many tiles it has."""
    require(len(raw) >= FIRST, "not a vinyl of a car")
    magic, inks, tiles, _ = HEAD.unpack_from(raw)
    code = np.frombuffer(raw, "<u2", ROW*ROW, HEAD.size+4*ENTRIES)
    require(magic == b"NSK1" and inks <= INKS and len(raw) == FIRST+128*tiles <= BYTES and code.max() < ENTRIES+tiles, "not a vinyl of a car")
    return dict(inks=inks, tiles=tiles, shown=int((code > 0).sum()))


def trimmed(raw):
    """A layer without the rest of its last sector."""
    return raw[:FIRST+128*HEAD.unpack_from(raw)[2]]


def unpack(raw):
    """The entries of a layer, four bytes each, and the number of the entry of each texel."""
    head = about(raw)
    colours = np.frombuffer(raw, np.uint8, 4*ENTRIES, HEAD.size).reshape(ENTRIES, 4).astype(int)
    code = np.frombuffer(raw, "<u2", ROW*ROW, HEAD.size+4*ENTRIES).astype(int)
    packed = np.frombuffer(raw, np.uint8, 128*head["tiles"], FIRST).reshape(-1, 128)
    tiles = np.repeat(np.minimum(code, ENTRIES-1)[:, None], TILE*TILE, 1).astype(np.uint8)
    several = np.stack((packed & 15, packed >> 4), 2).reshape(-1, TILE*TILE)
    tiles[code >= ENTRIES] = several[code[code >= ENTRIES]-ENTRIES]
    return dict(head, colours=colours, index=tiles.reshape(ROW, ROW, TILE, TILE).transpose(0, 2, 1, 3).reshape(SIDE, SIDE))


def _full(share):
    return share+(share >> 7)


def _encode(rgb):
    r, g, b = np.moveaxis(np.asarray(rgb, int), -1, 0)
    return (r*249+1014 >> 11) << 11 | (g*253+505 >> 10) << 5 | b*249+1014 >> 11


def mixed(paint, layers, bright=128):
    """The texture of a car as src/skin.h makes it: 16-bit texels with five, six and five bits.

    layers has pairs of a packed layer and the three inks for it, from the lowest to the one on top. bright says
    how much of a colour shows in the finish of the paint. 128 is all.
    """
    paint = np.asarray(paint, int)
    picture = np.full((SIDE, SIDE), _encode(paint), np.uint16)
    drawn = np.zeros((ROW, ROW), bool)
    for raw, inks in layers:
        layer = unpack(raw)
        colours, cover = layer["colours"][:, :3], _full(layer["colours"][:, 3:])
        cover[0] = 0
        if layer["inks"]:
            colours = _full(colours) @ np.asarray(inks, int)+128 >> 8
        colours = np.minimum(colours*bright >> 7, 255)
        plain, own = _encode(paint*(256-cover)+colours*cover+128 >> 8), _encode(colours)
        index = layer["index"]
        here = index.reshape(ROW, TILE, ROW, TILE).any((1, 3))
        above = np.repeat(np.repeat(drawn, TILE, 0), TILE, 1)
        half, whole = ((cover[:, 0] >= 64) & (cover[:, 0] < 192))[index], (cover[:, 0] >= 192)[index]
        over = np.where(whole, own[index], np.where(half, (picture >> 1 & 0x7bef)+(own[index] >> 1 & 0x7bef), picture))
        picture = np.where(above, over, plain[index]).astype(np.uint16)
        drawn |= here
    return picture


def colours(picture):
    """The texels of mixed() with three bytes each, as the PowerVR2 reads them."""
    picture = np.asarray(picture, int)
    r, g, b = picture >> 11, picture >> 5 & 63, picture & 31
    return np.stack((r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2), -1).astype(np.uint8)


# ----------------------------------------------------------------- package

def keep(package, base, cars):
    """Write the layers of all cars. Each car has the lines of its doors and a list of its vinyls.

    A vinyl has its raw layer, its name, the number of its group, its level and the key by which the game knows it. The
    same name in the same group is the same vinyl on every car.
    """
    folder = Path(package)/FOLDER
    folder.mkdir()

    def file(raw):
        about(raw)
        path = folder/f"{digest(raw)}.bin"
        if not path.exists():
            path.write_bytes(raw)
        return path.stem

    index = dict(version=1, base_sha256=base, cars={})
    for car, (lines, vinyls) in cars.items():
        require(0 < len(vinyls) <= MOST, f"{car} has no vinyls or too many")
        require([row["group"] for row in vinyls] == sorted(row["group"] for row in vinyls), f"the vinyls of {car} need the order of their groups")
        require(len({(row["group"], row["name"]) for row in vinyls}) == len(vinyls), f"{car} has two vinyls with one name")
        rows = []
        for row in vinyls:
            require(0 <= row["group"] < len(GROUPS) and 0 <= row["level"] <= 3 and 0 < len(row["name"]) < 14 and row["name"].isascii(),
                    f"a bad vinyl of {car}")
            points = row.get("points", 0)  # What the player needs for it. Zero is a free one, and None one that points never unlock.
            require(points is None or 0 <= points < 1 << 31, f"a bad prize of {car}")
            rows.append(dict(name=row["name"], group=row["group"], level=row["level"], points=points, inks=about(row["raw"])["inks"],
                             key=row.get("key", 0), sha256=file(row["raw"])))
        index["cars"][car] = dict(lines=file(lines), vinyls=rows)
    (folder/"index.json").write_text(json.dumps(index, indent=1)+"\n", encoding="utf-8")


def load(package, base):
    """The vinyls of every car. It is empty for a package without any."""
    path = Path(package)/FOLDER/"index.json"
    if not path.is_file():
        return {}
    index = json.loads(path.read_text("utf-8"))
    require(index["version"] == 1 and index["base_sha256"] == base, "the vinyls belong to another package")
    return index["cars"]


def numbered(cars):
    """A number for every vinyl, by its group and name. It is the same one on all cars, and a save file keeps it."""
    first = {}
    for car in cars.values():
        for i, row in enumerate(car["vinyls"]):
            key = row["group"], row["name"]
            first[key] = min(first.get(key, i), i)
    found = sorted(first, key=lambda key: (key[0], first[key], key[1]))
    require(len(found) <= NUMBERS, "too many vinyls for the menu")
    return {key: i+1 for i, key in enumerate(found)}


def listed(car, numbers, places, target, unlock=lambda row: 0):
    """The HubVinyls of a car. places has the first sector and the number of sectors of each layer.

    unlock tells which prize of style.py a vinyl is, counted from one. Zero is a free one.
    """
    lba, sectors = places[car["lines"]]
    rows = []
    for row in sorted(car["vinyls"], key=lambda row: numbers[row["group"], row["name"]]):
        first, count = places[row["sha256"]]
        rows.append(VINYL.pack(row["name"].encode("ascii"), numbers[row["group"], row["name"]], first, count, row["inks"], row["group"], unlock(row)))
    return (LIST.pack(b"NHV1", target, lba, sectors, len(rows))+b"".join(rows)).ljust(LIST.size+VINYL.size*MOST, b"\0")
