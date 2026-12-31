# SPDX-License-Identifier: Apache-2.0
"""Made-up vinyls for the two cars of demo_car.py, so that the garage has some without game data.

Each is a rule for the places on the unfolded car: how far along it, how far across from its middle, and whether
that is a side or looks up. Most take colours that the player picks. A flag and a name bring their own.
"""
import functools

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import demo_car
from presets import named
import skins

FINE = 2                          # Samples of a texel along each axis.
DOOR = 1.95                       # How far across the middle of a door is. More is nearer to the road.


def wave(x, *parts):
    """A sum of waves, each with its length and its height."""
    return sum(high*np.sin(2*np.pi*x/length+i) for i, (length, high) in enumerate(parts))


def jagged(x, step, high):
    """The teeth of a saw."""
    return high*abs(2*(x/step-np.floor(x/step))-1)


def two(first, second=None, third=None):
    """The shares of three colours. The later ones lie on the first."""
    share = np.zeros((*first.shape, 3))
    cover = first.astype(float)
    share[:, :, 0] = 1
    for i, more in enumerate((second, third)):
        if more is not None:
            share[more] = np.eye(3)[i+1]
            cover = np.maximum(cover, more)
    return 255*share, cover


def tear(along, across, part, i):
    edge = .15-.5*i+wave(across, (.9, .22), (.31, .11), (.12, .05))+jagged(across, .13, .12)
    return two(along > edge, (along > edge) & (along < edge+.09+.05*np.sin(9*across)))


def tear_hood(along, across, part, i):
    edge = 1.1+.3*i+wave(across, (.5, .15), (.17, .07))
    return two((part == 1) & (along > edge) & (abs(across) < .72), (part == 1) & (abs(along-edge-.05) < .05) & (abs(across) < .72))


def stripes(along, across, part, i):
    away = abs(across)
    if i == 0:
        return two((part == 1) & (away > .08) & (away < .3), (part == 1) & (away > .33) & (away < .36))
    if i == 1:                    # Along the flanks, thinner to the back.
        low = away-DOOR
        return two((part != 1) & (low > -.13-.05*along) & (low < .02+.03*along), (part != 1) & (low > .05+.03*along) & (low < .08+.03*along))
    slope = along+.55*across
    return two((slope % 1.4 < .3) & (slope > -1.6), (slope % 1.4 > .36) & (slope % 1.4 < .42) & (slope > -1.6), (slope % 1.4 > .48) & (slope % 1.4 < .5) & (slope > -1.6))


def stripes_hood(along, across, part, i):
    here = (part == 1) & (along > .75)
    return two(here & (abs(abs(across)-.3-.1*i) < .12), here & (abs(across) < .03))


def modern(along, across, part, i):
    away = abs(across)
    arrow = along-abs(away-DOOR)*(.9+.4*i)
    here = (part != 1) & (arrow > -.9)
    return two(here & (arrow % .62 < .34) & (arrow < 1.2), here & (arrow % .62 > .4) & (arrow % .62 < .47) & (arrow < 1.2), here & (arrow > 1.2) & (arrow < 1.5))


def flames(along, across, part, i):
    low = abs(across)-DOOR
    tongue = .1+.07*i+.7*abs(wave(along+.12*np.sin(7*low), (.62, .3), (.23, .12)))*np.clip((along+1.6)/2.4, 0, 1)
    here = (part != 1) & (along > -1.6)
    return two(here & (abs(low) < tongue), here & (abs(low) < tongue*.62), here & (abs(low) < tongue*.28))


def flames_hood(along, across, part, i):
    here = (part == 1) & (along > .6)
    reach = 1.05+.55*abs(np.sin(8*across+.4*np.sin(5*along)))
    return two(here & (along > reach), here & (along > reach+.25), here & (along > reach+.5))


def lightning(along, across, part, i):
    low = abs(across)-DOOR-jagged(along, .55, .3)+.15-.08*np.sin(3*along)
    here = (part != 1) & (abs(along) < 1.9)
    wide = .04+.05*np.clip((along+1.9)/3.8, 0, 1)
    return two(here & (abs(low) < wide+.05), here & (abs(low) < wide))


def tribal(along, across, part, i):
    low = abs(across)-DOOR
    share = np.zeros(part.shape, bool)
    for k in range(4+i):          # Claws that bend to the back, each behind the one before.
        x = along+1.5-.75*k
        claw = .16*np.clip(1-abs(x)/.62, 0, 1)**.7
        share |= abs(low+.1-.5*x*x*(-1)**k+.12*(-1)**k) < claw*np.clip(.8+x, .2, 1)
    return two((part != 1) & share)


