# SPDX-License-Identifier: Apache-2.0
"""Read the owner's PC gauge and type sheets into one indexed PS1 texture page.

No images or character outlines are part of the public source. The face, marks
and glyphs are stationary. The guest draws the needle, route and readouts.
"""
from math import cos, sin, pi
from pathlib import Path
import struct

from PIL import Image, ImageDraw, ImageFilter

if __package__:
    from .convert import COURSES, DRAGS, MAX_BYTES, chunks, course_line, require, solid_key, source, tangents, unpack
    from .textures import TextureIndex
else:
    from convert import COURSES, DRAGS, MAX_BYTES, chunks, course_line, require, solid_key, source, tangents, unpack
    from textures import TextureIndex

LETTERS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-/:."
# More characters for sentences, with the size of each. The guest makes an apostrophe of the comma.
SIGNS = {"!": (3, 10), "#": (8, 9), "?": (7, 10), "$": (7, 11), ",": (3, 4)}
LARGE = "FONT_CONDUITMDITCTT38BI"
LCD = "LCD_LET48"
SOURCES = ("Global/INGAMEB.BUN", "Languages/LanguageTextures.bin")
SMOOTH = Image.Resampling.LANCZOS


def _font(raw, name, sheet):
    """Read the PC FNTF's glyph table; coordinates address the matching TPK."""
    for tag, start, end in chunks(raw, recursive=True):
        if tag != 0x30201 or raw[start:start+32].split(b"\0", 1)[0].upper() != name.encode("ascii"):
            continue
        p = start + 512
        require(p + 24 <= end and raw[p:p+4] == b"FNTF", "invalid PC font header")
        count, = struct.unpack_from("<H", raw, p + 10)
        offset, = struct.unpack_from("<I", raw, p + 20)
        require(0 < count <= 4096 and offset >= 24 and p+offset+16*count <= end,
                "out-of-bounds PC glyph table")
        glyphs = {}
        alpha = sheet.getchannel("A")
        for i in range(count):
            key, w, h, x, y = struct.unpack_from("<HBBHH", raw, p + offset + 16*i)
            if chr(key) not in LETTERS and chr(key) not in SIGNS:
                continue
            require(w and h and x + w <= sheet.width and y + h <= sheet.height,
                    "PC glyph exceeds texture")
            mask = alpha.crop((x, y, x+w, y+h))
            box = mask.getbbox()
            require(box is not None, "empty PC glyph")
            glyphs[chr(key)] = mask.crop(box)
        require(all(c in glyphs for c in ("0123456789" if name == LCD else LETTERS)),
                "missing PC characters")
        return glyphs
    raise ValueError(f"missing PC font {name}")


def _ink(mask, rgb):
    im = Image.new("RGBA", mask.size, rgb)
    im.putalpha(mask)
    return im


