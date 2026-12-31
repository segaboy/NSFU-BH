# SPDX-License-Identifier: Apache-2.0
"""Made-up covers for the made-up magazines. They are made of the same things as those of the PC game: two screens with their
objects, some textures, and a camera for each cover."""
from functools import lru_cache
import struct

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

if __package__:
    from . import covers, demo_papers, screens
else:
    import covers
    import demo_papers
    import screens

SIDE = 512
WIDE, HIGH = 424, 480         # A cover in the middle of the screen.
INKS = dict(night=(18, 22, 46), sea=(12, 92, 132), sun=(250, 176, 32), rose=(226, 44, 108), lime=(150, 208, 44), snow=(238, 240, 244),
            coal=(30, 31, 36), rust=(196, 74, 30), plum=(96, 40, 128), sky=(94, 180, 232))
# For each magazine its background with two inks, the ink of its name, its badge if it has one, the camera, and what else is in it.
ROWS = (
    ("bridge", "night", "sky", "sun", 0, 0, "THE FASTEST WAY HOME", "TEN BRIDGES AT 3 AM"),
    ("speed", "rust", "sun", "snow", 1, 1, "DOORS FIRST", "HOW TO MISS A LAMP POST"),
    ("rays", "sea", "snow", "sun", 0, 2, "ONE CUP, THREE WINNERS", "WHAT IS UNDER THE HOOD"),
    ("towers", "plum", "rose", "snow", 2, 3, "WHO SLEEPS AT ALL", "THE LAST NOODLE BAR"),
    ("dots", "snow", "sky", "rust", 0, 4, "KERBS OF THE YEAR", "A LETTER FROM A GUTTER"), ("rays", "lime", "coal", "snow", 1, 0, "ROUND IS BACK", "FIVE IS THE NEW FOUR"),
    ("towers", "night", "sun", "lime", 0, 1, "ALL ABOUT BLUE BULBS", "SEEN FROM A TREE"), ("grid", "night", "rose", "sky", 0, 2, "FORTY WRONG TURNS", "MAPS WE LOVE"),
    ("dots", "sun", "rust", "coal", 2, 3, "WAITING WITH STYLE", "SANDWICHES"), ("speed", "coal", "lime", "lime", 0, 4, "GRIND LESS", "SEVEN IS A LOT"),
    ("bridge", "plum", "sun", "snow", 0, 0, "A TOWN WITHOUT DAYS", "POSTCARDS"), ("rays", "sun", "snow", "rust", 1, 1, "NINE FOR THE ROAD", "SCREWS EXPLAINED"),
    ("speed", "sea", "snow", "sun", 0, 2, "TURN IT UP", "NEIGHBOURS ARE FINE"), ("grid", "coal", "sun", "sun", 2, 3, "NOTHING LEFT TO BUY", "THE LONGEST BILL"),
    ("towers", "sea", "sun", "snow", 1, 4, "PEOPLE LOOK", "WHY WE WAVE"), ("dots", "rose", "snow", "snow", 0, 0, "STILL WET", "TEN KINDS OF RED"),
    ("bridge", "sea", "snow", "sun", 0, 1, "MIRRORS EVERYWHERE", "POLISH"), ("rays", "rose", "sun", "snow", 2, 2, "THE BIG SHINE", "LIGHTS ON LIGHTS"),
    ("grid", "plum", "sky", "snow", 1, 3, "NOBODY ELSE HAS IT", "KEEP IT THAT WAY"), ("speed", "night", "rose", "snow", 0, 4, "STRAIGHT ON", "THEN STOP"),
    ("dots", "lime", "sea", "coal", 0, 0, "ONCE AROUND", "AND ONCE MORE"), ("speed", "plum", "sky", "sun", 2, 1, "SMOKE SIGNALS", "TYRES WE MISS"),
    ("bridge", "rust", "sun", "snow", 1, 2, "FROM A TO B", "B IS NICE"))
