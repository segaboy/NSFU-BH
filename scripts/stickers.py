# SPDX-License-Identifier: Apache-2.0
"""Pack the stickers of makers that the player can put on a car, and keep them in a v19 package for the disc of hub.py.

A car has places for them on its doors, wings and hood, and one on either window. A place on the paint has a small
picture for every maker, cut to the texels of the car's skin that it covers, with four bits for each texel. The guest
puts it on top of paint and vinyls, see src/sticker.h. A window is a texture of its own, and its pictures are the same
for all cars. stuck() and pane() do here what the guest does, to the last bit, for the tests and for pictures.
Nothing in here knows a file of the PC game, so demo.py uses it too.
"""
from dataclasses import dataclass
import json
from pathlib import Path
import struct

import numpy as np

if __package__:
    from . import skins
    from .convert import require
    from .garage import digest
else:
    import skins
    from convert import require
    from garage import digest

FOLDER = "stickers"
SIDE, ENTRIES = skins.SIDE, 16
ZONES = "windshield", "rear window", "left door", "right door", "left panel", "right panel", "hood"  # As in src/sticker.h.
# The layouts of a zone on the paint: how many places it has, and the number of the first one among all of them.
LAYOUTS = {"left door": ((6, 0),), "right door": ((6, 6),), "left panel": ((1, 12), (2, 13)), "right panel": ((1, 15), (2, 16)),
           "hood": ((4, 18), (8, 22))}
# The first ones, on the doors and panels, come again for each wide body behind the usual ones.
USUAL, SIDES, BODIES = 30, 18, 3
PLACES = USUAL+SIDES*BODIES
SLOTS = dict(zip(ZONES, (0, 1, 2, 8, 14, 16, 18)))  # The first byte of each zone in the save. Both layouts share them.
WORDS, SMALL = 7, 26              # Of a car in the save, and the byte with a bit for each zone that has its smaller places.
BLACK, BARE = 128, 127            # Added to the number of a maker for its black sticker, and a rear window without the usual name.
FORMS = "SQUARE", "RECT", "WIDE"  # A maker has a picture of each, once in white and once in black.
WIDE, HIGH = 256, 32              # Texels of a window.
PANE = WIDE*HIGH//2               # Bytes of one of its pictures.
FINE = 4                          # Samples of a texel along each axis.
GAP = 8                           # So many texels without a sticker split its picture.
MOST, PIECES = 96, 512            # HubMakers and HubVinyls of src/hub.h have room for these.
OFFERED = 1 << 31                 # Among the cars of a maker: a career has it from the start.
MAKERS = struct.Struct("<4sI2H4x")
MAKER = struct.Struct("<14s2BI128s")
TAIL = struct.Struct(f"<2II{PLACES+2}H{2*PLACES}I")
PIECE = struct.Struct("<I2B2x")
SPREAD, ROUND = 0x07e0f81f, 0x01004008


# ------------------------------------------------------------- the pictures

