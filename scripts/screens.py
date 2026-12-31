# SPDX-License-Identifier: Apache-2.0
"""Read screens of the PC game's menu and paint the pictures on them.

A screen is a package of objects: pictures, texts and groups, each with a place, a size and a colour, and with scripts
that move them. How a package is stored, how a group moves what is in it, and in which order the game paints, follows
Michael Malura's re-nfsu: engine/frontend/feng_package.cpp, feng_player.cpp and feng_renderer.cpp. See NOTICE. This
program shows a screen as it stands after its first script. It knows no texts, no buttons and no messages.
"""
from dataclasses import dataclass, field
import math
import struct

import numpy as np
from PIL import Image

if __package__:
    from . import convert
    from .convert import require
else:
    import convert
    from convert import require

SIZE = 640, 480               # Of a screen. The place 0, 0 is its middle.
FINE = 2                      # Pixels of a canvas for each of the screen, along both axes.
MAGIC = b"FEn\xe7"
PICTURE, GROUP, TINTED = 1, 5, 9  # Kinds of objects. The last one is a picture with a colour for each corner.
WORDS = 37                    # The most numbers that an object has.
COLOUR, PLACE, TURN, EXTENT, BOX, CORNERS = 0, 7, 10, 14, 17, 21  # Where they start among these.
WHOLE, QUATERNION = 6, 5      # Kinds of tracks: whole numbers, and a turn. All others are fractions.
HIDDEN = 1                    # The bit of an object that nobody sees.


def key(name):
    """The key of an object, a script or a texture. Small and capital letters are the same."""
    return convert.solid_key(name.upper().encode("latin-1"))


INIT = key("Init")


@dataclass
class Thing:
    """An object of a screen."""
    name: str = ""
    kind: int = 0
    number: int = 0
    key: int = 0
    flags: int = 0
    texture: int = None       # The key of its picture's name.
    parent: int = 0
    words: bytes = b""
    scripts: dict = field(default_factory=dict)  # For each key its length, the script behind it, and its tracks.


@dataclass(frozen=True)
class Layer:
    """A picture on a screen, ready to be painted."""
    name: str
    texture: int
    place: tuple              # Its middle.
    across: tuple             # From its left side to its right side, and from its upper side to its lower one.
    down: tuple
    colours: tuple            # Red, green, blue and alpha from 0 to 1 at its corners: the upper left one, then clockwise.
    box: tuple = (0., 0., 1., 1.)  # The part of the texture on it: left, top, right and bottom.


def _parts(raw):
    at = 0
    while at+8 <= len(raw):
        tag, size = raw[at:at+4], int.from_bytes(raw[at+4:at+8], "little")
        require(at+8+size <= len(raw), "a part of a screen is longer than the screen")
        yield tag, raw[at+8:at+8+size]
        at += 8+size


def _fields(raw):
    at = 0
    while at+4 <= len(raw):
        tag, size = raw[at:at+2], int.from_bytes(raw[at+2:at+4], "little")
        require(at+4+size <= len(raw), "a field of a screen is longer than its object")
        yield tag, raw[at+4:at+4+size]
        at += 4+size


def _text(raw):
    return raw.partition(b"\0")[0].decode("latin-1")


def _number(raw):
    return int.from_bytes(raw[:4], "little")


def _script(raw):
    """The key of a script, its length, the script behind it, and its tracks: kind, first number and keys. Each key has its time and its
    values. The first one is the base, and the others say how far the values are from it."""
    name = length = then = at = 0
    tracks = []
    for tag, value in _fields(raw):
        if tag == b"Sh":
            name, length = struct.unpack_from("<2I", value)
        elif tag == b"Sl":
            length = _number(value)
        elif tag == b"Sc":
            then = _number(value)
        elif tag == b"FI":
            kind, size = value[:2]
            require(size in (4, 8, 12, 16), "a track of a script has another size")
            tracks.append([kind, at, size, []])
            at += size//4
        elif tag == b"To" and tracks:
            tracks[-1][1] = _number(value)
            at = tracks[-1][1]+tracks[-1][2]//4
        elif tag in (b"Tb", b"Kd") and tracks:
            size = tracks[-1][2]
            rows = [(struct.unpack_from("<i", value, i)[0], value[i+4:i+4+size]) for i in range(0, len(value)-3-size, 4+size)]
            tracks[-1][3] = rows[:1] if tag == b"Tb" else rows
    return name, (length, then, [tuple(track) for track in tracks])