# How far the camera is turned, tilted and away, how far it is moved, what it sees from side to side, how far it leans, and where it looks.
POSES = ((236, 95, 8.8, 0, 0, 0, 42, 0, .28, .28, .72), (302, 99, 8.8, 0, .3, 0, 42, -7, -.05, .2, .7), (247, 112, 8.9, 0, 0, 0, 42, 5, .1, .1, .5),
         (52, 96, 8.8, 0, 0, 0, 42, 6, -.2, .15, .75), (285, 91.5, 8, 0, .1, 0, 44, -10, .1, .05, .6))


def _font(size):
    return ImageFont.load_default(size)


def _ramp(low, high, part):
    return np.asarray(low)+(np.asarray(high, float)-low)*part[..., None]


def ground(kind, dark, light, seed):
    """What is at the back of a cover."""
    random = np.random.default_rng(seed)
    a, b = np.array(INKS[dark], float), np.array(INKS[light], float)
    x, y = np.meshgrid((np.arange(SIDE)+.5)/SIDE, (np.arange(SIDE)+.5)/SIDE)
    if kind == "rays":
        turn = np.arctan2(y-.62, x-.5)
        rgb = _ramp(a, a*.45+b*.55, .5+.5*np.clip(np.sin(turn*18)*6, -1, 1))*(1.1-.5*np.hypot(x-.5, y-.62))[..., None]
    elif kind == "dots":
        step, part = SIDE/26, np.clip(1.15*y-.05, 0, 1)
        i, j = (x*SIDE+y*SIDE)/step*.7071, (x*SIDE-y*SIDE)/step*.7071
        reach = np.hypot(i % 1-.5, j % 1-.5)
        rgb = _ramp(a, b*.8, np.clip((.72*np.sqrt(part)-reach)*9, 0, 1))
    elif kind == "speed":
        rows = np.convolve(random.random(SIDE+60), np.ones(5)/5, "same")
        lines = np.stack([np.interp(x[0]*(1.2+rows[i]), np.linspace(0, 2.4, 40), random.random(40)) for i in range(SIDE)])
        rgb = _ramp(a*.5, b, np.clip(1.6*(lines-.25)*abs(y-.68)**.5, 0, 1))
        rgb = np.where((y > .74)[..., None], a*.3+rgb*.25, rgb)
    elif kind == "grid":
        deep = np.clip((y-.56)/.44, 1e-3, 1)
        lines = np.maximum(np.cos((x-.5)/deep*14)**60, np.cos(2.2/deep)**24*np.clip(deep*3, 0, 1))
        sky = _ramp(a*.35, b, np.clip(y/.56, 0, 1)**3*.8)
        sun = np.hypot(x-.5, (y-.4)*1.05) < .21
        stripe = (y < .38) | (np.sin(y*190) > (y-.38)*8-.6)
        sky = np.where((sun & stripe)[..., None], np.array([255., 206, 92]), sky)
        rgb = np.where((y > .56)[..., None], _ramp(a*.3, b, lines), sky)
    else:
        rgb = _ramp(a*.45, a*.7+b*.3, np.clip(y/.62, 0, 1)**2)
        image = Image.fromarray(np.uint8(np.clip(rgb, 0, 255)))
        pen = ImageDraw.Draw(image)
        if kind == "towers":
            for deep in (.45, .8):
                at = -10
                while at < SIDE:
                    wide, high = int(random.integers(34, 74)), int(random.integers(120, 270)*deep/.6)
                    pen.rectangle((at, 330-high, at+wide, 340), tuple(int(v) for v in a*(.75-.6*deep)))
                    for u in range(at+5, at+wide-6, 9):
                        for v in range(330-high+6, 326, 12):
                            if random.random() < .42:
                                pen.rectangle((u, v, u+4, v+6), tuple(int(v) for v in b*(.45+.55*random.random())))
                    at += wide+int(random.integers(2, 12))
        else:
            for at in (96, 408):
                pen.rectangle((at-8, 60, at+8, 334), tuple(int(v) for v in b*.75))
            for start, end, dip in ((-120, 96, 60), (96, 408, 230), (408, 640, 60)):
                points = [(start+(end-start)*t, 66+dip*(1-(2*t-1)**2)) for t in np.linspace(0, 1, 33)]
                pen.line(points, tuple(int(v) for v in b), 5)
                for u, v in points[::2]:
                    pen.line((u, v, u, 310), tuple(int(v) for v in b*.6), 2)
            pen.rectangle((0, 308, SIDE, 326), tuple(int(v) for v in b*.6))
        image = image.filter(ImageFilter.GaussianBlur(1.2))
        rgb = np.asarray(image, float)
        # The street in front of it is wet.
        mirror = np.asarray(image.transpose(Image.Transpose.FLIP_TOP_BOTTOM).filter(ImageFilter.BoxBlur((3, 14))), float)
        rgb = np.where((y > .645)[..., None], .4*np.roll(mirror, 330-SIDE+330, 0)+a*.12, rgb)
    noise = random.normal(0, 2.5, (SIDE, SIDE, 1))
    return Image.fromarray(np.uint8(np.clip(rgb+noise, 0, 255))).convert("RGBA")


