# SPDX-License-Identifier: Apache-2.0
"""Made-up stickers for the two cars of demo_car.py, so that the garage has some without game data."""
import functools

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import demo_car
from presets import named
import stickers

SIZES = {"SQUARE": (64, 64), "RECT": (128, 64), "WIDE": (256, 64)}
RED, AMBER, SKY = (226, 40, 32), (255, 190, 30), (60, 150, 235)
# The name of a maker, its sign and a second colour, the car that it has built and whether a career has it from the start.
MAKERS = (("GRIDLIGHT", "bolt", None, (), True), ("NOVA", "star", None, (), True), ("KITE", "kite", RED, (), False), ("LANTERN", "disc", AMBER, (), False),
          ("OAK MOTOR", "ring", None, ("COUPE",), False), ("BIRCHWORKS", "bars", SKY, ("HATCH",), False), ("SEVEN MILES", "road", None, (), False))
# What the places of each layout look like.
FORMS = {"left door": ("WIDE",), "right door": ("WIDE",), "left panel": ("WIDE", "RECT"), "right panel": ("WIDE", "RECT"), "hood": ("RECT", "WIDE")}


def sign(pen, kind, x, y, r, ink, second):
    """A small sign around a place."""
    if kind == "star":
        pen.polygon([(x+(r if i % 2 == 0 else .4*r)*np.sin(np.pi*i/5), y-(r if i % 2 == 0 else .4*r)*np.cos(np.pi*i/5)) for i in range(10)], ink)
    elif kind == "bolt":
        pen.polygon([(x+r*a, y+r*b) for a, b in ((.3, -1), (-.6, .15), (-.05, .15), (-.3, 1), (.6, -.2), (.05, -.2))], ink)
    elif kind == "kite":
        pen.polygon([(x, y-r), (x+.7*r, y-.2*r), (x, y+r), (x-.7*r, y-.2*r)], second)
        pen.line([(x, y-r), (x, y+r)], ink, max(2, int(.12*r)))
    elif kind in ("disc", "ring"):
        pen.ellipse((x-r, y-r, x+r, y+r), second if kind == "disc" else None, ink, max(2, int(.22*r)))
    elif kind == "bars":
        for i, colour in enumerate((ink, second, ink)):
            pen.rectangle((x-r, y-r+i*.72*r, x+r-.5*i*r, y-.5*r+i*.72*r), colour)
    else:
        for i in range(3):
            pen.polygon([(x-r+.7*i*r, y+r), (x-.6*r+.7*i*r, y+r), (x-.2*r+.7*i*r, y-r), (x-.6*r+.7*i*r, y-r)], ink)


def picture(name, kind, second, form, ink):
    """One sticker, drawn four times as large."""
    (width, height), colour = SIZES[form], (*ink, 255)
    second, image = (*(second or ink), 255), Image.new("RGBA", (4*width, 4*height), (*ink, 0))
    pen, font = ImageDraw.Draw(image), ImageFont.load_default(100)
    left, top, right, bottom = font.getbbox(name)
    # The sign stands before the name, or above it where there is no room beside it.
    beside, r = form == "WIDE", {"WIDE": 88, "RECT": 60, "SQUARE": 68}[form]
    room = (4*width-2*r-56, 4*height-50) if beside else (4*width-24, 4*height-2*r-44)
    scale = min(room[0]/(right-left), room[1]/(bottom-top))
    label = Image.new("L", (right-left, bottom-top), 0)
    ImageDraw.Draw(label).text((-left, -top), name, 255, font)
    label = label.resize((max(1, int((right-left)*scale)), max(1, int((bottom-top)*scale))), Image.BILINEAR)
    if beside:
        at = 2*r+36, (4*height-label.height)//2
        sign(pen, kind, r+12, 2*height, r, colour, second)
    else:
        at = (4*width-label.width)//2, 4*height-label.height-14
        sign(pen, kind, 2*width, r+12, r, colour, second)
    image.paste(colour, at, label)
    rgba = np.asarray(image, float)
    cover = rgba[:, :, 3:]/255
    small = np.dstack((rgba[:, :, :3]*cover, cover)).reshape(height, 4, width, 4, 4).mean((1, 3))
    rgb = np.where(small[:, :, 3:] > 0, small[:, :, :3]/np.maximum(small[:, :, 3:], 1e-6), ink)
    return np.rint(np.dstack((rgb, 255*small[:, :, 3:]))).astype(np.uint8)


@functools.lru_cache(1)
def makers():
    """All makers, as stickers.keep() takes them."""
    return [stickers.Maker(name, tuple({form: picture(name, kind, second, form, ink) for form in stickers.FORMS} for ink in ((244, 244, 244), (18, 18, 20))),
                           cars, offered, tuple(named(name, ink) for ink in ("white", "black"))) for name, kind, second, cars, offered in MAKERS]


def own(name):
    """The texels of the rear window that a car comes with: the name of its maker in white."""
    maker = next(maker for maker in makers() if name in maker.cars)
    return stickers.pane(stickers.panes("WIDE", [maker])[1], maker.colours[0])


def places(car):
    """The places for stickers on the skin of a car, with their forms. Those on the sides of a wide body lie a little lower."""
    along, across, part = car.unfolded(stickers.FINE)
    column = np.arange(stickers.SIDE*stickers.FINE)//stickers.FINE
    texel, found = column[:, None]*stickers.SIDE+column, {}
    for zone, layouts in car.zones().items():
        side = {"left": 0, "hood": 1, "right": 2}[zone.split()[0]]
        x, y = (across, along) if side == 1 else (along, demo_car.WIDE+demo_car.CEILING-abs(across))
        for body in range(1+len(demo_car.OFFERS["body"]) if side != 1 else 1):
            for form, (_, first), rows in zip(FORMS[zone], stickers.LAYOUTS[zone], layouts):
                for i, (left, right, top, bottom) in enumerate(rows):
                    spots = np.stack(((x-left)/(right-left), (y-top+.015*body)/(bottom-top)), -1)
                    inside = (part == side) & (spots >= 0).all(-1) & (spots <= 1).all(-1)
                    found[stickers.numbered(first+i, body)] = stickers.Place(texel[inside], spots[inside], np.full(inside.sum(), stickers.FINE**-2)), form
    return found


@functools.lru_cache(2)
def car(name):
    """The stickers of a car, as stickers.keep() takes them."""
    layouts = {zone: [[named(name, zone, size), size == "large"] for size, _ in zip(("large", "small"), stickers.LAYOUTS.get(zone, " "))]
               for zone in stickers.ZONES}
    return *stickers.fitted(places(demo_car.Car(name)), makers()), ("WIDE", "WIDE"), layouts