def halves(picture):
    """A picture with premultiplied colours and its cover from 0 to 1, and smaller ones with half of the texels along each axis."""
    picture = np.asarray(picture, float)
    require(picture.ndim == 3 and picture.shape[2] == 4 and min(picture.shape[:2]) > 0, "a sticker needs colours and a cover")
    cover = np.minimum(picture[:, :, 3:]/max(picture[:, :, 3].max(), 64), 1)  # Some pictures only go up to half.
    found = [np.dstack((picture[:, :, :3]*cover, cover))]
    while min(found[-1].shape[:2]) > 1:
        height, width = (side//2 for side in found[-1].shape[:2])
        found.append(found[-1][:2*height, :2*width].reshape(height, 2, width, 2, 4).mean((1, 3)))
    return found


def shown(levels, spots, density):
    """The colour of a sticker at some places of it. density is how many of them there are on its whole area."""
    height, width = levels[0].shape[:2]
    level = levels[min(max(0, round(np.log2(max(width*height/density, 1))/2)), len(levels)-1)]
    size = np.array(level.shape[1::-1])
    x, y = np.clip((spots*size).astype(int), 0, size-1).T
    return level[y, x]


@dataclass
class Place:
    """Where a sticker lies on the skin. Each sample belongs to a texel, has a share of it, and shows a spot of the sticker.
    A spot goes from 0 to 1 along both sides of the sticker."""
    texel: np.ndarray
    spot: np.ndarray
    share: np.ndarray

    def __post_init__(self):
        order = np.argsort(self.texel, kind="stable")
        self.texel, self.spot, self.share = self.texel[order], self.spot[order], self.share[order]
        require(len(self.texel) > 0 and self.texel[0] >= 0 and self.texel[-1] < SIDE*SIDE and (self.spot >= 0).all() and (self.spot <= 1).all(),
                "a sticker outside of the skin")
        self.texels, self.starts = np.unique(self.texel, return_index=True)
        cells = np.unique(np.minimum((self.spot*8).astype(int), 7) @ [1, 8])
        self.density = len(self.texel)*64/len(cells)
        mask = np.zeros(SIDE*SIDE, bool)
        mask[self.texels] = True
        self.mask = mask.reshape(SIDE, SIDE)
        self.pieces = cut(self.mask)

    def picture(self, levels):
        """What each of its texels shows of a sticker: premultiplied colours and cover."""
        return np.add.reduceat(shown(levels, self.spot, self.density)*self.share[:, None], self.starts, axis=0)

    def frame(self):
        """An outline as an index picture. It shows where an empty place is."""
        inside = np.pad(self.mask, 2)
        near = np.stack([np.roll(inside, (y, x), (0, 1)) for y in range(-2, 3) for x in range(-2, 3)])
        edge = self.mask & ~near.all(0)[2:-2, 2:-2]
        return np.where(edge, ENTRIES-1, 0).astype(np.uint8)

    def spread(self, index):
        """The numbers of its texels as a picture for the whole skin."""
        found = np.zeros(SIDE*SIDE, np.uint8)
        found[self.texels] = index
        return found.reshape(SIDE, SIDE)

    def packed(self, picture):
        """The parts of an index picture in its pieces, with two texels in a byte."""
        parts = [picture[y:y+height, x:x+width] for x, y, width, height in self.pieces]
        return b"".join((part[:, ::2] | part[:, 1::2] << 4).astype(np.uint8).tobytes() for part in parts)


def cut(mask):
    """Rectangles around the texels of a sticker. The guest wants an even first column and a multiple of eight texels."""
    rows, columns = np.flatnonzero(mask.any(1)), np.flatnonzero(mask.any(0))
    if not len(rows):
        return []
    # A place can have its parts on several ends of the skin.
    axis, at, gap = max(((axis, i, found[i+1]-found[i]-1) for axis, found in enumerate((rows, columns)) for i in range(len(found)-1)),
                        key=lambda row: row[2], default=(0, 0, 0))
    if gap >= GAP:
        border, first, second = (rows, columns)[axis][at]+1, mask.copy(), mask.copy()
        (first if axis == 0 else first.T)[border:] = False
        (second if axis == 0 else second.T)[:border] = False
        return cut(first)+cut(second)
    left, top = int(columns[0]) & ~1, int(rows[0])
    width = (int(columns[-1])-left+8) & ~7
    left = min(left, SIDE-width)
    return [(left, top, width, int(rows[-1])-top+1)]


# --------------------------------------------------------------- the makers

@dataclass
class Maker:
    """The stickers of one maker: its pictures in white and in black, each by its form. Some lack one or the other form."""
    name: str
    pictures: tuple
    cars: tuple = ()              # The ones that this maker has built.
    offered: bool = False
    keys: tuple = (0, 0)          # The game knows the white and the black one by these.

    def __post_init__(self):
        require(len(self.pictures) == 2 and all(self.pictures) and all(set(of) <= set(FORMS) for of in self.pictures), f"{self.name} has no stickers")
        self.levels = [{form: halves(picture) for form, picture in of.items()} for of in self.pictures]
        plains = [_plain([levels[0] for levels in of.values()]) for of in self.levels]
        self.steps = [plain is not None for plain in plains]  # A sticker of one colour only needs steps of its cover.
        self.colours = [steps(plain) if plain is not None else entries([levels[0] for levels in of.values()], [levels[1] for levels in of.values() if len(levels) > 1])
                        for plain, of in zip(plains, self.levels)]
        self.shared = all(self.steps) and _alike(*self.levels)

    def index(self, black, parts):
        """The entries that are nearest to some premultiplied colours with their cover."""
        cover = parts[..., 3]
        if self.steps[black]:
            return np.rint(cover*(ENTRIES-1)).astype(np.uint8)
        colours = self.colours[black].astype(float)
        share = colours[:, 3:]/255
        have = np.column_stack((colours[:, :3]*share, 255*(1-share)))[1:]
        want = np.concatenate((parts[..., :3], 255*(1-cover[..., None])), -1)
        near = ((want[..., None, :]-have)**2).sum(-1).argmin(-1)+1
        return np.where(cover < 1/32, 0, near).astype(np.uint8)


def _plain(pictures):
    """The only colour of some pictures, or None if there are more."""
    seen = np.concatenate([picture[:, :, :3][picture[:, :, 3] > .6]/picture[:, :, 3:][picture[:, :, 3] > .6] for picture in pictures])
    if not len(seen):
        return None
    middle = np.median(seen, 0)
    return middle if (abs(seen-middle).max(1) < 24).mean() > .98 else None


def _alike(white, black):
    """Whether the stickers in white and in black have the same shapes."""
    return set(white) == set(black) and all(white[form][0].shape == black[form][0].shape and
                                            abs(white[form][0][:, :, 3]-black[form][0][:, :, 3]).mean() < .02 for form in white)


def steps(colour):
    """Entries for a sticker of one colour."""
    cover = np.rint(np.arange(ENTRIES)*255/(ENTRIES-1))
    found = np.column_stack((np.tile(np.rint(colour), (ENTRIES, 1)), cover)).astype(int)
    found[0] = 0
    return found


def entries(*groups):
    """Entries for some pictures with premultiplied colours, from the values that their texels have most often."""
    values = np.concatenate([np.concatenate([picture.reshape(-1, 4) for picture in pictures]) for pictures in groups if pictures])
    values = np.column_stack((values[:, :3], 255*(1-values[:, 3])))[values[:, 3] >= 1/32]
    found = np.zeros((ENTRIES, 4), int)
    if len(values):
        _, which, count = np.unique(values.astype(int) >> 3, axis=0, return_inverse=True, return_counts=True)
        points = np.stack([np.bincount(which.reshape(-1), column, len(count)) for column in values.T], 1)/count[:, None]
        points = skins._entries(points, count.astype(float), ENTRIES-1)
        cover = 1-points[:, 3:]/255
        found[1:len(points)+1] = np.clip(np.rint(np.column_stack((points[:, :3]/np.maximum(cover, 1e-3), 255*cover))), 0, 255)
    return found


def rows(makers):
    """The numbers of the pictures that a place has for each maker, in white and in black. Number zero is the frame of an empty place."""
    found, count = [], 1
    for maker in makers:
        found.append((count, count if maker.shared else count+1))
        count += 1 if maker.shared else 2
    return found, count


def images(place, form, makers):
    """All pictures of a place, in the order of rows()."""
    found = [place.packed(place.frame())]
    for maker in makers:
        for black in range(1 if maker.shared else 2):
            levels = maker.levels[black].get(form)
            index = np.zeros(len(place.texels), np.uint8) if levels is None else maker.index(black, place.picture(levels))
            found.append(place.packed(place.spread(index)))
    return found


def panes(form, makers):
    """The same for a window. Its pictures have all of the sticker."""
    y, x = (np.mgrid[:FINE*HIGH, :FINE*WIDE]+.5)/FINE
    spots, edge = np.stack((x/WIDE, y/HIGH), -1), np.zeros((HIGH, WIDE), np.uint8)
    edge[:2], edge[-2:], edge[:, :3], edge[:, -3:] = (ENTRIES-1,)*4
    found = [edge]
    for maker in makers:
        for black in range(1 if maker.shared else 2):
            levels = maker.levels[black].get(form)
            if levels is None:
                found.append(np.zeros((HIGH, WIDE), np.uint8))
                continue
            fine = shown(levels, spots.reshape(-1, 2), len(spots)*len(spots[0]))
            found.append(maker.index(black, fine.reshape(HIGH, FINE, WIDE, FINE, 4).mean((1, 3))))
    return [(index[:, ::2] | index[:, 1::2] << 4).astype(np.uint8).tobytes() for index in found]


# ----------------------------------------------------------------- package

def numbered(place, body):
    """The number of a place on a wide body. These count from one, and zero is the usual body."""
    return USUAL+SIDES*(body-1)+place if body and place < SIDES else place


def fitted(places, makers):
    """The stickers of a car: one file with the pictures of all its places, and where they are.

    places has a Place and its form for each of the numbers from LAYOUTS and numbered(). A car can lack some. If all of
    them have too many pieces, the last wide body goes without.
    """
    raw, found = [], []
    while max(places, default=0) >= USUAL and sum(len(place.pieces) for place, _ in places.values()) > PIECES:
        last = numbered(0, (max(places)-USUAL)//SIDES+1)
        places = {number: row for number, row in places.items() if number < last}
    size = 0
    for number in range(PLACES):
        place, form = places.get(number, (None, None))
        some = images(place, form, makers) if place else [b""]
        found.append(dict(at=size, bytes=len(some[0]), pieces=[list(piece) for piece in place.pieces] if place else []))
        raw += some
        size += sum(map(len, some))
    require(sum(len(row["pieces"]) for row in found) <= PIECES, "the stickers of a car have too many pieces")
    return b"".join(raw), found


def keep(package, base, makers, cars):
    """Write the stickers of all cars. Each car has what fitted() returns, and the forms of its windshield and its rear window, or None.
    Then come its layouts by zones, if the game has any: the key of each, and whether the car comes with it."""
    folder = Path(package)/FOLDER
    folder.mkdir()
    numbers, count = rows(makers)
    require(0 < len(makers) <= MOST and count < 256 and len({maker.name for maker in makers}) == len(makers), "too many makers, or two with one name")
    require(all(0 < len(maker.name) < 14 and maker.name.isascii() for maker in makers), "a maker has no short name")

    def file(raw):
        path = folder/f"{digest(raw)}.bin"
        if not path.exists():
            path.write_bytes(raw)
        return path.stem

    forms = sorted({form for _, _, windows, *_ in cars.values() for form in windows if form})
    index = dict(version=1, base_sha256=base, rows=count, forms=forms, windows=file(b"".join(b"".join(panes(form, makers)) for form in forms)) if forms else None,
                 makers=[dict(name=maker.name, rows=list(row), offered=maker.offered, cars=list(maker.cars), keys=list(maker.keys),
                              colours=[colours.tolist() for colours in maker.colours]) for maker, row in zip(makers, numbers)], cars={})
    for car, (raw, places, windows, *layouts) in cars.items():
        require(len(places) == PLACES and len(windows) == 2 and (raw or not any(row["bytes"] for row in places)), f"bad stickers of {car}")
        index["cars"][car] = dict(sha256=file(raw) if raw else None, places=places, windows=list(windows), layouts=layouts[0] if layouts else {})
    (folder/"index.json").write_text(json.dumps(index, indent=1)+"\n", encoding="utf-8")


def load(package, base):
    """The stickers of every car. It is empty for a package without any."""
    path = Path(package)/FOLDER/"index.json"
    if not path.is_file():
        return {}
    index = json.loads(path.read_text("utf-8"))
    require(index["version"] == 1 and index["base_sha256"] == base, "the stickers belong to another package")
    return index


def words(worn, small=()):
    """What the save has for a car. worn has a byte for each place in use, by its zone and its number there."""
    found = bytearray(4*WORDS)
    for (zone, place), value in worn.items():
        found[SLOTS[zone]+place] = value
    found[SMALL] = sum(1 << i for i, zone in enumerate(ZONES[4:]) if zone in small)
    return struct.unpack(f"<{WORDS}I", found)


def listed(index, cars, target):
    """The HubMakers for the guest. cars has the names of all cars in the order of the garage."""
    found = []
    for maker in index["makers"]:
        mine = sum(1 << cars.index(car) for car in maker["cars"] if car in cars) | OFFERED*maker["offered"]
        colours = np.array(maker["colours"], np.uint8).tobytes()
        found.append(MAKER.pack(maker["name"].encode("ascii"), *maker["rows"], mine, colours))
    return (MAKERS.pack(b"NHM1", target, len(found), index["rows"])+b"".join(found)).ljust(MAKERS.size+MAKER.size*MOST, b"\0")


def tail(index, car, sector, windows):
    """What the list of a car's vinyls says about its stickers. sector is where its file begins on the disc, windows the same
    for the pictures of the windows."""
    of = index["cars"].get(car) if index else None
    if not of:
        return bytes(TAIL.size+PIECE.size*PIECES)
    pane = [windows+index["forms"].index(form)*index["rows"]*PANE//2048 if form else 0 for form in of["windows"]]
    pieces, first = [], []
    for row in of["places"]:
        first.append(len(pieces))
        pieces += [PIECE.pack(y*(SIDE//2)+x//2, width//8, height) for x, y, width, height in row["pieces"]]
    first += [len(pieces)]*(PLACES+2-len(first))
    head = TAIL.pack(*pane, sector if of["sha256"] else 0, *first, *(value for row in of["places"] for value in (row["at"], row["bytes"])))
    return head+b"".join(pieces).ljust(PIECE.size*PIECES, b"\0")


def makers_of(raw):
    """What listed() says: the name, the rows of the pictures in white and in black, the cars and the colours of each maker."""
    _, _, count, _ = MAKERS.unpack_from(raw)
    found = [MAKER.unpack_from(raw, MAKERS.size+i*MAKER.size) for i in range(count)]
    return [dict(name=name.rstrip(b"\0").decode("ascii"), rows=(white, black), cars=cars & ~OFFERED, offered=bool(cars & OFFERED),
                 colours=np.frombuffer(colours, np.uint8).reshape(2, ENTRIES, 4)) for name, white, black, cars, colours in found]


def places_of(raw):
    """What tail() says: the first sector of the pictures for each window, that of the ones for the paint, and all places there."""
    *windows, sector = TAIL.unpack_from(raw)[:3]
    first, where = (TAIL.unpack_from(raw)[a:b] for a, b in ((3, PLACES+5), (PLACES+5, None)))
    pieces = [PIECE.unpack_from(raw, TAIL.size+i*PIECE.size) for i in range(PIECES)]
    pieces = [(2*(at % (SIDE//2)), at//(SIDE//2), 8*wide, high) for at, wide, high in pieces]
    return windows, sector, [dict(at=where[2*i], bytes=where[2*i+1], pieces=pieces[first[i]:first[i+1]]) for i in range(PLACES)]


# ----------------------------------------------------- as the guest does it

def _spread(texels):
    return (texels | texels << 16) & SPREAD


def stuck(picture, pieces, raw, colours, bright=128):
    """Put a sticker onto the texels of skins.mixed(). raw has its picture in some pieces of the skin."""
    colours, picture, at = np.asarray(colours, np.int64), np.array(picture, np.int64), 0
    cover = colours[:, 3]+8 >> 4
    cover[0] = 0
    keep, add = 16-cover, _spread(skins._encode(np.minimum(colours[:, :3]*bright >> 7, 255)).astype(np.int64))*cover+ROUND
    for x, y, width, height in pieces:
        packed = np.frombuffer(raw, np.uint8, width*height//2, at).reshape(height, -1)
        index = np.stack((packed & 15, packed >> 4), -1).reshape(height, width)
        there = picture[y:y+height, x:x+width]
        value = (_spread(there)*keep[index]+add[index]) >> 4 & SPREAD
        picture[y:y+height, x:x+width] = np.where(index > 0, (value | value >> 16) & 0xffff, there)
        at += width*height//2
    return picture.astype(np.uint16)


def pane(raw, colours):
    """The texels of a window with a sticker: a bit that says whether one sees it, and five bits for each colour."""
    colours = np.asarray(colours, int)
    packed = np.frombuffer(raw, np.uint8, PANE).reshape(HIGH, -1)
    index = np.stack((packed & 15, packed >> 4), -1).reshape(HIGH, WIDE)
    solid = colours[:, 3] >= 128
    solid[0] = False
    # What nobody sees has the colour of the entry that covers most, for the edges.
    most = max(range(1, ENTRIES), key=lambda i: (colours[i, 3], i))
    seen = colours[np.where(solid, np.arange(ENTRIES), most)]
    texel = solid << 15 | seen[:, 0] >> 3 << 10 | seen[:, 1] >> 3 << 5 | seen[:, 2] >> 3
    return texel[index].astype(np.uint16)