def head(title, ink, number, lines):
    """The name of a magazine, what is in it, and its price."""
    image = Image.new("RGBA", (SIDE, SIDE))
    pen, colour = ImageDraw.Draw(image), INKS[ink]+(255,)
    edge = (10, 10, 14, 255) if sum(INKS[ink]) > 300 else (244, 244, 244, 255)
    rows = [title] if len(title) < 13 else [title[:cut] for cut in [title.rfind(" ", 0, 2+len(title)*2//3)]]+[title[title.rfind(" ", 0, 2+len(title)*2//3)+1:]]
    top = 34
    for row in rows:
        size = 150
        while pen.textlength(row, _font(size))+12 > SIDE-36:
            size -= 2
        size = min(size, 118 if len(rows) == 1 else 88)
        box = pen.textbbox((0, 0), row, _font(size), stroke_width=5)
        pen.text((SIDE/2-(box[0]+box[2])/2, top-box[1]), row, colour, _font(size), stroke_width=5, stroke_fill=edge)
        top += box[3]-box[1]+4
    pen.text((22, 8), f"NO. {number}    NOBODY'S FAVOURITE SINCE NEVER", INKS["snow"]+(255,), _font(19), stroke_width=2, stroke_fill=(10, 10, 14, 255))
    for y, line, size in ((SIDE-104, lines[0], 38), (SIDE-58, lines[1], 26)):
        pen.text((22, y), line, colour if size > 30 else INKS["snow"]+(255,), _font(size), stroke_width=3, stroke_fill=edge if size > 30 else (10, 10, 14, 255))
    pen.rectangle((SIDE-108, SIDE-62, SIDE-20, SIDE-16), (250, 250, 250, 255))
    at, random = SIDE-102, np.random.default_rng(number)
    while at < SIDE-29:
        wide = int(random.integers(1, 5))
        pen.rectangle((at, SIDE-57, at+wide-1, SIDE-22), (16, 16, 16, 255))
        at += wide+int(random.integers(2, 5))
    return image


def badge(kind):
    """A sticker on the cover: a star, or a round one."""
    image = Image.new("RGBA", (SIDE, SIDE))
    pen, middle = ImageDraw.Draw(image), (SIDE-104, 262)
    points = 24 if kind == 1 else 60
    ink = INKS["sun"] if kind == 1 else INKS["rose"]
    turns = [(i*np.pi/points, 84 if i % 2 or kind == 2 else 66) for i in range(2*points)]
    pen.polygon([(middle[0]+r*np.sin(t), middle[1]-r*np.cos(t)) for t, r in turns], ink+(255,))
    text = "FREE\nPOSTER" if kind == 1 else "100\nPAGES"
    pen.multiline_text(middle, text, (16, 16, 20, 255) if kind == 1 else (250, 250, 250, 255), _font(36), "mm", 2, "center", stroke_width=1)
    return image


def _solid():
    return Image.new("RGBA", (16, 16), (255, 255, 255, 255))


def thing(name, kind, number, picture=None, place=(0, 0, 0), size=(1, 1), parent=0, colour=(255, 255, 255, 255), corners=None, turn=(0, 0, 0, 1), flags=0,
          box=(0, 0, 1, 1), scripts=None):
    """An object of a screen. Its colours are red, green, blue and alpha."""
    def ink(row):
        return row[2], row[1], row[0], row[3]
    words = struct.pack("<4i3f3f4f3f4f", *ink(colour), 0, 0, 0, *place, *turn, *size, 1, *box)
    for row in corners or ():
        words += struct.pack("<4i", *ink(row))
    return screens.Thing(name, kind, number, screens.key(name), flags, picture and screens.key(picture), parent, words.ljust(4*screens.WORDS, b"\0"), scripts or {})


def objects():
    """The two screens. The one in front has black sides, which a group holds, and a shade at the fold."""
    black, clear, side = (0, 0, 0, 255), (0, 0, 0, 0), (640-WIDE)/2
    # The first script brings the sides from outside, and another one after it has nothing to do with a cover.
    arrive = {screens.INIT: (400, 0, [(0, screens.PLACE, 12, [(0, struct.pack("<3f", 0, 0, 20)), (0, struct.pack("<3f", -900, 0, 0)), (400, bytes(12))])]),
              screens.key("Leave"): (400, 0, [(6, 0, 16, [(0, bytes(16))])])}
    back = [thing("MagazineBack", screens.PICTURE, 1, "BLANK", (0, 0, 50), (WIDE, HIGH)),
            thing("behind", screens.PICTURE, 2, "SOLID", (0, 0, 90), (640, 480), colour=(4, 4, 6, 255))]
    front = [thing("sides", screens.GROUP, 1, place=(-900, 0, 20), size=(2, 2), scripts=arrive),
             thing("left_side", screens.PICTURE, 2, "SOLID", (-(WIDE+side)/4, 0, 0), (side/2, 240), 1, black),
             thing("right_side", screens.PICTURE, 3, "SOLID", ((WIDE+side)/4, 0, 0), (side/2, 240), 1, black),
             thing("fold", screens.TINTED, 4, "SOLID", (-WIDE/2+13, 0, 40), (26, HIGH), corners=((0, 0, 0, 200), clear, clear, (0, 0, 0, 200))),
             thing("MagazineFront", screens.PICTURE, 5, "BLANK", (0, 0, 60), (WIDE, HIGH)),
             thing("MagazineChick", screens.PICTURE, 6, "BLANK", (0, 0, 70), (WIDE, HIGH)),
             thing("MagazineText_1", screens.PICTURE, 7, "SOLID", (0, 0, 10), (WIDE, 60)),
             thing("nobody_sees_it", screens.PICTURE, 8, "SOLID", (0, 0, 5), (640, 480), flags=screens.HIDDEN)]
    return back, front


def pictures():
    """The names of all textures, each with a function that draws it."""
    found = dict(SOLID=_solid, BADGE_1=lambda: badge(1), BADGE_2=lambda: badge(2))
    for number, (row, (title, _)) in enumerate(zip(ROWS, demo_papers.MAGAZINES), 1):
        kind, dark, light, ink, _, _, *lines = row
        found[f"BACK_{number}"] = lambda kind=kind, dark=dark, light=light, number=number: ground(kind, dark, light, number)
        found[f"HEAD_{number}"] = lambda title=title, ink=ink, number=number, lines=lines: head(title, ink, number, lines)
    return found


def looks():
    return [covers.Look(screens.key(f"HEAD_{number}"), screens.key(f"BADGE_{row[4]}") if row[4] else None, screens.key(f"BACK_{number}"), POSES[row[5]])
            for number, row in enumerate(ROWS, 1)]


def design():
    """What the covers are made of, as covers.read() returns it."""
    drawn = {screens.key(name): draw for name, draw in pictures().items()}
    return covers.Design(*objects(), lru_cache(8)(lambda key: drawn[key]() if key in drawn else None), looks())