def _thing(raw, textures):
    thing = Thing()
    for part, body in _parts(raw):
        if part == b"Scrp":
            name, script = _script(body)
            thing.scripts.setdefault(name, script)
        if part != b"ObjD":
            continue
        for tag, value in _fields(body):
            if tag == b"Ot":
                thing.kind = _number(value)
            elif tag == b"On":
                thing.name = _text(value)
            elif tag == b"OP":
                thing.number, thing.key, thing.flags, picture = struct.unpack_from("<3Ih", value)
                thing.texture = textures[picture] if 0 <= picture < len(textures) else None
            elif tag == b"PA":
                thing.parent = _number(value)
            elif tag == b"SA":
                require(len(value) <= 4*WORDS, "an object of a screen has too many numbers")
                thing.words = bytes(value)
    thing.words = thing.words.ljust(4*WORDS, b"\0")
    return thing


def parse(raw):
    """The name of a package and its objects."""
    require(raw[:4] == MAGIC and 8+_number(raw[4:8]) <= len(raw), "not a screen of the menu")
    name, textures, things = "", [], []
    parts = list(_parts(raw[8:8+_number(raw[4:8])]))
    for tag, body in parts:
        if tag == b"PkHd":
            name = _text(body[0x18:])
        elif tag == b"Res\xcc":
            rows = dict(_parts(body))
            names, wanted = rows.get(b"RsNm", b""), rows.get(b"RsRq", bytes(4))
            require(len(wanted) >= 4+24*_number(wanted), "a screen asks for more than it lists")
            for i in range(_number(wanted)):
                at, kind = struct.unpack_from("<2I", wanted, 8+24*i)
                # A path of the makers' own disc. The game knows a texture by the name of the file alone.
                file = _text(names[at:]).replace("\\", "/").rpartition("/")[2]
                textures.append(key(file.rpartition(".")[0] or file) if kind == 1 else None)
    for tag, body in parts:
        if tag == b"Obj\xcc":
            things += [_thing(row, textures) for kind, row in _parts(body) if kind == b"FOb\xea"]
    require(name, "a screen without a name")
    return name, things


def find(raw, names):
    """The objects of the screens with these names in an unpacked file of the game."""
    wanted, found = {name.lower(): name for name in names}, {}

    def look(tag, start, end):
        if tag == 0x30203 and raw[start:start+4] != MAGIC:
            for row in convert.chunks(raw, start, end):
                look(*row)
        elif tag in (0x30203, 0x30210) and len(found) < len(wanted):
            package = raw[start:end] if tag == 0x30203 else convert.unpack(raw[start+4:end])
            head = next((body for part, body in _parts(package[8:]) if part == b"PkHd"), b"")
            name = wanted.get(_text(head[0x18:]).lower())
            if name and name not in found:
                found[name] = parse(package)[1]

    for row in convert.chunks(raw, recursive=True):
        look(*row)
    return found


def _product(a, b):
    """One turn behind another one. Both are quaternions with the real part at the end."""
    (ax, ay, az, aw), (bx, by, bz, bw) = a, b
    return (aw*bx+bw*ax+by*az-ay*bz, aw*by+bw*ay+bz*ax-az*bx, aw*bz+bw*az+bx*ay-ax*by, aw*bw-ax*bx-ay*by-az*bz)


def _settled(thing):
    """The numbers of an object after its first script, and after the ones that follow on it."""
    words, name, seen = bytearray(thing.words), INIT, set()
    while name in thing.scripts and name not in seen:
        seen.add(name)
        length, name, tracks = thing.scripts[name]
        for kind, at, size, keys in tracks:
            if not keys or 4*at+size > len(words):
                continue
            (_, base), *others = keys
            value = base
            if others:
                change = next((row for time, row in reversed(others) if time <= length), others[0][1])
                form = f"<{size//4}{'i' if kind == WHOLE else 'f'}"
                a, b = struct.unpack(form, base), struct.unpack(form, change)
                value = struct.pack(form, *(_product(a, b) if kind == QUATERNION and size == 16 else [x+y for x, y in zip(a, b)]))
            words[4*at:4*at+size] = value
    return bytes(words)


