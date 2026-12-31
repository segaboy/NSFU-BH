# SPDX-License-Identifier: Apache-2.0
"""The covers of the career's magazines, with a place for the player's own car on each of them.

A cover of the PC game has a picture at the back, then the car, and in front of it a frame, the head of the magazine and
sometimes a photo of a model. Tables say which of them a magazine may have, and from where a camera sees the car. All of
this comes from the player's own game data. How it is stored follows Michael Malura's re-nfsu:
engine/assets/magazine_cover_data.cpp, engine/game/magazine_cover.cpp and engine/scene/fe_scene.cpp. See NOTICE. The
changes are listed in docs/papers.md.

On the board the car is in front of all pictures. So everything but the car goes into one picture, and a mask says where
some of it hides the car. src/papers_menu.h shows both.
"""
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from math import atan2, isfinite, pi, radians, tan
from pathlib import Path
import struct

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

if __package__:
    from . import convert, screens, showroom, textures
    from .convert import require
else:
    import convert
    import screens
    import showroom
    import textures
    from convert import require

ISSUES = 23                   # As in papers.py, which has the same number.
BACK, FRONT = "DummyMagazineBack.fng", "DummyMagazine.fng"
TEXTURES = "FrontEnd/MAGAZINE_TEXTURES.BIN"
MORE = "FrontEnd/FrontB.lzc", "Global/GLOBALB.BUN"
TABLES, RECORDS = 0x30230, (0x0c, 0x10, 0xa8, 0x10, 0x14, 0x38, 0x168, 0x50)  # The list of the covers, and the bytes in a row of its eight tables.
MASK = 512                    # Its width and height. The guest stretches it over the screen.
SOLID = 204                   # From here on, of 255, something hides the car. A shade over it cannot be shown, and is left out.
CORNER = 10, 412, 104, 468    # Here the guest names the keys. No car covers them, and the picture is dark enough for them.
BOX = (-2.4, 2.4), (-1., 1.), (0., 1.5)  # Of a car, in metres: to its nose, to its left and up.
GROUND = .02                  # The game's road lies so far below the wheels.
FOCAL = 400.                  # Pixels of the guest's lens.
NEAR, FAR = 3.02, 26.5        # The guest sees nothing in front of the first one or behind the second one.
TURN, PLACE = 4096, 1024      # What the guest takes for one, and for a metre.
BEHIND, FRONT_BYTES = 2*screens.SIZE[0]*screens.SIZE[1], 2*MASK*MASK  # A cover on the disc: its picture, and then its mask.
BYTES = BEHIND+FRONT_BYTES


@dataclass(frozen=True)
class Look:
    """What a cover shows: the keys of its textures, and the eleven numbers of its camera."""
    head: int
    model: int
    back: int
    pose: tuple


@dataclass
class Design:
    """What all covers are made of: the objects of both screens, a function that returns the texture of a key, and a look for each magazine."""
    back: list
    front: list
    texture: object
    looks: list


# ---------------------------------------------------------------- the game

def tables(raw):
    """The rows of the eight tables in an unpacked file of the game."""
    for tag, start, end in convert.chunks(raw, recursive=True):
        if tag != TABLES:
            continue
        require(end-start >= 4*len(RECORDS), "the list of the covers is too short")
        counts, at, found = struct.unpack_from(f"<{len(RECORDS)}I", raw, start), start+4*len(RECORDS), []
        require(at+sum(count*size for count, size in zip(counts, RECORDS)) == end, "the list of the covers has another layout")
        for count, size in zip(counts, RECORDS):
            found.append([raw[at+size*i:at+size*(i+1)] for i in range(count)])
            at += count*size
        return found
    raise ValueError("no covers in this game data")


def _options(row, count, first):
    """The numbers in a list. The game takes the first one of a list that says it is empty."""
    return struct.unpack_from("<16i", row, first)[:max(1, min(16, count))]