def _type(mask, cell, dims, offset=(0, 0)):
    w, h = dims
    canvas = Image.new("L", cell)
    canvas.paste(mask.resize(dims, SMOOTH), ((cell[0]-w)//2+offset[0], (cell[1]-h)//2+offset[1]))
    edge = canvas.filter(ImageFilter.MaxFilter(3))
    shade = _ink(edge.point(lambda v: int(v * .78)), (2, 7, 18))
    result = Image.new("RGBA", cell)
    result.alpha_composite(shade, (1, 1))
    result.alpha_composite(shade)
    result.alpha_composite(_ink(canvas, (255, 255, 255)))
    return result


def _ring(im, box, angles, color, width):
    # Supersample only the trim. The rest of the sheet stays on its source grids.
    tmp = Image.new("RGBA", (4*im.width, 4*im.height))
    ImageDraw.Draw(tmp).arc(tuple(4*t for t in box), *angles, fill=color, width=round(width*4))
    im.alpha_composite(tmp.resize(im.size, SMOOTH))


def _instrument(idx, face):
    im = Image.new("RGBA", (148, 136))
    cx, cy = 82, 70
    backing = idx.require("3RDPERSON_7000FILL").crop((0, 0, 136, 128)).getchannel("A")
    im.alpha_composite(_ink(backing, (4, 9, 21)), (12, 0))
    # Accent the opening cut in the PC third-person face at 45 degrees.
    side = Image.new("RGBA", (4*im.width, 4*im.height))
    dr = ImageDraw.Draw(side)
    for j in range(101):
        a = pi * (.75 + .01*j)
        def point(radius):
            return round(4*(cx+radius*cos(a))), round(4*(cy+radius*sin(a)))
        bright = (247, 251, 255) if j < 80 else (255, 109, 67)
        mid = (63, 185, 250) if j < 80 else (255, 53, 33)
        dr.line([point(56), point(66)], (*mid, 115), width=8)
        if j % 2 == 0:
            dr.line([point(56 if j % 10 == 0 else 61), point(66)],
                    bright if j % 10 == 0 else mid, width=7 if j % 10 == 0 else 4)
    im.alpha_composite(side.resize(im.size, SMOOTH))
    for i in range(11):
        a = pi * (.75 + .1*i)
        x, y = round(cx+49*cos(a)), round(cy+49*sin(a))
        for n, c in enumerate(str(i)):
            tex = _type(face[c], (10, 13), (7, 9))
            im.alpha_composite(tex, (x-5+(n*7-3 if i == 10 else 0), y-6))
    _ring(im, (15, 3, 149, 137), (135, 315), (193, 230, 255, 242), 1.2)
    _ring(im, (26, 14, 138, 126), (135, 315), (109, 191, 243, 216), .75)
    # Crop the PC percentage scale and reserve independently. The ARM reveals
    # 0..60 rows of fill as the Atari 5200's 0..30 tank reading changes.
    scale = idx.require("NOS_LINES").crop((8, 80, 120, 252)).resize((45, 69), SMOOTH)
    im.alpha_composite(scale, (0, 0))
    tank = idx.require("NOS_FILL").crop((24, 98, 114, 248)).getchannel("A").resize((36, 60), SMOOTH)
    im.alpha_composite(_ink(tank, (0, 14, 22)), (6, 7))
    for text, x, y, step in [("KM/H", 103, 108, 8), ("X1000", 80, 38, 6)]:
        for i, ch in enumerate(text):
            label = _type(face[ch], (step+2, step+4), (step-1, step))
            im.alpha_composite(label, (x+i*step, y))
    return im, _ink(tank.point(lambda a: min(255, a*2)), (255, 255, 255))


def _projection(root, track):
    """Use exactly the resampled, start-line-rotated path exported by convert.py.

    Returns its nodes, the size of the map, and what the converter says about it.
    """
    require(type(track) is int and track in COURSES, "unknown course for instruments")
    raw = (root / f"Tracks/TRACKB{source(track)[0]}.lzc").resolve(strict=True)
    require(raw.is_relative_to(root) and raw.is_file() and raw.stat().st_size <= MAX_BYTES,
            "invalid track file")
    raw, meta = unpack(raw.read_bytes()), {}
    return *fit(course_line(raw, track, meta)), meta


def fit(pts):
    """Scale a route into the radar's circle. Also returns the size of its map."""
    width, height = ([min(v), max(v)] for v in ([p.real for p in pts], [p.imag for p in pts]))
    center = complex(sum(width), sum(height)) / 2
    radius = max(abs(p-center) for p in pts)
    require(radius > 0, "empty radar projection")
    # Source maps place north at the top. The 256-square PC maps use about
    # 230 texels along the long axis; the guest needs room inside a circle.
    scale = 42 / radius
    nodes = [complex(54, 54) + scale*(p-center).conjugate() for p in pts]
    span = max(width[1]-width[0], height[1]-height[0]) * scale * (256/230)
    return nodes, span


def radar(data, track, path):
    """Write a private, guest-readable table; the game selects nodes every frame."""
    nodes, _, meta = _projection(Path(data).resolve(strict=True), track)
    write_radar(nodes, path, seam=meta.get("seam"))


def write_radar(nodes, path, seam=None):
    count = len(nodes)
    ways = tangents(nodes, seam) if seam else None
    rows = ["/* Local PC route conversion. Keep private. */",
            "static const struct RadarPoint { unsigned char x,y; signed char dx,dy; }",
            f"radar_nodes[{count}]={{"]
    for j, p in enumerate(nodes):
        v = ways[j] if ways else nodes[(j+1) % count] - nodes[j-1]
        require(abs(v) > 0, "degenerate radar tangent")
        tip = 7 * v / abs(v)
        rows.append(f"    {{{round(p.real)},{round(p.imag)},{round(tip.real)},{round(tip.imag)}}},")
    rows.append("};")
    target = Path(path)
    require(not target.is_symlink() and target.name == "radar.h", "invalid radar header destination")
    target.write_text("\n".join(rows)+"\n", encoding="ascii")


def _radar(idx, nodes, span, track, finish):
    ground, number = (9, 28, 43), source(track)[0]
    name, image = f"TRACK{number}_MAP", Image.new("RGB", (256, 256), ground)
    # The PC game has no overview of most drag strips. Their route lies on a plain ground.
    drawn = idx.get(name) if number in DRAGS else idx.require(name)
    if drawn:
        # Clear the painted route from the PC overview before plotting the actual
        # simulation spline. Some overviews omit chicanes or include a side street.
        require(drawn.size == image.size, "unexpected map size")
        image.putdata([ground if b > 138 and b > r + 40 else (r, g, b)
                       for r, g, b in struct.iter_unpack("BBB", drawn.convert("RGB").tobytes())])
    s = max(1, round(span*4))
    im = Image.new("RGBA", (432, 432), (5, 17, 32, 255))
    im.paste(image.resize((s, s), SMOOTH), ((432-s)//2, (432-s)//2))
    dr = ImageDraw.Draw(im)
    path = nodes[:finish+1] if finish else nodes + nodes[:1]
    points = [(round(p.real*4), round(p.imag*4)) for p in path]
    for color, line in [((4, 15, 30), 15), ((62, 145, 213), 11), ((217, 244, 255), 6)]:
        dr.line(points, color, line, joint="curve")
    if finish:
        x, y = points[-1]
        for i in range(3):
            for j in range(4):
                color = (240, 248, 252) if (i+j)%2 else (12, 22, 36)
                dr.rectangle((x+8*i, y-16+8*j, x+8*i+7, y-9+8*j), color)
    mask = Image.new("L", im.size)
    ImageDraw.Draw(mask).ellipse((12, 12, 420, 420), 255)
    im.putalpha(mask)
    im = im.resize((108, 108), SMOOTH)
    _ring(im, (2, 2, 106, 106), (0, 360), (130, 190, 234, 168), 1.5)
    _ring(im, (4, 4, 104, 104), (0, 360), (16, 39, 66, 206), 2)
    for a in range(0, 360, 90):
        _ring(im, (1, 1, 107, 107), (a-10, a+10), (216, 244, 255, 250), 2)
    return im


def texts(language):
    """The place of every text of the game by its key: where it starts, and where all of them end."""
    found = {}
    for tag, start, end in chunks(language):
        if tag != 0x39000:
            continue
        require(start+16 <= end, "missing PC language header")
        count, table, text = struct.unpack_from("<III", language, start+4)
        require(16 <= table <= table+8*count <= text <= end-start, "bad PC string table")
        for key, offset in struct.iter_unpack("<II", language[start+table:start+table+8*count]):
            found.setdefault(key, (start+text+offset, end))
    return found


def string(language, name, longest=64, among=None):
    """A text of the game by its name or its key, or None. Whoever needs many of them passes texts() as among."""
    key = name if isinstance(name, int) else solid_key(name.encode("ascii"))
    p, end = (texts(language) if among is None else among).get(key, (0, 0))
    if not end:
        return None
    stop = language.find(b"\0", p, min(end, p+longest))
    require(p <= stop, f"bad PC text {name}")
    return language[p:stop].decode("cp1252", "replace")


def _track_name(language, track):
    name = string(language, f"TRACK_NAME_{source(track)[0]}")
    require(name is not None, "missing PC circuit name")
    name = name.upper().removesuffix(" CONSTRUCTION")
    # The sheet has 200 pixels for the name.
    name = "".join(c for c in name.replace("&", "AND") if c in LETTERS+" ")
    while len(name) > 19 and " " in name:
        name = name.rpartition(" ")[0]
    require(0 < len(name) <= 19, "unsupported PC circuit name")
    return name


def atlas(idx, face, lcd, name, nodes, span, track, finish=None):
    """Draw the sheet from two sets of glyph masks and the course's name.

    An open course ends at the node with the number finish.
    """
    sheet = Image.new("RGBA", (256, 256))
    dial, tank = _instrument(idx, face)
    sheet.paste(dial)
    sheet.paste(tank, (0, 136))
    sheet.paste(_radar(idx, nodes, span, track, finish), (148, 0))
    corner = idx.require("3RDPERSON_BOXCORNER").crop((7, 5, 163, 53))
    sheet.paste(_ink(corner.resize((108, 28), SMOOTH).getchannel("A"), (2, 10, 26)), (148, 108))
    needle = idx.require("3RDPERSON_RPMDIAL").crop((0, 57, 16, 127))
    sheet.paste(needle, (40, 136))
    for i in range(10):
        # The narrow LCD '1' has the same advance as the other speed digits.
        glyph = _type(lcd[str(i)], (20, 28), (10 if i == 1 else 18, 25), (3 if i == 1 else 0, 0))
        sheet.paste(glyph, (56+20*i, 136))
        sheet.paste(_type(face[str(i)], (20, 23), (16, 19)), (56+20*i, 164))
    for i, c in enumerate(LETTERS):
        w = max(4, min(11, round(face[c].width*11/29)))
        h = {"-": 3, ".": 3, ":": 8}.get(c, 11)
        sheet.paste(_type(face[c], (14, 16), (w, h), (0, 4 if c == "." else 0)),
                    (14*(i % 18), 208+16*(i//18)))
    for i, (c, size) in enumerate(SIGNS.items()):
        if c in face:
            sheet.paste(_type(face[c], (10, 12), size, (0, 4 if c == "," else 0)), (206+10*i, 196))
    # Pre-compose fixed labels. Each takes one GP0 sprite in a racing frame.
    for x, text in [(56, "POS"), (92, "LAP"), (128, "TIME")]:
        for j, ch in enumerate(text):
            sheet.alpha_composite(_type(face[ch], (14, 16), (10, 11)), (x+10*j, 188))
    sheet.paste(idx.require("CAR_MARKERB").crop((5, 6, 24, 29)).rotate(180).resize((12, 14), SMOOTH),
                (174, 188))
    sheet.paste(idx.require("SHIFT_LIGHT"), (188, 188))
    for j in range(7):
        sheet.paste(idx.require("SHIFT_LIGHT").resize((7, 7), SMOOTH), (206+7*j, 188))
    left = 156 - (len(name)*10+4)//2
    for j, ch in enumerate(name):
        if ch != " ":
            w = max(4, min(11, round(face[ch].width*11/29)))
            sheet.alpha_composite(_type(face[ch], (14, 16), (w, 11)), (left+10*j, 240))
    return sheet


def _pack(sheet):
    """Separate opaque and half-blend palette ranges. Index zero means a hole.

    Black is a hole as well, also when an ink of the guest makes it out of a dark color. Every ink
    has one channel at unity, so a dark color with something in each channel stays what it is.
    """
    rgb = sheet.convert("RGB")
    alpha = sheet.getchannel("A").tobytes()
    inputs = rgb.tobytes()
    page = bytearray(len(alpha))
    clut = bytearray(512)
    for first, colors, stp, lo, hi in ((1, 159, 0, 183, 256), (160, 96, 0x8000, 58, 183)):
        active = [i for i, a in enumerate(alpha) if lo <= a < hi]
        if not active:
            continue
        pixels = b"".join(inputs[3*i:3*i+3] for i in active)
        indexed = Image.frombytes("RGB", (len(active), 1), pixels).quantize(colors)
        for i, entry in zip(active, indexed.tobytes()):
            page[i] = first + entry
        for i, (r, g, b) in enumerate(struct.iter_unpack("BBB", bytes(indexed.getpalette())[:colors*3])):
            levels = [r >> 3, g >> 3, b >> 3]
            if not stp and max(levels) < 8:
                levels = [max(1, level) for level in levels]
            struct.pack_into("<H", clut, (first+i)*2, levels[0] | levels[1] << 5 | levels[2] << 10 | stp)
    return bytes(page), bytes(clut)


def _language(root):
    raw = (root / "Languages/English.bin").resolve(strict=True)
    require(raw.is_relative_to(root) and raw.is_file() and raw.stat().st_size <= 8*1024*1024,
            "invalid language pack")
    return unpack(raw.read_bytes())


def title(data, track):
    """The name of a circuit in the game's own language file."""
    return _track_name(_language(Path(data).resolve(strict=True)), track)


def bake(data, track=1001):
    """Return PS1 8-bit indices (256x256) and the little-endian 256-word CLUT."""
    root = Path(data).resolve(strict=True)
    language = _language(root)
    nodes, span, meta = _projection(root, track)
    idx = TextureIndex(root, (*SOURCES, f"Tracks/TEX{source(track)[0]}TRACK.BIN"))
    face, lcd = (_font(language, name, idx.require(name)) for name in (LARGE, LCD))
    return _pack(atlas(idx, face, lcd, _track_name(language, track), nodes, span, track, meta.get("finish")))