def wild(along, across, part, i):
    patch = wave(along+.3*np.sin(3*across), (.9, 1), (.37, .6))+wave(across+.2*np.sin(4*along), (.8, 1), (.43, .7))
    return two(patch > .2, patch < -.7, patch > 1.3)


def body(along, across, part, i):
    edge = DOOR-.05-.12*np.tanh(2*along)
    return two(abs(across) > edge, abs(abs(across)-edge) < .025)


def flag(along, across, part, i):
    """A chequered flag over the back of the car, in its own black and white."""
    away = np.clip((.3-along)/1.2, 0, 1)
    square = (np.floor((along+.06*np.sin(4*across))/.17)+np.floor((across+.05*np.sin(5*along))/.17)) % 2
    return np.repeat(np.where(square, 236., 18.)[:, :, None], 3, 2), away


def comet(along, across, part, i):
    """A star with a tail, on the doors or over the whole car."""
    x, y = along-(.7, 1.25)[i], abs(across)-DOOR if i == 0 else across
    here = (part != 1) if i == 0 else part == 1
    point = abs(np.arctan2(y, x)*2.5/np.pi % 1*2-1)
    star = np.hypot(x, y) < (.21+.08*i)*(.4+.6*point**1.5)
    tail = abs(y-.05*np.sin(4*x)*np.minimum(-x, 1)) < (.13+.1*i)*np.clip(1+x/(2.2+.4*i), 0, 1)
    return two(here & (star | tail & (x < 0)), here & star)


def maker(along, across, part, i):
    """The name of a shop that nobody knows, on both sides."""
    font = ImageFont.load_default(56)
    left, top, right, bottom = font.getbbox("GRIDLIGHT")
    label = Image.new("L", (right-left+8, bottom-top+8), 0)
    ImageDraw.Draw(label).text((4-left, 4-top), "GRIDLIGHT", 255, font)
    label = np.asarray(label, float)/255
    # The front is on the right of the right side and on the left of the other one.
    x, y = np.where(part == 0, .6-along, along+.7)/1.3*label.shape[1], (abs(across)-DOOR+.12)/.24*label.shape[0]
    here = (part != 1) & (x >= 0) & (x < label.shape[1]) & (y >= 0) & (y < label.shape[0])
    cover = np.where(here, label[np.clip(y, 0, len(label)-1).astype(int), np.clip(x, 0, label.shape[1]-1).astype(int)], 0)
    return np.zeros((*part.shape, 3))+[255., 196., 32.], cover


# The place of each among the groups of skins.py, its name and rule, its levels and how many colours it takes.
VINYLS = ((0, "TEAR", tear, (1, 2), 2), (1, "HOOD TEAR", tear_hood, (1,), 2), (2, "STRIPES", stripes, (1, 1, 3), 3),
          (3, "HOOD LINES", stripes_hood, (1, 2), 2), (5, "ARROWS", modern, (1, 2), 3), (7, "FLAMES", flames, (1, 3), 3),
          (8, "HOOD FLAMES", flames_hood, (2,), 3), (9, "BOLT", lightning, (2,), 2), (11, "CHEQUERS", flag, (1,), 0),
          (12, "CLAWS", tribal, (1, 3), 1), (14, "PATCHES", wild, (3,), 3), (15, "COMET", comet, (1, 1), 2), (16, "GRIDLIGHT", maker, (1,), 0),
          (17, "BODY", body, (1,), 2))


@functools.lru_cache(2)
def layers(name):
    """The lines of a car's doors with and without a wide body and all of its vinyls, as skins.keep() takes them."""
    car = demo_car.Car(name)
    along, across, part = car.unfolded(FINE)
    found = []
    for group, title, rule, levels, inks in VINYLS:
        for i, level in enumerate(levels):
            share, cover = rule(along, across, part, i)
            cover = np.where(part < 0, 0, cover)
            found.append(dict(raw=skins.pack(share, cover, inks), name=f"{title} {i+1}", group=group, level=level, key=named(name, title, i+1),
                              points=None if skins.GROUPS[group] == "UNIQUE" else 900+300*group+6000*(level-1)))  # An event has these.
    return skins.doors(car.lines()), skins.doors(car.lines(True)), found