def looks(rows):
    """The look of each magazine. The game throws dice for it when a magazine comes. Here each one always looks the same, and as few as
    possible have something in common."""
    _, heads, _, models, backs, poses, variants, places = rows
    views, used, found = [struct.unpack_from("<11f", row, 0xc) for row in poses], set(), []

    def pick(which, number, options, good):
        options = [option for option in options if good(option)]
        if not options:
            return -1
        order = [options[(number+i) % len(options)] for i in range(len(options))]
        best = next((option for option in order if (which, option) not in used), order[0])
        used.add((which, best))
        return best

    def texture(table, option):
        return struct.unpack_from("<I", table[option], 0xc)[0] if 0 <= option < len(table) else None

    for number, place in enumerate(places[:ISSUES]):
        variant = pick("variant", number, _options(place, *struct.unpack_from("<i", place, 0xc), 0x10), lambda option: 0 <= option < len(variants))
        if variant < 0:
            found.append(None)
            continue
        counts = struct.unpack_from("<5i", variants[variant], 0x10)
        head, _, model, back, pose = (pick(which, number, _options(variants[variant], count, 0x28+0x40*which),
                                           (lambda option: 0 <= option < len(views) and camera(views[option]) is not None) if which == 4 else lambda option: True)
                                      for which, count in enumerate(counts))
        found.append(Look(texture(heads, head), texture(models, model), texture(backs, back), views[pose]) if pose >= 0 else None)
    return found+[None]*(ISSUES-len(found))


def read(data):
    """What the covers of the PC game in the given folder are made of."""
    data = Path(data).resolve(strict=True)
    front, world, own = (convert.unpack((data/name).resolve(strict=True).read_bytes()) for name in (*MORE, TEXTURES))
    found = {}
    for raw in (own, front, world):
        for tag, start, end in convert.chunks(raw, recursive=True):
            if tag == 0xb3300000:
                try:
                    for record in textures._pack(raw, start, end):
                        found.setdefault(record.key, record)
                except ValueError:
                    continue  # A cover without this pack is better than none.
    rows, menu = tables(world), screens.find(front, (BACK, FRONT))
    require(set(menu) == {BACK, FRONT}, "the game data has no screens for the covers")
    return Design(menu[BACK], menu[FRONT], lru_cache(64)(lambda key: found[key].image() if key in found else None), looks(rows))


# --------------------------------------------------------------- the camera

def _turned(vector, axis, angle):
    return vector*np.cos(angle)+np.cross(axis, vector)*np.sin(angle)+axis*(axis @ vector)*(1-np.cos(angle))


def camera(pose):
    """The camera of a cover for the guest, or None if the guest cannot stand there.

    The game says how far the camera is turned around the car, how far it is tilted from straight above, how far away it is, how far it
    is moved, how much it sees from side to side, how far it leans, and at which place it looks. The guest gets three rows of
    numbers. Each one takes a point of the car, in metres to its nose, to its left and up, and says how far it is to the right, down
    and ahead of the lens. The first three numbers of a row belong to the point, and the last one is added. The first two rows
    already have the zoom."""
    if not all(map(isfinite, pose)) or not 5 < pose[6] < 150:
        return None
    yaw, tilt, away, x, y, z, angle, lean = pose[:8]
    eye = np.array([-x, -y, -(z+away)], float)
    for a, b, turn in ((1, 2, -radians(tilt)), (0, 1, -radians(yaw))):
        eye[a], eye[b] = eye[a]*np.cos(turn)-eye[b]*np.sin(turn), eye[a]*np.sin(turn)+eye[b]*np.cos(turn)
    ahead = np.array(pose[8:11], float)-eye
    if np.hypot(ahead[0], ahead[1]) < 1e-3:
        return None
    ahead /= np.linalg.norm(ahead)
    right = np.cross(ahead, _turned(np.array([0., 0., 1.]), ahead, radians(lean)))
    right /= np.linalg.norm(right)
    zoom = screens.SIZE[0]/2/tan(radians(angle)/2)/FOCAL
    rows = np.stack([zoom*right, -zoom*np.cross(right, ahead), ahead])
    shift = -rows @ (eye-[0, 0, GROUND])
    depths = [rows[2] @ (x, y, z)+shift[2] for x in BOX[0] for y in BOX[1] for z in BOX[2]]
    if min(depths) < .2:
        return None
    # A larger car that is farther away looks the same, and so does a smaller one that is nearer.
    scale = 1 if min(depths) >= NEAR and max(depths) <= FAR else NEAR/min(depths)
    rows = np.column_stack([rows, shift])*scale
    if scale*max(depths) > FAR or (abs(rows)*([TURN]*3+[PLACE]) > 32767).any():
        return None
    return rows


def spot(rows, x, y, z):
    """The pixel at which a camera sees a point of the car, and how far away it is."""
    right, down, ahead = rows @ (x, y, z, 1)
    return screens.SIZE[0]/2+FOCAL*right/ahead, screens.SIZE[1]/2+FOCAL*down/ahead, ahead


def light(rows):
    """From where the light comes for this camera, in 128 steps. In the showroom it turns with the car too."""
    return int(atan2(rows[2][1], rows[2][0])/(2*pi)*128) & 127


# --------------------------------------------------------------- a picture

