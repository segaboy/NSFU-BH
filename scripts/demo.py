# SPDX-License-Identifier: Apache-2.0
"""A made-up city, car and field for the four-car renderer.

The real game needs the owner's PC data. This module draws stand-ins for the
same converted images, so the complete guest program can run and be tested
anywhere. Every texture is painted here and every number is invented.
"""
from colorsys import hsv_to_rgb
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from itertools import accumulate
import json
import math
from pathlib import Path
from random import Random
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import city
import convert
from convert import require
import fleet
import garage as g
import grid
import instruments
import mesh
import nightscape
import polygons
import powertrain
import presets
import rear
import style as points
import visuals

CARS = ("COUPE", "HATCH")
CAR = CARS[0]
SIGNS = "NOODLES HOTEL RADIO 24H CAFE GARAGE TAXI ARCADE DINER BOWL PARK SUSHI".split()
# The outline of fleet._body, then tail, nose, half width, height, both axles
# and the place of a lamp and an exhaust. All in metres.
SHELLS = {"COUPE": ("SUPRA", (-2.2, 2.2, .9, 1.26), (1.3, -1.35), (-2.18, .62, .72), (-2.2, .45, .3)),
          "HATCH": ("GOLF", (-2.15, 1.95, .87, 1.44), (1.2, -1.35), (-2.13, .6, .84), (-2.15, .5, .28))}


# ---------------------------------------------------------------- materials

def _picture(rgb):
    return Image.fromarray(np.asarray(rgb).clip(0, 255).astype(np.uint8)).convert("RGBA")


def _noise(seed, size, level, spread):
    w, h = size
    grain = np.random.default_rng(seed).normal(0, spread, (h, w, 1))
    return _picture(np.asarray(level, float)+grain)


def _windows(seed, columns, rows, wall, lit):
    """A facade at night with some of its windows lit."""
    draw = Random(seed)
    im = Image.new("RGBA", (128, 128), (*wall, 255))
    pen = ImageDraw.Draw(im)
    w, h = 128/columns, 128/rows
    for x in range(columns):
        for y in range(rows):
            tone = draw.choice(((255, 214, 140), (214, 232, 255), (255, 240, 205))) if draw.random() < lit else (19, 26, 40)
            level = draw.uniform(.6, 1)
            pen.rectangle((x*w+w*.18, y*h+h*.2, (x+1)*w-w*.18, (y+1)*h-h*.25), tuple(int(c*level) for c in tone))
    return im


