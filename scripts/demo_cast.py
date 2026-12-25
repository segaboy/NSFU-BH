# SPDX-License-Identifier: Apache-2.0
"""Made-up rivals and a made-up traffic, for tests and demos without game data.

The rivals drive the cars of demo_car.py with other parts and in paints of their own. A taxi, a van and a pickup make
the traffic. rivals.py gives each of them its shell and its page, as it does with the cars of the PC game.
"""
from concurrent.futures import ProcessPoolExecutor
import functools
from types import SimpleNamespace

import numpy as np

import car_art as art
import demo_car
from demo_car import box, flip, join, patch
import fleet
import mesh
import rivals

# Name, car, style of its parts, two colours of paint, its pattern, neon light.
RIVALS = (("ANVIL", "COUPE", 3, (178, 26, 34), (16, 17, 22), "stripes", (150, 20, 255)),
          ("BIRCH", "HATCH", 1, (34, 122, 70), (232, 230, 210), "flanks", (0, 0, 0)),
          ("COMET", "COUPE", 1, (226, 176, 22), (24, 24, 30), "flames", (255, 120, 0)),
          ("DRUM", "HATCH", 3, (28, 66, 176), (240, 240, 244), "stripes", (0, 190, 255)),
          ("EMBER", "COUPE", 2, (222, 96, 20), (110, 14, 20), "flames", (255, 30, 20)),
          ("FROST", "HATCH", 2, (204, 212, 222), (30, 120, 190), "flanks", (90, 160, 255)),
          ("GRAVEL", "COUPE", 0, (92, 96, 104), (92, 96, 104), "plain", (0, 0, 0)),
          ("HAZE", "HATCH", 0, (120, 48, 150), (236, 120, 190), "check", (0, 0, 0)))
# Stations along a vehicle: place, half width, height of its sill, of its belt line and of its roof, and half width up there.
VEHICLES = {
    "TAXI": (((-2.35, .84, .34, .72, .88, .7), (-2.2, .88, .24, .78, .96, .74), (-1.45, .9, .22, .86, .98, .72), (-.95, .9, .22, .9, 1.4, .62),
              (.35, .9, .22, .88, 1.42, .62), (1.1, .9, .22, .84, .98, .72), (2.15, .86, .24, .7, .82, .7), (2.35, .78, .34, .6, .7, .66)),
             (-1.4, 1.42), .33, (.36, .84, .62, .78)),
    "VAN": (((-2.4, .9, .4, 1.1, 1.9, .84), (-2.3, .93, .34, 1.1, 1.98, .86), (1.05, .93, .34, 1.1, 1.98, .86), (1.85, .92, .34, 1.02, 1.12, .8),
             (2.35, .86, .4, .8, .92, .74)), (-1.5, 1.5), .36, (.6, .9, .8, 1.05)),
    "PICKUP": (((-2.6, .92, .55, .9, 1.02, .9), (-2.5, .94, .5, .9, 1.04, .9), (-.75, .94, .4, .9, 1.04, .9), (-.7, .94, .4, 1.04, 1.68, .74),
                (.7, .94, .4, 1.04, 1.7, .74), (1.25, .94, .4, .98, 1.12, .82), (2.4, .92, .44, .84, 1.02, .82), (2.6, .86, .52, .74, .84, .78)),
               (-1.65, 1.65), .39, (.62, .92, .72, .94))}
TRAFFIC = (("TAXI", 30, (228, 178, 20)), ("TAXI", 30, (190, 196, 204)), ("VAN", 14, (220, 222, 226)), ("VAN", 14, (60, 110, 150)),
           ("PICKUP", 12, (150, 34, 30)), ("PICKUP", 12, (70, 92, 74)))


def vehicle(name):
    """The body of one of the traffic with its windows and lamps, and what its wheels need to know."""
    stations, axles, radius, lamp = VEHICLES[name]
    pieces = []
    for (x0, w0, low0, belt0, top0, up0), (x1, w1, low1, belt1, top1, up1) in zip(stations, stations[1:]):
        cabin = top0 > belt0+.2 and top1 > belt1+.2
        slope = not cabin and max(top0-belt0, top1-belt1) > .2
        lower = patch([[(x0, w0, low0), (x0, w0, belt0)], [(x1, w1, low1), (x1, w1, belt1)]], art.PAINT)
        upper = patch([[(x0, w0, belt0), (x0, up0, top0)], [(x1, w1, belt1), (x1, up1, top1)]], art.PAINT)
        half = [lower, upper]
        if cabin:                 # A pane between two pillars, a little out of the door.
            def pane(s, t):
                x, width, belt, up, top = (a+(b-a)*s for a, b in zip((x0, w0, belt0, up0, top0), (x1, w1, belt1, up1, top1)))
                return x, width+(up-width)*t+.006, belt+(top-belt)*t
            half.append(patch([[pane(s, t) for t in (.12, .86)] for s in (.06, .94)], art.GLASS))
        pieces += [piece for part in half for piece in (part, flip(part))]
        roof = patch([[(x0, y*up0, top0) for y in (-1, 0, 1)], [(x1, y*up1, top1) for y in (-1, 0, 1)]], art.PAINT)
        pieces.append(roof)
        if slope:                 # The windscreen and the rear window.
            pieces.append(patch([[(x0+(x1-x0)*s, y*.9*(up0+(up1-up0)*s), top0+(top1-top0)*s+.008) for y in (-1, 0, 1)] for s in (.1, .9)], art.GLASS))
    for (x, width, low, belt, top, up), way in ((stations[0], -1), (stations[-1], 1)):
        pieces.append(patch([[(x, y*(width if t < 2 else up), z) for y in (-1, 0, 1)] for t, z in enumerate((low, belt, top))], art.PAINT, (0, 0, .7)))
    tail, (inner, outer, low, high) = stations[0][0]-.012, lamp
    lamps = patch([[(tail, y, z) for z in (low, high)] for y in (inner, outer)], art.LAMP)
    plate = patch([[(tail, y, z) for z in (low-.02, low+.1)] for y in (-.24, .24)], art.PLATE)
    nose, wide, low, belt = stations[-1][:4]
    beams = patch([[(nose+.012, y*wide, low+z*(belt-low)) for z in (.45, .9)] for y in (.5, .88)], mesh.HEADLAMP)
    if name == "VAN":
        pieces.append(patch([[(tail, y, z) for z in (1.25, 1.72)] for y in (-.66, .66)], art.GLASS))
    if name == "TAXI":            # The sign on its roof.
        pieces.append(box((-.35, -.18, 1.41), (-.1, .18, 1.52), art.PLATE))
    if name == "PICKUP":          # The bed behind its cabin.
        pieces.append(patch([[(x, y, 1.05) for y in (-.78, .78)] for x in (-2.42, -.8)], art.UNDER))
    frame = SimpleNamespace(axles=axles, b=max(row[1] for row in stations)/.94, radius=radius)
    return join(*pieces, lamps, flip(lamps), beams, flip(beams), plate), frame