def shadow(image, rows):
    """Darken the ground below the car."""
    fine = screens.FINE
    for along, across, dark, soft in ((2.35, 1.02, .5, .16), (2.1, .84, .45, .07)):
        points = [spot(rows, x, y, 0) for x, y in ((along, across), (along, -across), (-along, -across), (-along, across))]
        mask = Image.new("L", image.size)
        ImageDraw.Draw(mask).polygon([(fine*x, fine*y) for x, y, _ in points], round(255*dark))
        mask = mask.filter(ImageFilter.GaussianBlur(float(fine*FOCAL*soft/rows[2][3])))
        image.paste((0, 0, 0, 255), (0, 0), mask)


def compose(design, look, rows):
    """A cover without its car, and how much of its front there is at each place, from 0 to 255. The first picture is 640 by 480, and
    the second one is a mask. The third return value has the objects without a texture."""
    behind, front, lost = screens.canvas((0, 0, 0, 255)), screens.canvas(), []
    for image, things, pictures in ((behind, design.back, dict(MagazineBack=look.back)),
                                    (front, design.front, dict(MagazineFront=look.head, MagazineChick=look.model))):
        # The game has a place for a line of text here, but no text.
        for layer in screens.layers(things, pictures, ("MagazineText",)):
            texture = design.texture(layer.texture)
            if texture is None:
                lost.append(layer.name)
            else:
                screens.paint(image, layer, texture)
        if image is behind:
            shadow(behind, rows)
    behind.alpha_composite(front)
    picture, dark = screens.small(behind).convert("RGB"), Image.new("L", screens.SIZE)
    ImageDraw.Draw(dark).rectangle(CORNER, 190)
    picture.paste((0, 0, 0), (0, 0), dark.filter(ImageFilter.GaussianBlur(4)))
    return picture, screens.small(front, (MASK, MASK)).getchannel("A"), lost


def masked(alpha):
    """The mask for the guest: black where something hides the car, and nothing anywhere else."""
    solid = np.asarray(alpha) >= SOLID
    left, top, right, bottom = (round(v*MASK/n) for v, n in zip(CORNER, 2*screens.SIZE))
    solid = solid.copy()
    solid[top:bottom, left:right] = True
    return np.where(solid, 0x8000, 0).astype("<u2").tobytes()


def press(design, folder=None):
    """The covers of all magazines: for each one its picture and its mask, its camera, and its light. A magazine that has none gets
    None. folder gets a picture of each cover with a box in place of the car."""
    found, lost = [], set()
    for number, look in enumerate(design.looks):
        rows = camera(look.pose) if look else None
        if rows is None:
            found.append(None)
            continue
        picture, alpha, without = compose(design, look, rows)
        lost.update(without)
        found.append(dict(raw=showroom.pack(np.asarray(picture).astype(float))+masked(alpha), light=light(rows),
                          turn=[round(v*(TURN if i < 3 else PLACE)) for row in rows for i, v in enumerate(row)]))
        if folder:
            boxed(picture, alpha, rows).save(Path(folder)/f"cover-{number+1:02}.png")
    return found, sorted(lost)


def boxed(picture, alpha, rows):
    """A cover with the outline of a car's box where nothing hides it."""
    image, hidden = picture.copy(), alpha.resize(picture.size).point(lambda v: 255 if v >= SOLID else 0)
    pen = ImageDraw.Draw(image)
    corners = [(x, y, z) for x in BOX[0] for y in BOX[1] for z in (*BOX[2],)]
    for i, a in enumerate(corners):
        for b in corners[i+1:]:
            if sum(p != q for p, q in zip(a, b)) == 1:
                # The nose is red.
                pen.line([spot(rows, *a)[:2], spot(rows, *b)[:2]], (255, 60, 40) if a[0] > 0 and b[0] > 0 else (90, 230, 255), 2)
    image.paste(picture, (0, 0), hidden)
    return image


# --------------------------------------------------------------- a package

def keep(folder, found):
    """Write the pictures into a folder, and return what the index says about them."""
    rows = []
    for cover in found:
        if cover:
            name = sha256(cover["raw"]).hexdigest()
            require(len(cover["raw"]) == BYTES, "a cover has another size")
            (Path(folder)/f"{name}.bin").write_bytes(cover["raw"])
        rows.append(cover and dict(sha256=name, turn=cover["turn"], light=cover["light"]))
    return rows


def check(rows):
    """Refuse what the guest cannot hold."""
    require(len(rows) == ISSUES and all(row is None or (len(row["turn"]) == 12 and all(-32768 <= v <= 32767 for v in row["turn"]) and
            0 <= row["light"] < 128) for row in rows), "the covers of the magazines")