def _shop(seed):
    draw = Random(seed)
    im = _windows(seed, 5, 6, (46, 43, 48), .5)
    pen = ImageDraw.Draw(im)
    colour = draw.choice(((255, 80, 60), (70, 190, 255), (255, 190, 60), (120, 255, 150)))
    pen.rectangle((0, 84, 127, 98), tuple(c//4 for c in colour))
    pen.text((64, 91), draw.choice(SIGNS), colour, ImageFont.load_default(15), "mm")
    pen.rectangle((8, 101, 119, 126), (236, 208, 150))
    for x in range(8, 120, 28):
        pen.rectangle((x, 101, x+3, 127), (30, 28, 30))
    return im


def _advert(seed):
    draw = Random(seed)
    paper, ink = draw.choice((((20, 40, 120), (255, 240, 120)), ((170, 20, 40), (255, 255, 255)),
                              ((10, 90, 80), (190, 255, 220)), ((240, 220, 60), (30, 20, 60))))
    im = Image.new("RGBA", (128, 64), (*paper, 255))
    pen = ImageDraw.Draw(im)
    pen.rectangle((2, 2, 125, 61), outline=ink, width=2)
    pen.text((64, 32), SIGNS[seed % len(SIGNS)], ink, ImageFont.load_default(26), "mm")
    return im


def _tree():
    im = Image.new("RGBA", (64, 64))
    pen = ImageDraw.Draw(im)
    for i in range(15):
        a = math.pi*(1+i/14)
        x, y = 32+30*math.cos(a), 30+26*math.sin(a)+14*abs(math.cos(a))
        pen.line((32, 34, (32+x)/2, y-6, x, y+6), (28+3*i, 84+4*i, 34, 255), 3)
    return im


class Materials:
    """Stands in for textures.TextureIndex. Draws each material by its role."""
    def __init__(self):
        self.made = {}

    def lookup(self, name):
        return None

    def get(self, name, mip=0):
        """The PC game has no map of most drag strips, so the made-up one has none either."""
        return None if name == f"TRACK{STRIP}_MAP" else self.require(name, mip)

    def require(self, name, mip=0):
        if name not in self.made:
            self.made[name] = self.draw(name)
        return self.made[name]

    def draw(self, name):
        seed = int(sha256(name.encode()).hexdigest()[:8], 16)
        blank = Image.new("RGBA", (256, 256))
        pen = ImageDraw.Draw(blank)
        if name == "RDP_RD_INTERSECT_MA":
            return _noise(seed, (256, 256), (120, 120, 120), 18)
        if name.startswith("RDP_ROAD"):
            return _noise(seed, (256, 256), (70, 72, 78), 9)
        if name.startswith("RDP_"):
            slab = np.asarray(_noise(seed, (128, 64), (96, 95, 92), 6)).copy()
            slab[:, ::32, :3] = slab[::32, :, :3] = 52
            return Image.fromarray(slab)
        if name.startswith("WAL_"):
            y = np.abs(np.linspace(-1, 1, 64))[:, None, None]
            return _picture(np.broadcast_to(150-90*y**2, (64, 128, 1))*[1, 1.02, 1.08])
        if name.startswith("SKY_"):
            y = np.linspace(0, 1, 128)[:, None, None]
            clouds = np.asarray(Image.fromarray(np.random.default_rng(seed).integers(0, 255, (8, 32), np.uint8))
                                .resize((512, 128), Image.Resampling.BICUBIC), float)[:, :, None]/255
            return _picture(np.array([30, 34, 52])+y*[74, 60, 48]+clouds*(1-y*.5)*[26, 27, 34])
        if name == "ARC_ANTENNA":
            pen.line((128, 0, 128, 255), (150, 150, 150, 255), 24)
            return blank
        if name == "ARC_TOWERHAZERDLIGHTS":
            r = np.hypot(*np.mgrid[-1:1:32j, -1:1:32j])[:, :, None]
            return _picture(np.exp(-r*r*9)*[255, 40, 24])
        if name.startswith(("ARC_", "LOD_")):
            draw = Random(seed)
            tone = draw.randrange(20, 40)
            return _windows(seed, draw.randint(5, 9), draw.randint(6, 12), (tone, tone+3, tone+10), draw.uniform(.2, .6))
        if name == "3RDPERSON_7000FILL":
            pen.pieslice((6, 6, 134, 134), 135, 405, (255, 255, 255, 170))
        elif name == "3RDPERSON_RPMDIAL":
            pen.polygon(((8, 58), (12, 120), (4, 120)), (255, 96, 56, 255))
        elif name == "3RDPERSON_BOXCORNER":
            pen.rounded_rectangle((7, 5, 163, 53), 10, (255, 255, 255, 170))
        elif name == "NOS_FILL":
            pen.rounded_rectangle((30, 100, 108, 246), 16, (255, 255, 255, 200))
        elif name == "NOS_LINES":
            for y in range(84, 252, 18):
                pen.line((96, y, 118, y), (140, 220, 255, 255), 4)
        elif name == "CAR_MARKERB":
            pen.polygon(((14, 6), (23, 28), (5, 28)), (255, 210, 64, 255))
        elif name == "SHIFT_LIGHT":
            r = np.hypot(*np.mgrid[-1:1:16j, -1:1:16j])
            im = _picture((1.2-r)[:, :, None]*[255, 255, 255])
            im.putalpha(Image.fromarray(np.where(r < 1, 255, 0).astype(np.uint8)))
            return im
        elif name.endswith("_MAP"):
            return _noise(seed, (256, 256), (34, 44, 58), 3)
        else:
            raise ValueError(f"no made-up material for {name}")
        return blank


# -------------------------------------------------------------------- roads

def _plan(corners, radii, closed):
    """Points every 8 m on a street with rounded corners."""
    parts, count = [], len(corners)
    cuts = []
    for i, p in enumerate(corners):
        a, b = p-corners[i-1], corners[(i+1) % count]-p
        if not closed and i in (0, count-1):
            a = b = a if i else b  # Straight at its ends.
        turn = math.atan2((b/a).imag, (b/a).real)
        cuts.append((turn, radii[i]*math.tan(abs(turn)/2), a/abs(a), b/abs(b)))
    for i, p in enumerate(corners):
        turn, cut, into, out = cuts[i]
        q = corners[(i+1) % count]
        length = abs(q-p)-cut-cuts[(i+1) % count][1]
        require(length > 0, "the corners of the made-up street overlap")
        parts.append((radii[i]*abs(turn), p-into*cut, into, turn))
        parts.append((length, p+out*cut, out, 0))
    parts = parts[1:]+parts[:1] if closed else parts[:-1]  # Start on the first straight.
    total = sum(p[0] for p in parts)
    segments = round(total/8)
    points, index, walked = [], 0, 0.
    for n in range(segments):
        at = n*total/segments
        while at >= walked+parts[index][0]:
            walked += parts[index][0]
            index += 1
        length, origin, heading, turn = parts[index]
        s = at-walked
        if turn:
            r, sign = length/abs(turn), math.copysign(1, turn)
            points.append(origin+heading*r*(math.sin(s/r)+1j*sign*(1-math.cos(s/r))))
        else:
            points.append(origin+heading*s)
    return points


def _lanes(distance):
    """The lanes of the strip in metres from the middle of its road, which parts around an island."""
    swing = 2.4*max(0, 1-(abs(distance-740)/120)**2)
    return [-5.25-swing, -1.75-swing, 1.75+swing, 5.25+swing]


class Street:
    """One made-up street: its name, its plan and its height. jump has the first sector of a ramp, the centimetres that each of
    its sectors rises, and those of the sectors behind it, where the road is gone. steep has such numbers for other hills."""
    def __init__(self, number, name, corners, radii, hill, jump=(), steep=()):
        self.number, self.name = number, name
        self.finish = self.seam = None
        track, backward = convert.source(number)
        closed = track not in (*convert.SPRINTS, STRIP)
        self.points = _plan([complex(*c) for c in corners], radii, closed)
        if not closed:
            # In the order of convert.sprint_line: the race, the run-out and the way to the start line.
            self.finish, self.seam = len(self.points)-RUN_IN-RUN_OUT, len(self.points)-RUN_IN
            self.points = self.points[RUN_IN:]+self.points[:RUN_IN]
        if backward:
            self.points = self.points[:1]+self.points[:0:-1]
        n = len(self.points)
        height = [hill*math.sin(2*math.pi*i/n)+.3*hill*math.sin(6*math.pi*i/n) for i in range(n)]
        ahead = convert.tangents(self.points, self.seam)
        self.widths = [round(800+110*math.sin(2*math.pi*i*3/n)) for i in range(n)]
        self.extras = {}  # As the converter puts them into meta.
        if number == ARENA:
            self.extras["zones"] = [(2048*n*part//10, 500, 250) for part in (2, 4, 6, 8)]
        if number == STRIP:
            lanes = [_lanes(8*(i if i < self.seam else i-n)) for i in range(n)]
            self.widths = [round(100*row[-1])+175 for row in lanes]
            # A barrier on each side, and an island that the road runs around.
            self.extras.update(lanes=[[round(256*x) for x in row] for row in lanes],
                               closures=[[520, 600, 1, 0], [980, 1060, 8, 0]], walls=[[700, 780, 2], [980, 1060, 4]])
        more = {first+i: rise for first, *row in steep for i, rise in enumerate(row)}
        rises, self.gap = {}, range(0)
        if jump:
            first, ramp, gap = jump
            rises = dict(enumerate((*ramp, *gap), first))
            self.gap = range(first+len(ramp), first+len(rises))
            self.extras["jumps"] = [[first, self.gap.start, self.gap.stop]]
        self.road = []
        for i in range(n):
            k = (i+1) % n
            turn = 1+0j if k == self.seam else ahead[i]*ahead[k].conjugate()
            lamps = (3 if i % 4 == 1 else 0) | (4 if i % 3 == 0 else 0) | (8 if i % 5 == 0 else 0)
            self.road.append((round(1000*math.atan2(turn.imag, turn.real)),
                              rises.get(i, round(100*height[k])-round(100*height[i])+more.get(i, 0)), self.widths[i], lamps))
        self.extras["hill"] = convert.hill([height/100 for height in accumulate((row[1] for row in self.road), initial=0)],
                                           dict(self.extras, finish=self.finish))


# The numbers are those of the game's streets, since the guest keeps its
# records and picks its rules by them. Nothing else is alike.
CIRCUITS, ARENA, STRIP = (1001, 1002, 1003), 1302, 1201
MORE = (1102, 2001)  # A sprint, and the first circuit in reverse.
RUN_IN, RUN_OUT = 20, 24  # Sectors of a sprint before its start line and behind its finish line.
STREETS = (
    (1001, "SOUTH LOOP", ((0, 0), (520, 0), (520, 190), (330, 190), (330, 380), (120, 380), (-90, 300), (-90, 90)),
     (60, 45, 40, 48, 60, 80, 70, 60), 4),
    (1002, "HARBOR LANE", ((0, 0), (760, 0), (760, 150), (420, 150), (420, 290), (640, 290), (640, 460), (0, 460)),
     (70, 50, 45, 45, 45, 50, 60, 90), 7, (),
     # Over a hill, up another one in steps, and down again behind the harbor. Together they end as high as they began.
     ((24, 30, 70, 100, 120, 120, 100, 60, 20, 0, -30, -80, -130, -170, -170, -130, -90, -50, -20),
      (50, 120, 200, 200, 40, 0, 120, 200, 200, 60), (215, -60, -140, -220, -250, -220, -140, -30, 40, 80, 50),
      (290, 50, 90, 50, -50, -110, -70, 40))),
    (1003, "SHORT SQUARE", ((0, 0), (300, 0), (300, 170), (0, 170)), (45, 40, 50, 40), 2),
    (ARENA, "DRIFT YARD", ((0, 0), (260, 0), (260, 130), (130, 130), (130, 280), (-60, 280), (-60, 120)),
     (45, 40, 42, 45, 50, 45, 50), 0),
    (STRIP, "TEST MILE", ((0, 0), (700, 0), (1300, 45), (1954, 45)), (0, 1200, 1200, 0), 3),
    (1102, "RIVER RUN", ((0, 0), (430, 0), (430, 250), (760, 250), (760, 60), (1080, 60)), (0, 50, 60, 45, 70, 0), 5,
     (72, (40, 80, 112, 136, 144), (-200, -200, -200))),  # Over the river, with no bridge.
)
STREETS += ((2001, *STREETS[0][1:]),)


def _blocks(street):
    """Roadside cards in the layout of city._route_cards."""
    draw = Random(street.number)
    walls = {k: (f"ARC_OFFICE{k:02d}" if k < 14 else f"ARC_SHOP{k:02d}") for k in range(28)}
    names = {**walls, **{100+k: f"SGN_ADV_{k:02d}" for k in range(len(SIGNS))}, 200: "ORG_PALMFRONDTOPBUSHIER",
             201: "ORG_PALMTREEBARK"}
    sectors = [[] for _ in street.road]
    for side in (False, True):
        sign, i = (1 if side else -1), 0
        while i < len(sectors):
            length, key = draw.randint(3, 7), draw.randrange(28)
            gap = draw.random() < .12
            height = draw.uniform(6, 11) if key >= 14 else draw.uniform(13, 34)
            back = draw.uniform(2.5, 6)
            for k in range(i, min(i+length, len(sectors))):
                if k in street.gap:
                    continue
                edge = sign*(street.widths[k]*.01+back)
                if gap:
                    if k % 2:
                        x = sign*(street.widths[k]*.01+3)
                        sectors[k].append((.05, side, 200, [(x+dx, h, 0, u, v) for h, v in ((9, 0.), (-.25, 1.))
                                                           for dx, u in ((-2.6, 0.), (2.6, 1.))], "tree"))
                    continue
                sectors[k].append((.4, side, key, [(edge, h, z, u, v) for h, v in ((height, 0.), (0., 1.))
                                                   for z, u in ((-4., 0.), (4., 1.))], "building"))
                if k % 5 == 2:
                    x, base = edge-sign*1.2, draw.uniform(3.2, 5)
                    sectors[k].append((.5, side, 100+draw.randrange(len(SIGNS)),
                                       [(x+dx, h, 1., u, v) for h, v in ((base+2, 0.), (base, 1.))
                                        for dx, u in ((-2., 0.), (2., 1.))], "sign"))
            i += length
    pictures = {}
    for key, name in names.items():
        im = (_tree() if key == 200 else _noise(1, (16, 64), (70, 54, 40), 8) if key == 201 else
              _advert(key-100) if key >= 100 else _shop(key) if key >= 14 else
              Materials().require(name))
        pictures[key] = SimpleNamespace(name=name, image=lambda im=im: im)
    return sectors, pictures


# --------------------------------------------------------------------- cars

def record(car=CAR):
    """A made-up car for powertrain.py and chassis.py: a rear-wheel-drive coupe or a light front-wheel drive."""
    coupe = car == "COUPE"
    raw = bytearray(0xc90)
    raw[:len(car)] = car.encode("ascii")

    def write(offset, *values):
        struct.pack_into(f"<{len(values)}f", raw, 0x110+offset, *values)

    front, rear = ((1.55, 1.35), (1.7, 1.45)) if coupe else ((1.6, 1.4), (1.75, 1.5))
    mass, drive, final = (1.25, 1., 3.9) if coupe else (1.02, 0., 4.2)
    ratios = (3.2, 1.95, 1.35, 1.02, .8) if coupe else (3.4, 2.1, 1.5, 1.15, .93)
    torque = [x*(1 if coupe else .74) for x in (.13, .17, .2, .22, .235, .24, .235, .22, .19)]
    write(0x10, 1.15 if coupe else 1.05, .72, -.16, 0, .32)  # Wheels from the centre of mass, with their radius.
    write(0x70, -1.35, .72, -.16, 0, .32)
    write(0xd0, 12, .5, .42, *front)  # Tyres: scale, side force, holding and sliding grip.
    write(0xf0, 12, .5, .42, *rear)
    write(0x110, mass, 4.3 if coupe else 4., 1.75, 1.3)   # Mass in tonnes, then size.
    write(0x160, 1.9)
    for spring in (0x170, 0x190):
        write(spring+4, 24)          # kN per metre of travel.
        write(spring+16, 6 if spring == 0x170 else 5)  # The bar between both wheels.
    write(0x1b0, .6)  # A launch at this part of the engine's range.
    write(0x1b8, final, final, drive)
    struct.pack_into("<i", raw, 0x110+0x1c8, 5)
    write(0x1d0, -3, 0, *ratios)
    write(0x1f0, 900, 7200, 7800)
    write(0x200, *torque)
    write(0x224, *([.03]*9))
    write(0x260, .00038)
    write(0x270, 1)
    write(0x274, .5, .5, .5)
    # The three upgrades of every part. The best gearbox has six gears.
    for level in (1, 2, 3):
        write(0x2a0+16*level, 1-.05*level, 0, 1.9)
        for axle in (0, 0x20):       # A lower car on stiffer springs.
            write(0x6e0+80*level+axle+4, 24+5*level)
            write(0x6e0+80*level+axle+16, 6+2*level)
        write(0x720+80*level, .01*level, .006*level, .006*level)
        write(0x2a0+64*level, .6)
        write(0x2a8+64*level, final, final, drive)
        write(0x2c8+64*level, *ratios, *([.86*ratios[-1]] if level == 3 else []))
        write(0x360+64*level, 0, 150*level, 150*level, 0, *([.012*level]*9))    # Engine.
        write(0x420+64*level, 0, 100*level, 100*level, 0, *([.008*level]*9))    # Its control unit.
        write(0x4f0+48*level, *([.03+.015*level]*9))                            # Turbo.
        for tyre, (hold, slide) in ((0x570, front), (0x590, rear)):
            write(tyre+64*level, 12, .5, .42+.02*level, hold+.07*level, slide+.06*level)
        write(0x66c+16*level, .2+.04*(level-1))                                 # Nitrous.
        write(0x6f0+16*level, .5+.08*level)                                     # Brakes.
    # What the unique parts add, in the order of chassis.UNIQUE. With the gearbox, all wheels drive.
    write(0x820, .05, .7 if coupe else .3, .03, .08, .05, .05, .04, .04)
    for torque, offset in ((.02, 0x840), (.012, 0x864), (.016, 0x888)):
        write(offset, *([torque]*9))
    return bytes(raw)


def _tile(paint):
    """One 256-pixel page of car surfaces, laid out as fleet.REGIONS."""
    im = Image.new("RGB", (256, 256), (11, 15, 23))
    pen = ImageDraw.Draw(im)
    dark = tuple(c//2 for c in paint)
    x, y, w, h = fleet.REGIONS[0]                               # Rear fascia.
    pen.rectangle((x, y, x+w-1, y+h-1), paint)
    pen.rectangle((x, y+h*.72, x+w-1, y+h-1), dark)
    for a in (.05, .72):
        pen.rounded_rectangle((x+w*a, y+h*.32, x+w*(a+.23), y+h*.5), 5, (235, 26, 20))
    pen.rectangle((x+w*.38, y+h*.52, x+w*.62, y+h*.66), (228, 226, 210))
    x, y, w, h = fleet.REGIONS[1]                               # Rear glass.
    pen.rectangle((x, y, x+w-1, y+h-1), paint)
    pen.rounded_rectangle((x+w*.12, y+h*.1, x+w*.88, y+h*.7), 6, (15, 22, 36))
    x, y, w, h = fleet.REGIONS[2]                               # Side.
    pen.rectangle((x, y, x+w-1, y+h-1), paint)
    pen.polygon(((x+w*.22, y+h*.38), (x+w*.34, y+h*.08), (x+w*.56, y+h*.08), (x+w*.7, y+h*.38)), (15, 22, 36))
    pen.line((x+w*.52, y+h*.1, x+w*.52, y+h*.85), dark, 2)
    for a in (.19, .81):
        cx, cy, r = x+w*a, y+h*.76, h*.25
        pen.ellipse((cx-r, cy-r, cx+r, cy+r), (16, 16, 18))
        pen.ellipse((cx-r*.62, cy-r*.62, cx+r*.62, cy+r*.62), (150, 158, 170))
        pen.ellipse((cx-r*.2, cy-r*.2, cx+r*.2, cy+r*.2), (40, 44, 50))
    x, y, w, h = fleet.REGIONS[3]                               # Roof and bonnet, tail first.
    pen.rectangle((x, y, x+w-1, y+h-1), paint)
    pen.rectangle((x+w*.12, y+h*.28, x+w*.88, y+h*.4), (15, 22, 36))
    for j, rgb in enumerate(((10, 11, 16), paint, (15, 22, 32)), 1):
        pen.rectangle((2+10*j, 237, 10+10*j, 245), rgb)
    return im


def _shell(tile, car=CAR):
    outline, limits, axles, _, _ = SHELLS[car]
    wheels = [(x, side*(limits[2]-.1), 0, 0, .32, .22) for x in axles for side in (1, -1)]
    return fleet._body(outline, limits, None, wheels, np.array(tile))


def _field():
    """Four rival cars that share one 512-pixel page."""
    page = Image.new("RGB", (512, 512))
    models = []
    for i, paint in enumerate(fleet.FINISHES):
        tile = (i % 2)*256, (i//2)*256
        page.paste(_tile(paint), tile)
        models.append(_shell(tile))
    r, g, b = (np.asarray(page, np.uint16) >> 3).transpose(2, 0, 1)
    return models, (0x8000 | (r << 10) | (g << 5) | b).astype("<u2").tobytes()


def player(car=CAR):
    """The same shell in the player's format, whose guest adds paint and light."""
    xyz, faces, uv, _ = _shell((0, 0), car)
    page = Image.new("RGB", (512, 512), (11, 15, 23))
    page.paste(_tile((214, 214, 214)), (0, 0))
    big = np.asarray(page.resize((mesh.SIZE, mesh.SIZE), Image.Resampling.LANCZOS)).reshape(-1, 3)
    atlas = mesh._encode(big, np.ones(len(big), bool)).tobytes()
    normal = mesh._unit(mesh._cross(xyz[faces]))
    middle = uv.mean(axis=1)*fleet.SIZE
    roles = []
    for x, y in middle:
        x0, y0, w, h = fleet.REGIONS[1]
        roles.append("glass" if x0 <= x < x0+w and y0 <= y < y0+h*.75 else "tire" if y > 233 else "paint")
    (x, y, z), pipe = SHELLS[car][3:]
    info = dict(car=car, format="ARGB1555", width=mesh.SIZE, height=mesh.SIZE, vertices=len(xyz), faces=len(faces),
                ground_z=0., lights=[[x, y, z], [x, -y, z]], exhaust=[pipe],
                corner_normals=np.repeat(normal[:, None], 3, axis=1).tolist(), materials=roles)
    return polygons.pack(xyz, faces, uv, atlas, info)


# ------------------------------------------------------------------ package

class Source:
    """The converted images of one made-up street, as build.py takes them."""
    def __init__(self, number=STREETS[0][0]):
        self.street = Street(*next(row for row in STREETS if row[0] == number))
        self.index = Materials()
        self.nodes, self.span = instruments.fit(self.street.points)
        self.meta = dict(fixture=False, made_up=True, course=str(number), title=self.street.name, car=CAR,
                         split1_q24=5536481, split2_q24=11072963, **self.street.extras)
        if self.street.finish:
            self.meta.update(finish=self.street.finish, seam=self.street.seam)

    def headers(self, tmp, data=None):
        street, meta = self.street, self.meta
        faces = convert.fixture()[1]
        raw = convert.header(street.road, faces, meta)
        (tmp/"course.h").write_bytes(raw)
        meta.update(segments=len(street.road), faces=len(faces), guest_sha256=sha256(raw).hexdigest(), sha256={})
        header, shifts = powertrain.compile_record(record())
        (tmp/"car.h").write_text(header, encoding="ascii")
        for name, value in (("course.manifest.json", meta),
                            ("powertrain.json", dict(car=CAR, tune=0, shifts=shifts, source_sha256=""))):
            (tmp/name).write_text(json.dumps(value, indent=2)+"\n", encoding="utf-8")
        self.course_headers(tmp)

    def course_headers(self, tmp):
        """What a race program compiles in besides its road."""
        polygons.optics(tmp/"optics.h")
        instruments.write_radar(self.nodes, tmp/"radar.h", seam=self.street.seam)
        rear.write(rear._art(self.index, convert.source(self.street.number)[0]), tmp/"rear_art.h")

    def scenery(self):
        """The five images that change with the street."""
        street, idx = self.street, self.index
        cards, pictures = _blocks(street)
        for high in (False, True):
            city._frontage(cards, street.widths, high)
        sectors = city._architecture(city._layered(cards), street.widths)
        pages, palettes, places, store = city._loaded(sectors, pictures)
        face = {c: self.glyph(c, 29) for c in (*instruments.LETTERS, *instruments.SIGNS)}
        lcd = {c: self.glyph(c, 40) for c in "0123456789"}
        sheet = instruments.atlas(idx, face, lcd, street.name, self.nodes, self.span, street.number, street.finish)
        back, sky = nightscape._skyline(idx, street.number, True)
        return {"night.rgb565": back, "sky.vdp2": sky, "city.bin": city._pack(sectors, places), "pictures.bin": store,
                "surface.vram": visuals.surface([visuals.asphalt(idx) if street.number in convert.DRIFTS else visuals.road(idx),
                                                 *((page, b"") for page in pages),
                                                 visuals.effects(idx, []), instruments._pack(sheet)], palettes)}

    def images(self, tmp):
        mesh_image, info = player()
        blobs = {**self.scenery(), "car.vram": visuals.saturn(), "mesh.pvr": mesh_image}
        (tmp/"art.json").write_text(json.dumps(dict(inputs={}, assets={"mesh-"+CAR: info}, layout=visuals.PAGES),
                                               indent=2)+"\n", encoding="utf-8")
        return list(blobs.items())

    @staticmethod
    def glyph(letter, size):
        font = ImageFont.load_default(size)
        mask = Image.new("L", (2*size, 2*size))
        ImageDraw.Draw(mask).text((size, size), letter, 255, font, "mm")
        x0, y0, x1, y1 = mask.getbbox()
        # The atlas stretches every glyph to its cell. Keep an I narrow in it.
        side = max(0, round((y1-y0)*.55)-(x1-x0)+1)//2
        return mask.crop((x0-side, y0, x1+side, y1))

    def field(self, out, tmp, manifest):
        models, atlas = _field()
        raw, counts = grid.pack(models, atlas)
        (tmp/"fleet.json").write_text(json.dumps(dict(inputs={}, models=counts, cars=[CAR]*6), indent=2)+"\n",
                                      encoding="utf-8")
        (out/"fleet.pvr").write_bytes(raw)
        manifest["images"].append(dict(target_id="dreamcast.vram_8m", offset=grid.BASE, path="fleet.pvr",
                                       data_only=True, sha256=sha256(raw).hexdigest()))


def career():
    """A made-up career on the made-up courses: a race in the car on loan, two ways to begin, a tournament and a last race.
    Four events have unique parts to choose from."""
    def event(number, mode, stages, needs, purse, *rewards, title, text, rivals=3, skill=2, **more):
        names = "ANVIL", "BIRCH", "COMET"
        return dict(dict(id=number, kind=0, stars=0, mode=mode, title=title, text=text, stages=stages, needs=needs, any=False,
                         rivals=[dict(name=name, car=convert.solid_key(name.encode()), skill=[max(0, skill-i), skill, skill+2]) for i, name in
                                 enumerate(names[:rivals])],
                         traffic=2, band=1., limit=[0., 0., 0.], purse=[purse, 1.5*purse, 2*purse], factor=[1.]*3,
                         rewards=[list(reward) for reward in rewards], prizes=[]), **more)

    return dict(final=9, cars=dict(COUPE=6000, HATCH=4500), prices=[[200+50*part, 400+50*part, 800+50*part] for part in range(9)],
                looks=[[0, 0, 0], [60, 90, 120], [150, 250, 350]],
                coats=[[100+20*kind, 200+20*kind, 400+20*kind] for kind in range(10)], events=[
        event(0, "sprint", [[1102, 1]], [], 6500, ("car", "COUPE"), ("car", "HATCH"), title="SOMEBODY ELSE'S CAR", traffic=1,
              text="A friend lends you this one for a night. Bring it back in first place, and the purse pays for one of your own."),
        event(1, "circuit", [[1001, 2]], [], 400, ("part", 2, 1), ("part", 7, 1), ("look", 1, 1), ("coat", 0, 1),
              ("coat", 8, 1), title="LUNCH BREAK",
              text="Two laps around the block. Three drivers from the noodle bar think they own South Loop!"),
        event(2, "sprint", [[1102, 1]], [], 500, ("part", 6, 1), ("coat", 5, 1), ("coat", 1, 1), ("coat", 7, 1), ("coat", 2, 1),
              title="DOWN THE RIVER",
              text="From the bridge to the harbor, as fast as you can. What could go wrong?"),
        event(3, "drag", [[1201, 1]], [1], 600, ("part", 4, 2), ("look", 2, 1), ("look", 0, 3), ("coat", 3, 1), ("coat", 4, 1),
              title="A MILE IS A MILE", rivals=1,
              text="One rival, four lanes. Shift in the green."),
        event(4, "trial", [[1102, 1]], [2], 500, ("part", 1, 1), ("zone", 0, 1), title="THE LAST FERRY", kind=2, rivals=0,
              limit=[48., 44., 40.], prizes=[["part", 2], ["part", 6], ["part", 7]], text="It leaves in %s. Nobody waits for you."),
        event(5, "knockout", [[1001, 3]], [1, 2], 700, ("part", 5, 1), ("look", 0, 2), ("coat", 0, 2), ("coat", 8, 2),
              title="ONE LESS EACH LAP", any=True, prizes=[["vinyls", 0]],
              text="The last car of each lap goes home."),
        event(6, "drift", [[1302, 2]], [3, 4], 600, ("part", 7, 2), ("coat", 5, 2), ("zone", 0, 2),
              title="YARD WORK", kind=3, any=True, factor=[.5, 1., 1.], prizes=[["body", 4], ["body", 9]],
              text="Slide through all zones of the yard."),
        event(7, "circuit", [[1003, 2], [2001, 1], [1002, 1]], [3, 4, 5, 6], 2000, ("part", 2, 2), ("part", 2, 3),
              title="THREE STREETS CUP", kind=1, skill=4, stars=1,
              text="Three races in a row. Points count, and all your parts have to be fitted."),
        event(9, "circuit", [[1002, 2]], [7], 5000, title="NIGHT SHIFT", kind=4, skill=6, traffic=3, prizes=[["body", 0]],
              text="The last race. Win it and every part and car in town is yours to buy."),
        event(12, "circuit", [[1003, 1]], [], 200, title="PIZZA RUN", kind=8, skill=0, traffic=0,
              text="Short of money? One lap pays the bill.")], loan=dict(car="COUPE", parts=tuned("COUPE")))


def tuned(car):
    """What the car on loan wears, as the slots and keys of a preset: a part of each kind, colours, two vinyls and names of makers."""
    import decals  # These import this module or the builders of the real cars.
    import kits
    shell = {"body": 1, "hood": 3, "roof scoop": 1, "spoiler": 4, "headlights": 1, "taillights": 1, "rims": 4, "exhaust": 2}
    parts = {kits.SLOTS.get(kind, presets.WIDE): presets.named(car, kind, number) for kind, number in shell.items()}
    parts.update({presets.PAINT: presets.named("paints", 31), presets.TINT: presets.named("tints", 4), presets.NEON: presets.named("neons", 4),
                  presets.SPOILER_PAINT: presets.named("paints", 3), presets.RIM_PAINT: presets.named("rims", 2),
                  presets.PIPE_PAINT: presets.named("pipes", 2), presets.BRAKE_PAINT: presets.named("brakes", 0)})
    for i, (vinyl, inks) in enumerate(((("FLAMES", 2), (25, 26, 1)), (("CLAWS", 1), (25,)))):
        parts[presets.VINYLS+i] = presets.named(car, *vinyl)
        parts.update({presets.INKS+4*i+n: presets.named("inks", ink) for n, ink in enumerate(inks)})
    for zone, names in {"windshield": ["OAK MOTOR"], "rear window": ["NOVA"], **dict.fromkeys(("left door", "right door"), ["KITE", "LANTERN", "NOVA"]),
                        **dict.fromkeys(("left panel", "right panel"), ["GRIDLIGHT", "SEVEN MILES"])}.items():
        slot = decals.SLOTS[zone]
        parts[slot] = presets.named(car, zone, "small" if zone.endswith("panel") else "large")
        parts.update({presets.BRANDS+presets.PLACES*(slot-presets.HOOD_DECAL)+n: presets.named(name, "white") for n, name in enumerate(names)})
    return sorted(map(list, parts.items()))


def style():
    """Made-up style points: what each item of style.py pays in which kinds of race, and what looks are worth."""
    def item(kinds, rate, limit=0., lasting=False, least=0., pause=.5, top=1, climb=0, most=-1):
        return dict(lasting=lasting, kinds=kinds, least=least, pause=pause, limit=limit, cap=0., rate=rate, top=top, climb=climb, most=most)

    road, every = points.CIRCUIT | points.SPRINT, 15
    found = {points.WALL: item(points.DRIFT, -6., -30.), points.CHAIN: item(points.DRIFT, 90., top=4, climb=1),
             points.SLIDE: item(road, 160., 12., True, .4, .3), points.AIR: item(road, 240., 30., True, .5, .2),
             points.VICTORY: item(every, 600.), points.PURGE: item(road, 80., most=1),
             points.TRAFFIC: item(road | points.DRAG, -200.), points.LEAD: item(road, 150., top=4, climb=1),
             points.SECTION: item(road | points.DRAG, 60., top=5, climb=1), points.LAP: item(points.CIRCUIT, 180., top=3, climb=1),
             points.RACE: item(road | points.DRAG, 500.), points.MISS: item(road | points.DRAG, 70., top=4, climb=1),
             points.DRAFT: item(road | points.DRAG, 90., 10., True, .5, .3), points.TIME: item(road, 40.),
             points.START: item(points.DRAG, 120., most=1), points.WRECK: item(points.DRAG, -1.), points.ENGINE: item(points.DRAG, -1.)}
    found.update({points.LONG+i: item(points.DRIFT, 70.*2**i, least=600.*2**i) for i in range(7)})
    return dict(items=[found.get(i, item(0, 0.)) for i in range(points.ITEMS)],
                worth=[[8+2*(i % 5), 20+4*(i % 5), 45+6*(i % 5), 60+8*(i % 5)] for i in range(len(points.LOOKS))])


def looks():
    """Made-up colours: a wheel of gloss, metallic and pearl paints, some tints and lights, inks for vinyls, and the ones for
    rims, exhausts and brakes."""
    def wheel(i, count, strength=1., bright=1.):
        return [round(255*v) for v in hsv_to_rgb(i/count, strength, bright)]

    def paint(finish, level, facing, turned, shine, sheen):
        return dict(finish=finish, level=level, facing=facing, turned=turned, shine=shine, sheen=sheen, strength=(128, 104, 112)[finish])

    # From the side, every other colour of the wheel looks like the next one. The converter allows that for a gloss paint too.
    gloss = [paint(0, 1+i//8, *both, [128]*3, [128]*3) for i, both in enumerate(
        [*([[shade]*3]*2 for shade in (255, 150, 70, 24)), *((wheel(i, 20), wheel(i+i % 2, 20)) for i in range(20))])]
    metal = [paint(1, 1+i//4, wheel(i, 12, .7, .8), wheel(i, 12, .8, .45), [220]*3, [190]*3) for i in range(12)]
    pearl = [paint(2, 1+i//5, wheel(i, 13, .8, .85), wheel(i+4, 13, .8, .9), wheel(i+4, 13, .3), wheel(i+4, 13, .5)) for i in range(13)]
    found = dict(paints=gloss+metal+pearl,
                 tints=[dict(level=1+i//3, glass=wheel(i, 7, .8, .9) if i else [40]*3, depth=60+20*i) for i in range(8)],
                 neons=[dict(level=1+i//4, light=wheel(i%6, 6), other=wheel((i+3*(i > 5))%6, 6)) for i in range(12)],
                 inks=[dict(level=1+i//24, color=[(255, 36, 24), (250, 250, 250), (20, 20, 24)][i] if i < 3 else
                            wheel(i%12, 12, 1-.35*(i//24), 1-.3*(i//12%2))) for i in range(72)],
                 rims=[dict(level=1+i//10, color=[[28]*3, [110, 114, 122], [236, 176, 60]][i] if i < 3 else wheel(i-3, 23, .9)) for i in range(26)],
                 pipes=[dict(level=1+i//3, color=[[32]*3, [240, 180, 70], [90, 130, 255], [255, 96, 60], [90, 230, 150], [190, 110, 255]][i]) for i in range(6)],
                 brakes=[dict(level=1+i//3, color=[[230, 20, 16], [255, 196, 0], [20, 90, 240], [30, 180, 60], [255, 110, 0], [240]*3][i])
                         for i in range(6)])
    return {kind: [dict(row, key=presets.named(kind, i)) for i, row in enumerate(rows)] for kind, rows in found.items()}


def garage(package, boothush):
    """Give a --demo package every made-up street, car and tuning level, in the layout of garage.py."""
    import bodywork
    import build  # These import this module or the builders of the real courses.
    import career as story
    import cast
    import courses
    import covers
    import looks as wardrobe
    import demo_car
    import demo_cast
    import demo_covers
    import demo_decals
    import demo_movies
    import demo_papers
    import demo_songs
    import demo_sounds
    import demo_vinyls
    import drift_course
    import line
    import moviebank
    import papers
    import parts
    import skins
    import songbank
    import soundbank
    import stickers
    package = Path(package).resolve(strict=True)
    base = g.local(package, "nsfu.images.json").read_bytes()
    manifest = json.loads(base)
    contract = g.machine.contract(Path(boothush), manifest["board_id"])
    inverse = g.local(package, "diagnostics/inverse.h").read_bytes()
    streets = {row[0]: Source(row[0]) for row in STREETS}
    bodies = {car: g.body_image(car, convert.fixture()[1]) for car in CARS}
    tunes = {(car, level): powertrain.compile_record(record(car), level) for car in CARS for level in g.TUNES}
    mixes = parts.every({car: record(car) for car in CARS})

    def program(number, tmp, *extra):
        tmp.mkdir(exist_ok=True)
        streets[number].course_headers(tmp)
        return g.course_image(tmp, contract["guest_abi"], streets[number].street.road, streets[number].meta,
                              inverse, True, True, extra)

    with TemporaryDirectory(dir=package) as scratch, ThreadPoolExecutor(4) as pool:
        tmp = Path(scratch)
        programs = {number: pool.submit(program, number, tmp/str(number)) for number in streets}
        drivers = {number: pool.submit(program, number, tmp/f"{number}-driver", *line.driver_flags()) for number in streets}
        line.keep(package, {number: driver.result() for number, driver in drivers.items()})
        line.tell(package, {number: source.meta for number, source in streets.items()})
        folder = tmp/"garage"
        folder.mkdir()
        store = g.Store(folder, package, manifest)
        views = {car: store.put(player(car)[0]) for car in CARS}
        index = dict(version=2, board=manifest["board_id"], base_sha256=g.digest(base), cars=list(CARS),
                     tracks=list(CIRCUITS), tunes=list(g.TUNES), courses={}, views=views, profiles={},
                     titles={str(number): streets[number].street.name for number in CIRCUITS},
                     parts={car: store.put(raw) for car, raw in mixes.items()})
        for number in CIRCUITS:
            race = store.put(programs[number].result())
            layers = {name: store.put(raw) for name, raw in streets[number].scenery().items()}
            index["courses"][str(number)] = layers
            for (car, level), (header, shifts) in tunes.items():
                raw = g.encoded(g.selection(manifest, race, store.put(bodies[car]), store.put(g.tune_image(header)),
                                            store.put(g.gear_image(contract, shifts)), {**layers, "mesh.pvr": views[car]}))
                (folder/f"{car}-{number}-{level}.json").write_bytes(raw)
                index["profiles"][f"{car}-{number}-{level}.json"] = g.digest(raw)
        index["images"] = store.entries
        (folder/"index.json").write_bytes(g.encoded(index))
        folder.rename(package/"garage")
        for number, name in courses.STOCK.items():
            assets = tmp/name
            assets.mkdir()
            profile = g.course_profile(assets, package, manifest, programs[number].result(), bodies[CAR],
                                       g.tune_image(tunes[CAR, 0][0]), streets[number].scenery())
            (assets/"course.json").write_bytes(g.encoded(streets[number].meta))
            if number == ARENA and (package/"race.json").is_file():
                presses, _ = drift_course.record(package, profile, programs[number].result(), drivers[number].result(), tmp)
                build.dump(package/"drift-track.json", presses)
            assets.rename(package/name)
            (package/f"{name}.images.json").write_bytes(g.encoded(profile))
        courses.write(package, {number: (streets[number].street.name,
                                         {"race.arm": programs[number].result(), **streets[number].scenery()})
                                for number in MORE})
        (package/story.FILE).write_text(json.dumps(career(), indent=1)+"\n", encoding="utf-8")
        (package/wardrobe.FILE).write_text(json.dumps(looks())+"\n", encoding="utf-8")
        (package/points.FILE).write_text(json.dumps(style())+"\n", encoding="utf-8")
        bodywork.keep(package, g.digest(base), {car: demo_car.choices(car) for car in CARS})
        cast.keep(package, g.digest(base), *demo_cast.cars())
        skins.keep(package, g.digest(base), {car: demo_vinyls.layers(car) for car in CARS})
        stickers.keep(package, g.digest(base), demo_decals.makers(), {car: demo_decals.car(car) for car in CARS})
        soundbank.keep(package, g.digest(base), demo_sounds.banks(), demo_sounds.FAMILY)
        songbank.keep(package, g.digest(base), demo_songs.songs())
        moviebank.keep(package, g.digest(base), demo_movies.movies())
        papers.keep(package, g.digest(base), demo_papers.read(), covers.press(demo_covers.design())[0])
        if (package/"race.json").is_file():
            for name, number in zip(("sprint", "lap"), MORE):
                courses.record(package, name, number)