def pattern(kind, first, second, points):
    """The colour of the paint at places on a car."""
    x, y, z = points.T
    where = dict(plain=np.zeros(len(x), bool), stripes=(abs(y) > .07) & (abs(y) < .26) & (z > .62), flanks=(z > .42) & (z < .56),
                 flames=(abs(y) > .5) & (z > .3) & (z < .52+.16*np.abs(np.sin(5*x))*np.clip(1.2+.4*x, 0, 1.6)),
                 check=(np.floor(x/.22)+np.floor(z/.16)) % 2 == 1)[kind]
    if kind == "check":
        where &= (abs(x+.1) < .66) & (z < .86)
    return np.where(where[:, None], second, first).astype(float)


def painter(images, paint):
    """What rivals.bake() asks for. paint gives the colour of places in white light."""
    def colour(mat, points, normals, uv):
        rgb, opaque = mesh._surface_colour(images, mat, points, normals, uv)
        coat, glass, metal = mat == art.PAINT, np.isin(mat, [art.GLASS, art.BORDER]), mat == mesh.WHEEL_METAL
        rgb[coat] = fleet.coat(images[art.PAINT], paint(points[coat]), points[coat, 2], normals[coat], uv[coat])
        rgb[glass] += fleet.panes(normals[glass])
        rgb[metal] = (rgb[metal]*1.37+23).clip(0, 225)*[.88, .94, 1.]
        rivals.lit(rgb, mat, points)
        return rgb.clip(0, 255), opaque
    return colour


@functools.lru_cache(16)
def _rival(name, style):
    car = demo_car.Car(name)
    low = min(style, 2)
    body = car.dress(join(car.body(), car.bumper(1, style), car.bumper(-1, style), car.skirts(low), car.hood(low)))
    spoiler = car.spoiler(style) if style else None
    wheels = [(x, side*.94*car.b, demo_car.RADIUS, .2) for x in car.axles for side in (1, -1)]
    model = rivals.shell(body, wheels, None if spoiler is None else (spoiler.xyz.min(0), spoiler.xyz.max(0)))
    return join(body, car.lamps(-1, style), car.lamps(1, style), car.wheels()), model, wheels


@functools.lru_cache(8)
def _vehicle(name):
    body, frame = vehicle(name)
    wheels = [(x, side*.94*frame.b, frame.radius, .2) for x in frame.axles for side in (1, -1)]
    turned = demo_car.Car.wheels(frame)
    turned.xyz[:, 2] *= frame.radius/demo_car.RADIUS
    return join(body, turned), rivals.shell(body, wheels), wheels


def _made(kind, number):
    if kind == "rival":
        name, car, style, first, second, how, neon = RIVALS[number]
        surface, model, wheels = _rival(car, style)
        images, row = demo_car.pictures(number % 5, style % 2, demo_car.Car(car)), dict(name=name, key=rivals.key(name), car=car)
    else:
        name, weight, first = TRAFFIC[number]
        surface, model, wheels = _vehicle(name)
        images, row = demo_car.pictures(), dict(name=name, weight=weight, car=name)
        second, how, neon = first, "plain", (0, 0, 0)
    page, uv = rivals.bake(surface, painter(images, functools.partial(pattern, how, first, second)), model, .75*np.array(second), wheels)
    return dict(row, mark=rivals.bright(first), raw=rivals.block(model, page, uv, neon))


def cars(jobs=4):
    """The rivals and the traffic, as cast.keep() takes them."""
    work = [("rival", i) for i in range(len(RIVALS))]+[("traffic", i) for i in range(len(TRAFFIC))]
    with ProcessPoolExecutor(jobs) as pool:
        made = list(pool.map(_made, *zip(*work)))
    return made[:len(RIVALS)], made[len(RIVALS):]