def layers(things, pictures=(), hidden=()):
    """The pictures of a screen, the first one to be painted first. pictures gives objects another texture by their names, or None to
    hide them, and hidden has beginnings of names that do not show either."""
    numbers = {thing.number: thing for thing in things}
    words = {id(thing): _settled(thing) for thing in things}
    pictures = {key(name): texture for name, texture in dict(pictures).items()}
    space = {}

    def seen(thing):
        return not (thing.flags & HIDDEN or thing.name.startswith(tuple(hidden)) or pictures.get(thing.key, 0) is None)

    def world(thing, depth=0):
        """The axes at an object, its place, how far behind it is, its colour, and whether anybody sees it."""
        if id(thing) in space:
            return space[id(thing)]
        require(depth < 32, "an object of a screen is in itself")
        axes, place, away, colour, shown = np.eye(2), np.zeros(2), 0., np.ones(4), seen(thing)
        if thing.parent:
            require(thing.parent in numbers, "an object of a screen has lost its group")
            above = numbers[thing.parent]
            axes, place, away, colour, visible = world(above, depth+1)
            axes, shown = axes*struct.unpack_from("<2f", words[id(above)], 4*EXTENT), shown and visible
        own = words[id(thing)]
        x, y, z = struct.unpack_from("<3f", own, 4*PLACE)
        i, j, k, w = struct.unpack_from("<4f", own, 4*TURN)
        place = place+axes @ (x, y)
        if i or j or k:
            axes = axes @ [[1-2*(j*j+k*k), 2*(i*j-k*w)], [2*(i*j+k*w), 1-2*(i*i+k*k)]]
        colour = colour*np.clip(struct.unpack_from("<4i", own, 4*COLOUR), 0, 255)/255
        space[id(thing)] = axes, place, away+z, colour, shown
        return space[id(thing)]

    found = []
    for i, thing in enumerate(things):
        texture = pictures.get(thing.key, thing.texture)
        if thing.kind not in (PICTURE, TINTED) or not texture:
            continue
        axes, place, away, colour, shown = world(thing)
        if not shown or colour[3] <= .5/255:
            continue
        own = words[id(thing)]
        width, height = struct.unpack_from("<2f", own, 4*EXTENT)
        corners = np.ones((4, 4))
        if thing.kind == TINTED:
            corners = np.clip(np.reshape(struct.unpack_from("<16i", own, 4*CORNERS), (4, 4)), 0, 255)/255
        # The game keeps blue first.
        colours = tuple(tuple(float(v) for v in row[[2, 1, 0, 3]]) for row in corners*colour)
        layer = Layer(thing.name, texture, tuple(map(float, place)), tuple(map(float, axes @ (width, 0))), tuple(map(float, axes @ (0, height))),
                      colours, struct.unpack_from("<4f", own, 4*BOX))
        # The farthest one first, and of two at the same distance the later one.
        found.append(((-away, -i), layer))
    return [layer for _, layer in sorted(found, key=lambda row: row[0])]


# ----------------------------------------------------------------- pictures

def canvas(colour=(0, 0, 0, 0)):
    return Image.new("RGBA", (SIZE[0]*FINE, SIZE[1]*FINE), colour)


def _tinted(image, colours):
    if all(abs(v-1) < 1e-3 for row in colours for v in row):
        return image
    if len(set(colours)) == 1:
        return Image.merge("RGBA", [band.point([round(v*part) for v in range(256)]) for band, part in zip(image.split(), colours[0])])
    x, y = ((np.arange(n)+.5)/n for n in image.size)
    upper, right, lower, left = map(np.array, colours)
    mixed = (1-y)[:, None, None]*(upper+(right-upper)*x[:, None])+y[:, None, None]*(left+(lower-left)*x[:, None])
    return Image.fromarray(np.rint(np.asarray(image)*mixed).astype(np.uint8), "RGBA")


def paint(image, layer, texture):
    """Put a layer with its texture on a canvas."""
    left, top, right, bottom = layer.box
    if layer.box != (0., 0., 1., 1.):
        wide, high = (max(1, math.ceil(abs(b-a)*n)) for a, b, n in ((left, right, texture.width), (top, bottom, texture.height)))
        texture = texture.transform((wide, high), Image.Transform.EXTENT, (left*texture.width, top*texture.height, right*texture.width, bottom*texture.height),
                                    Image.Resampling.BILINEAR)
    texture = _tinted(texture, layer.colours)
    axes = FINE*np.array([layer.across, layer.down]).T
    middle = FINE*(np.array(layer.place)+np.array(SIZE)/2)
    if abs(np.linalg.det(axes)) < 1e-6:
        return
    reach = abs(axes).sum(1)/2
    low = np.maximum(np.floor(middle-reach), 0).astype(int)
    high = np.minimum(np.ceil(middle+reach), image.size).astype(int)
    if (low >= high).any():
        return
    # From the canvas back to the texture.
    back = np.array(texture.size)[:, None]*np.linalg.inv(axes)
    start = back @ (low-middle)+np.array(texture.size)/2
    rows = [v for row, first in zip(back, start) for v in (*row, first)]
    image.alpha_composite(texture.transform(tuple(high-low), Image.Transform.AFFINE, rows, Image.Resampling.BILINEAR), tuple(low))


def small(image, size=SIZE):
    """A canvas in the size of the screen."""
    return image.resize(size, Image.Resampling.BOX)
