# SPDX-License-Identifier: Apache-2.0
"""The other cars of a race as cars of the PC game: its rivals with their own parts, paint and vinyls, and its traffic.

What such a car wears is in the player's own game data. How it is stored and put together follows Michael Malura's
re-nfsu, engine/assets/car_livery.cpp, engine/gfx/car_skin.cpp and engine/scene/car_model.cpp.
See NOTICE. Changed for NSFU-BH: a rival is a shell of about 120 triangles with one page of pictures, on which its
parts, paint, vinyls and lights are drawn once. A program measures the shell, so that any car can take part.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
import functools
import json
import os
from pathlib import Path
import struct

import numpy as np
from PIL import Image

import car_art as art
import cast
from convert import require
import fleet
from garage import digest, local
import grid
import kits
import looks
import mesh
from presets import BRANDS, HOOD_DECAL, INKS, NEON, PAINT, PLACES, RIM_PAINT, SPOILER_PAINT, TINT, VINYLS, WIDE, presets
import shapes
from textures import TextureIndex
import visuals

key = art.key
SCRIPTS = "rivals.py", "presets.py", "cast.py", "fleet.py", "grid.py"  # Besides those of kits.py.
PAGE = 256                        # A car has one square page of so many texels.
RINGS = 7                         # Cuts through a car, from its tail to its nose, that make its shape.
COLUMNS, HEIGHTS, LANES = 80, 40, 24  # Samples of the measured outline: along the car, up and across.
CHOICES = 40                      # Good corners that a slice offers before its neighbours decide.


def _drape(surface, axes, high, shape, low=(0, 0), sign=1):
    """How far a surface reaches along the third axis at samples of the plane of the first two."""
    a, b, c = axes
    flat = (surface.xyz[:, [a, b]]-low)*np.array(shape)/np.subtract(high, low)
    pixel, face, weight, _ = art._fragments(np.column_stack((flat/art.SAMPLES, np.ones(len(flat)))), surface.faces)
    y, x = np.divmod(pixel, art.WIDTH*art.SAMPLES)
    inside = (x < shape[0]) & (y < shape[1])
    reach = sign*np.einsum("ij,ij->i", surface.xyz[surface.faces[face], c], weight)
    found = np.full(shape[0]*shape[1], -np.inf)
    np.maximum.at(found, (y*shape[0]+x)[inside], reach[inside])
    return found.reshape(shape[1], shape[0])


class Outline:
    """How wide a car is at each height and how high at each distance from its middle, in slices along it."""
    def __init__(self, body, axles):
        low, high = body.xyz.min(0), body.xyz.max(0)
        self.tail, self.nose, self.height, self.half = low[0], high[0], high[2], abs(body.xyz[:, 1]).max()
        self.x = low[0]+(np.arange(COLUMNS)+.5)*(high[0]-low[0])/COLUMNS
        self.z = (np.arange(HEIGHTS)+.5)*self.height/HEIGHTS
        self.y = (np.arange(LANES)+.5)*self.half/LANES
        sides = [_drape(body, (0, 2, 1), (high[0], self.height), (COLUMNS, HEIGHTS), (low[0], 0), sign) for sign in (1, -1)]
        self.wide = np.maximum(*sides).T
        tops = [_drape(mesh.Surface(body.xyz*[1, sign, 1], body.faces, None, None, None), (0, 1, 2), (high[0], self.half),
                       (COLUMNS, LANES), (low[0], 0)) for sign in (1, -1)]
        self.high = np.maximum(*tops).T
        self._arches(axles)
        # Both ends are as wide as what is just behind them.
        near = max(1, round(.07/(self.x[1]-self.x[0])))
        for table in (self.wide, self.high):
            table[0], table[-1] = table[:near+1].max(0), table[-near-1:].max(0)
        # A grille has holes, and the middle of a nose can lie behind its sides.
        for table, bottom in ((self.wide, None), (self.high, 0)):
            for row in table:
                found = np.flatnonzero(np.isfinite(row))
                if len(found):
                    lanes = np.arange(found[0] if bottom is None else bottom, found[-1])
                    row[lanes] = np.interp(lanes, found, row[found])
        solid = self._mended()
        require(solid.any(1).all(), "a car with a gap in its side")
        bottom = self.z[solid.argmax(1)]
        self.bottom = np.array([np.median(bottom[max(0, i-3):i+4]) for i in range(COLUMNS)])
        self.top = self.high[:, :3].max(1)
        require(np.isfinite(self.top).all() and (self.top > self.bottom+.1).all(), "a car with a gap in its roof")

    def _mended(self):
        """Where each slice is as wide as a car. A slice that is not one of its own gets the shape of the next one."""
        solid = self.wide > .6*self.half
        solid[[0, -1]] = np.isfinite(self.wide[[0, -1]])
        # Many cars have a round nose. Close to an end, a slice only has to be wide for its place.
        ends = round(.3/(self.x[1]-self.x[0]))
        for i in (*range(1, ends), *range(COLUMNS-ends, COLUMNS-1)):
            most = np.where(np.isfinite(self.wide[i]), self.wide[i], 0).max()
            if not solid[i].any() and most > .3*self.half:
                solid[i] = self.wide[i] > .6*most
        top = self.high[:, :3].max(1)
        whole = solid.any(1) & (top > self.z[solid.argmax(1)]+.1)

        def take(i, other):
            self.wide[i], self.high[i], solid[i], whole[i] = self.wide[other], self.high[other], solid[other], True
        # The lip of a bumper reaches out in front of the car, and a pickup has a slit behind its cab.
        for i, inside in (*((i, i+1) for i in range(ends-1, -1, -1)), *((i, i-1) for i in range(COLUMNS-ends, COLUMNS))):
            if not whole[i] and whole[inside]:
                take(i, inside)
        for i in range(ends, COLUMNS-ends):
            if not whole[i] and whole[i-1] and whole[i+1:i+3].any():
                take(i, i-1)
        return solid

    def _arches(self, axles):
        """Close the body over the wheels, as if there were none."""
        open_ = np.zeros(COLUMNS, bool)
        for x, radius in axles:
            open_ |= abs(self.x-x) < 1.35*radius
        for k in np.flatnonzero(self.z < 2.4*max(radius for _, radius in axles)):
            row = self.wide[:, k]
            row[open_] = np.interp(self.x[open_], self.x[~open_], np.where(np.isfinite(row), row, 0)[~open_])
            row[open_ & (row < .3*self.half)] = -np.inf

    def corners(self, i):
        """The places of one slice where a corner of the car can be, from the sill to the middle of the roof."""
        side = [(self.wide[i, k], z) for k, z in enumerate(self.z) if np.isfinite(self.wide[i, k]) and z >= self.bottom[i]]
        above = [(y, self.high[i, j]) for j, y in enumerate(self.y) if np.isfinite(self.high[i, j]) and self.high[i, j] > self.bottom[i]]
        return np.array([*side[::2], *above[::-2]])

    def error(self, i, corners):
        """The area between slices and polygons with four corners each, for all of them together."""
        width, height = _reach(corners, self.z, self.y)
        wide, high = self.wide[i], self.high[i]
        low = np.asarray(self.bottom[i])[..., None]
        rows = np.where(self.z < low-1e-6, 0, abs(np.maximum(width, 0)-np.maximum(wide, 0)))
        lanes = abs(np.maximum(height, low)-np.maximum(high, low))
        return rows.sum(-1)*(self.z[1]-self.z[0])+lanes.sum(-1)*(self.y[1]-self.y[0])


def _reach(corners, z, y):
    """The half width at some heights and the height at some distances of polygons, given by their corners."""
    width, height = np.full((*corners.shape[:-2], len(z)), -np.inf), np.full((*corners.shape[:-2], len(y)), -np.inf)
    for k in range(corners.shape[-2]-1):
        (y0, z0), (y1, z1) = (np.moveaxis(corners[..., k+n, :], -1, 0)[..., None] for n in (0, 1))
        for found, at, a, b, c, d in ((width, z, z0, z1, y0, y1), (height, y, y0, y1, z0, z1)):
            run = b-a
            t = (at-a)/np.where(abs(run) < 1e-6, 1e-6, run)
            np.maximum(found, np.where((t >= 0) & (t <= 1), c+t*(d-c), -np.inf), out=found)
    return width, height


def _slices(outline):
    """Four corners for each slice that fit it and change little from one to the next."""
    rows, costs = [], []
    for i in range(COLUMNS):
        points = outline.corners(i)
        a, b = np.triu_indices(len(points), 1)
        fits = points[a, 1] <= points[b, 1]+.02
        a, b = a[fits], b[fits]
        sill = np.tile((max(points[0, 0], 0), outline.bottom[i]), (len(a), 1))
        found = np.stack((sill, points[a], points[b], np.tile((0, outline.top[i]), (len(a), 1))), 1)
        cost = outline.error(np.full(len(a), i), found)
        best = np.argsort(cost, kind="stable")[:CHOICES]
        rows.append(found[best])
        costs.append(cost[best])
    total, back = costs[0], []
    for before, now, cost in zip(rows, rows[1:], costs[1:]):
        step = total[:, None]+.12*abs(before[:, None]-now[None]).sum((2, 3))
        back.append(step.argmin(0))
        total = step.min(0)+cost
    path = [int(total.argmin())]
    for choice in back[::-1]:
        path.append(int(choice[path[-1]]))
    return np.stack([row[at] for row, at in zip(rows, path[::-1])])


def _between(outline, a, b, first, last):
    """The error of all slices between two cuts, whose corners a straight line joins."""
    i = np.arange(a, b+1)
    t = ((outline.x[i]-outline.x[a])/(outline.x[b]-outline.x[a]))[:, None, None]
    # The tail shows most, and the nose only to one who looks back.
    weight = np.interp(outline.x[i], (outline.tail, outline.nose), (1.4, .6))
    return float((outline.error(i, first+t*(last-first))*weight).sum())


def cuts(outline):
    """The cuts that describe a car best: the slices they lie in and their four corners."""
    slices = _slices(outline)
    error = np.full((COLUMNS, COLUMNS), np.inf)
    for a in range(COLUMNS):
        for b in range(a+2, COLUMNS):
            error[a, b] = _between(outline, a, b, slices[a], slices[b])
    best, back = error[0], []
    for _ in range(RINGS-2):
        ways = best[:, None]+error
        back.append(ways.argmin(0))
        best = ways.min(0)
    at = [COLUMNS-1]
    for before in back[::-1]:
        at.append(int(before[at[-1]]))
    at = [0, *at[::-1]]
    found = slices[at].copy()

    def cost(k):
        return sum(_between(outline, at[n], at[n+1], found[n], found[n+1]) for n in (k-1, k) if 0 <= n < RINGS-1)

    def sound(k):
        # No corner may lie further out than the car itself does close by.
        near = slice(max(0, at[k]-2), at[k]+3)
        high, wide = outline.top[near].max()+.01, outline.wide[near].max()+.01
        rise = np.diff(found[k, :, 1])
        return (rise[:2] > .04).all() and rise[2] > -.02 and found[k, 3, 1] <= high and .1 < found[k, :3, 0].min() and found[k, :, 0].max() <= wide

    for step in (.05, .03, .015, .03, .01):
        for k in range(RINGS):
            now = cost(k)
            for corner, axis in ((1, 0), (1, 1), (2, 0), (2, 1), (0, 0), (3, 1)):
                for change in (step, -step):
                    found[k, corner, axis] += change
                    new = cost(k) if sound(k) else np.inf
                    if new < now-1e-9:
                        now = new
                        break
                    found[k, corner, axis] -= change
    return at, found


# ------------------------------------------------------------- the shape

# The pictures of a car on its page: x, y, width and height, then the way to the right and the way down in each.
CHARTS = {"rear": ((1, 1, 156, 99), (0, -1, 0), (0, 0, -1)), "slope": ((1, 102, 156, 68), (0, -1, 0), (-.8, 0, -.6)),
          "side": ((1, 172, 254, 83), (1, 0, 0), (0, 0, -1)), "top": ((159, 1, 96, 109), (0, -1, 0), (-1, 0, 0)),
          "front": ((159, 111, 96, 48), (0, 1, 0), (.5, 0, -.866))}
SPOTS = {"dark": (160, 160), "wing": (180, 160)}  # Squares of one colour, nine texels wide.
DARK = 10, 11, 16
POINTS, FACES = 88, 145           # What a car may have at most.
LIMITS = 4.4, 1.6, 3.6            # And how far it may reach, in metres.


@dataclass
class Shell:
    """The few triangles of a car. chart names the picture or the square of each, light how bright its colour is."""
    xyz: np.ndarray
    faces: np.ndarray
    chart: list
    light: list


def _way(chart):
    """The direction from which a picture is taken."""
    _, right, down = CHARTS[chart]
    return np.cross(right, down)


def _ends(body, outline, found):
    """How far forward the first and the last cut lie at each of their corners."""
    low, high = (0, 0), (outline.half, outline.height)
    halves = [mesh.Surface(body.xyz*[1, side, 1], body.faces, None, None, None) for side in (1, -1)]
    places = []
    for sign, corners, end, most in ((-1, found[0], outline.tail, .25), (1, found[-1], outline.nose, .45)):
        reach = np.maximum(*(_drape(half, (1, 2, 0), high, (LANES, HEIGHTS), low, sign) for half in halves))
        row = []
        for y, z in corners:
            j, k = min(LANES-1, int(.85*y/outline.half*LANES)), min(HEIGHTS-1, int(z/outline.height*HEIGHTS))
            near = reach[max(0, k-2):k+2, max(0, j-1):j+2]
            near = near[np.isfinite(near)]
            back = sign*end-float(np.median(near)) if len(near) else 0.
            row.append(end-sign*min(max(back, 0), most))
        places.append(row)
    return places


def shell(body, wheels, wing=None):
    """Trace a car: rings of seven points around its body, four wheels below them and a wing above.

    body is its surface without mirrors, wheels and wing, in metres above the street. A wheel is the place of its axle
    along the car, that of its outer side across it, its radius and its width. wing has the corners of a box.
    """
    outline = Outline(body, [(x, radius) for x, _, radius, _ in wheels])
    at, found = cuts(outline)
    x = np.repeat(outline.x[at][:, None], 4, 1)
    x[0], x[-1] = _ends(body, outline, found)
    xyz, faces, chart, light = [], [], [], []

    def add(*place):
        xyz.append(place)
        return len(xyz)-1

    def tri(a, b, c, name, bright=255):
        faces.append((a, b, c))
        chart.append(name)
        light.append(bright)

    def quad(a, b, c, d, name, bright=255):
        tri(a, b, c, name, bright)
        tri(a, c, d, name, bright)

    def facing(corners, names):
        """The picture that shows a face best."""
        a, b, c, d = np.array([xyz[corner] for corner in corners])
        normal = mesh._unit(np.cross(c-a, d-b))
        normal = normal*np.where(normal @ ((a+b+c+d)/4-[(a[0]+c[0])/2, 0, .4]) < 0, -1, 1)
        normal[1] = -abs(normal[1])
        return max(names, key=lambda name: -normal @ _way(name))

    rings = []
    for row, corners in zip(x, found):
        half = [(px, y, z) for px, (y, z) in zip(row, corners)]
        rings.append([add(*place) for place in half]+[add(px, -y, z) for px, y, z in half[2::-1]])
    roof = int((found[:, 3, 1] > .95*outline.height).argmax())
    for i, (a, b) in enumerate(zip(rings, rings[1:])):
        # The headlights of a flat car lie on top of its nose.
        end = {0: ("rear",), RINGS-2: ("front",)}.get(i, ())
        above = "slope" if i < roof else "front" if i == RINGS-2 else "top"
        for j in range(6):
            corners = a[j], a[j+1], b[j+1], b[j]
            quad(*corners, facing(corners, (*end, above if j in (2, 3) else "side")))
        quad(a[0], a[6], b[6], b[0], "dark")
    for ring, name in ((rings[0], "rear"), (rings[-1], "front")):
        a, b, c, d, e, f, g = ring
        quad(a, b, f, g, name)
        quad(b, c, e, f, name)
        tri(c, d, e, name)
    for hub, side, radius, width in wheels:
        # The tread reaches down to the street from the sill. The picture of the side has the rim.
        sill = found[min(range(RINGS), key=lambda n: abs(outline.x[at[n]]-hub)), 0, 1]
        top = min(sill+.066, 1.5*radius)
        wide, narrow, inner = .92*np.sqrt(radius**2-(radius-top)**2), .4*radius, side-np.sign(side)*width
        a, b, c, d = add(hub-wide, side, top), add(hub-narrow, side, 0.), add(hub+narrow, side, 0.), add(hub+wide, side, top)
        e, f = add(hub-narrow, inner, 0.), add(hub-wide, inner, top)
        quad(a, b, c, d, "side")
        quad(a, f, e, b, "dark")
        tri(e, c, b, "dark")
    if wing is not None:
        (x0, _, _), (x1, y, z) = wing
        chord = min(max(x1-x0, .1), .3)
        deck = np.interp(x0+chord/2, outline.x, outline.top)-.05
        blade = [[add(px, side*py, pz) for px, py, pz in ((x0, y, z), (x0+chord, y, z-.04), (x0+.14*chord, y, z-.055),
                                                          (x0+.8*chord, .85*y, deck), (x0+.34*chord, .85*y, deck))] for side in (1, -1)]
        (a, b, c, d, e), (f, g, h, j, k) = blade
        quad(a, b, g, f, "wing")
        quad(a, c, h, f, "wing", 200)
        quad(c, b, d, e, "wing", 164)
        quad(h, g, j, k, "wing", 164)
        tri(a, b, c, "wing")
        tri(f, g, h, "wing")
    xyz, faces = np.array(xyz, float), np.array(faces)
    # The back of a van is flat up to its roof, so that some triangles have no area.
    kept = np.flatnonzero(mesh._cross(np.rint(xyz*100)[faces]).any(1))
    used, faces = np.unique(faces[kept], return_inverse=True)
    xyz, faces = xyz[used], faces.reshape(-1, 3)
    require(len(xyz) <= POINTS and len(faces) <= FACES and (abs(xyz) <= LIMITS).all() and xyz[:, 2].min() == 0, "a car outside of its limits")
    return Shell(xyz, faces, [chart[i] for i in kept], [light[i] for i in kept])


# ----------------------------------------------------------- the pictures

def _picture(surface, colour, name, low, high):
    """What a car shows to one side, with two samples for each texel along both ways."""
    (_, _, width, height), right, down = CHARTS[name]
    size = np.array([width, height])
    flat = np.column_stack((surface.xyz @ right, surface.xyz @ down))
    flat = ((flat-low)/(high-low)*(size-3)+1.5)*2
    turned = height > width       # The rasterizer is wider than it is high.
    if turned:
        flat, size = flat[:, ::-1], size[::-1]
    corners = flat[surface.faces]
    faces = surface.faces[((corners.max(1) >= 0) & (corners.min(1) < 2*size)).all(1)]
    which = np.flatnonzero(((corners.max(1) >= 0) & (corners.min(1) < 2*size)).all(1))
    require(len(faces), f"nothing to see from the {name}")
    pixel, face, weight, _ = art._fragments(np.column_stack((flat/art.SAMPLES, np.ones(len(flat)))), faces)
    y, x = np.divmod(pixel, art.WIDTH*art.SAMPLES)
    inside = (x < 2*size[0]) & (y < 2*size[1])
    at, face, weight = (y*2*size[0]+x)[inside], which[face[inside]], weight[inside]

    def blend(values):
        return np.einsum("ij,ijk->ik", weight, values)

    place, mat = blend(surface.xyz[surface.faces[face]]), surface.mat[face]
    near = -place @ _way(name)
    order = np.lexsort((near, at))
    picture = np.zeros((4*size[0]*size[1], 4), np.uint8)
    # From behind to the front. Where the nearest surface has a hole, the next one shows.
    left = order[np.r_[at[order][1:] != at[order][:-1], True]] if len(order) else order
    while len(left):
        rgb, opaque = colour(mat[left], place[left], mesh._unit(blend(surface.normals[face])[left]), blend(surface.uv[face])[left])
        shown = left[opaque]
        picture[at[shown], :3], picture[at[shown], 3] = rgb[opaque], 255
        holes = np.isin(at[order], at[left[~opaque]]) & ~np.isin(order, left)
        order = order[holes]
        left = order[np.r_[at[order][1:] != at[order][:-1], True]] if len(order) else order
    rgb = fleet.spread(picture.reshape(2*size[1], 2*size[0], 4))
    return rgb.transpose(1, 0, 2) if turned else rgb


def _spin(picture, low, high, wheels):
    """Rims that turn: half of what a wheel shows is the mean of all that passes at that distance from its axle."""
    height, width = picture.shape[:2]
    x, z = np.meshgrid(low[0]+(np.arange(width)-1)*(high[0]-low[0])/(width-3), -low[1]-(np.arange(height)-1)*(high[1]-low[1])/(height-3))
    for hub, side, radius, _ in wheels:
        away = np.hypot(x-hub, z-radius)/(.78*radius)
        if side > 0:
            ring, inside = np.minimum((away*8).astype(int), 7), away < 1
            for n in range(8):
                here = inside & (ring == n)
                # The body covers the upper part of some wheels, so only what shows below the axle counts.
                seen = here & (z < radius)
                if seen.any():
                    picture[here & (z < 1.6*radius)] = .55*picture[seen].mean(0)+.45*picture[here & (z < 1.6*radius)]
    return picture


def bake(surface, colour, model, wing=(90, 90, 90), wheels=()):
    """The page of a car, and where each corner of its triangles lies on it. surface has all that shows on the page."""
    page, uv = np.zeros((PAGE, PAGE, 3), np.uint8), np.zeros((len(model.faces), 3, 2))
    names = np.array(model.chart)
    for name, ((left, top, width, height), right, down) in CHARTS.items():
        mine = names == name
        if not mine.any():
            continue
        corners = model.xyz[model.faces[mine]]
        flat = np.stack((corners @ right, corners @ down), -1)
        low, high = flat.min((0, 1))-.01, flat.max((0, 1))+.01
        picture = _picture(surface, colour, name, low, high)
        page[top:top+height, left:left+width] = _spin(picture.copy(), low, high, wheels) if name == "side" else picture
        uv[mine] = (flat-low)/(high-low)*(width-3, height-3)+(left+1.5, top+1.5)
    for (name, (x, y)), rgb in zip(SPOTS.items(), (DARK, wing)):
        page[y:y+9, x:x+9] = rgb
        uv[names == name] = x+4.5, y+4.5
    return page, uv/PAGE


# ------------------------------------------------------------- the block

MODE, TEXTURE = 0x2091a0ed, 0x04000000  # 256 by 256 texels. The guest adds the place of the page.


def block(model, page, uv, neon=(0, 0, 0)):
    """A car as the disc has it: its page, then what the ST018 and the PVR2 need to draw it."""
    light = np.array(model.light, np.uint32)[:, None]
    colours = np.repeat(0xff000000 | light*0x010101, 3, 1)
    r, g, b = neon
    raw = grid.listed(model.xyz, model.faces, uv, colours, MODE, TEXTURE, (r << 16 | g << 8 | b, 0), LIMITS)
    require(len(raw) <= cast.LIST_BYTES, "a car has too many triangles")
    # The board shows the street where a pixel of a car is black, so nothing on the page is.
    texels = mesh._encode(np.maximum(page, 8).reshape(-1, 3), np.ones(PAGE*PAGE, bool)).tobytes()
    return texels+raw.ljust(cast.LIST_BYTES, b"\0")


def unpack(raw):
    """The triangles of a block again: places in metres, corners, places on the page, colours and the page."""
    require(len(raw) == cast.BYTES, "a car of the wrong size")
    page, data = np.frombuffer(raw[:cast.PAGE_BYTES], "<u2").reshape(PAGE, PAGE), raw[cast.PAGE_BYTES:]
    points, count, neon, _ = struct.unpack_from("<4I", data)
    xyz, faces, at = np.zeros((points, 3)), np.full(3*count, -1), 16
    for i in range(points):
        *place, uses = struct.unpack_from("<3iI", data, at)
        xyz[i] = np.array(place)/100
        faces[list(struct.unpack_from(f"<{uses}I", data, at+16))] = i
        at += 16+4*uses
    corners = np.frombuffer(data, np.dtype([("head", "<u4", 4), ("uv", "<f4", 2), ("colour", "<u4", 2)]), 3*count, 8192)
    return dict(xyz=xyz, faces=faces.reshape(-1, 3), uv=corners["uv"].reshape(-1, 3, 2), light=(corners["colour"][:, 0] & 255).reshape(-1, 3)/255,
                page=page, neon=neon)


def picture(raw, turn=0., size=(480, 270), eye=2.4, away=7., zoom=1.):
    """Draw a block as the board does: from behind and turned by some degrees."""
    car = unpack(raw)
    width, height = size
    image, near = np.full((height*width, 3), 46, np.uint8), np.zeros(width*height)
    c, s = np.cos(np.radians(turn)), np.sin(np.radians(turn))
    x, y, z = car["xyz"].T
    depth = away+c*x+s*y
    scale = 400*zoom*width/640/depth
    screen = np.column_stack((width/2+(s*x-c*y)*scale, height*.42+(eye*.62-z)*scale, depth))
    texels = np.dstack([(car["page"] >> bit & 31)*255/31 for bit in (10, 5, 0)])
    for face, uv, light in zip(car["faces"], car["uv"], car["light"]):
        corners = screen[face]
        along, across = corners[1, :2]-corners[0, :2], corners[2, :2]-corners[0, :2]
        if abs(along[0]*across[1]-along[1]*across[0]) < 1e-6:
            continue
        px, py, weight = shapes._inside(corners[:, :2], 1e-6)
        keep = (px >= 0) & (py >= 0) & (px < width) & (py < height)
        weight = weight[keep]/corners[:, 2]
        inverse, at = weight.sum(1), py[keep]*width+px[keep]
        front = inverse >= near[at]
        at, inverse, weight = at[front], inverse[front], weight[front]/inverse[front][:, None]
        near[at] = inverse
        u, v = (weight @ uv).T*PAGE
        image[at] = texels[np.clip(v.astype(int), 0, PAGE-1), np.clip(u.astype(int), 0, PAGE-1)]*(weight @ light)[:, None]
    return image.reshape(height, width, 3)


# ------------------------------------------------- the cars of the PC game

FRONT = "FrontEnd/FrontB.lzc"
ROOF, SPOILER = 7, 11
BODY = 0, 1, 2, 5, 6, 7, 8, 9, 10, 13, 14, *range(19, 30)  # Slots with a solid that belongs to the shape.
NAME, SHAPE, REMAP, VINYL = key("NAME"), key("SHAPE"), key("REMAP"), key("TEXTURE")
FORMS = {key(name): "_"+name for name in ("SQUARE", "RECT", "WIDE")}
TRAFFIC = {key("TRAFFIC"): art.PAINT, key("TRAFFICWINDOWS"): art.GLASS}
USAGE, WEIGHT, SKINS, SKIN = 0xc54, 0xc60, 0xd9, 0xc80  # In the row of a car of the traffic.


def traffic(raw):
    """The cars of the traffic on race tracks in an unpacked GLOBALB.BUN: how often each comes, and the numbers of its skins."""
    found = {}
    for name, row in art.car_types(raw):
        (usage,), (weight,), count = struct.unpack_from("<I", row, USAGE), struct.unpack_from("<f", row, WEIGHT), row[SKINS]
        if usage == 2 and weight > 0 and 0 < count <= 8:
            found[name] = weight, list(row[SKIN:SKIN+count])
    return found


class Street(kits.Shared):
    """What all other cars of a race have in common. Files that several of them need are read once."""
    def __init__(self, data):
        super().__init__(data)
        self.of, self.vinyl = {}, {}
        for part in self.parts:
            self.of.setdefault((part.slot, part.key), []).append(part)
            if part.slot == VINYLS and kits.TEXTURE in part.more:
                self.vinyl.setdefault(part.more[kits.TEXTURE], part)
        lights = [looks.colour(part.more)*(part.more.get(key("ALPHA"), 255) & 255) for part in self.parts if part.slot == NEON and part.level]
        self.brightest = max([light.max() for light in lights], default=1.)
        self.plate = art._solids(art.source(data, "Cars/PLATES/GEOMETRY.BIN"), {"PLATE": kits.PLATE})["PLATE"]
        self.of_car = functools.lru_cache(4)(lambda car: [part for part in self.parts if part.car == car])
        self.models = functools.lru_cache(4)(lambda folder: kits.Models(data, f"Cars/{folder}/GEOMETRY.BIN"))
        self.textures = functools.lru_cache(4)(lambda folder: kits._textures(data, folder))
        self.vinyls = functools.lru_cache(1)(lambda car: TextureIndex(data, [f"Cars/{car}/VINYLS.BIN"]))

    def part(self, slot, value, car=0):
        """The part of a slot with this key: the car's own one if there are several."""
        found = self.of.get((slot, value), [None])
        return next((part for part in found if part is not None and part.car == car), found[0])

    def tint(self, part):
        """The colour of a paint in white light, and how much of it the finish shows."""
        of = self.materials.get(part.more.get(looks.MATERIAL))
        return looks.colour(part.more), np.ones(3) if of is None else np.clip(of["front"]*self.gain, 0, 1.2)


def lit(rgb, mat, points):
    """Switch the lamps of a car on: its tail lights and its headlights."""
    tail, front = (mat == art.LAMP) & (points[:, 0] < 0), mat == mesh.HEADLAMP
    rgb[tail] = rgb[tail]*[1.65, 1.01, .83]+[52, 4, 4]
    rgb[front] = rgb[front]*1.5+[74, 72, 62]


def layered(skin, layers):
    """Put vinyls onto a paint. Each has its picture, its mask and, if it can take any colours, three of them."""
    skin = np.array(skin, float)
    for picture, mask, inks in layers:
        require(picture.shape[:2] == mask.shape[:2] == skin.shape[:2], "a vinyl of another size than the paint")
        rgb = picture[:, :, :3].astype(float)
        if inks is not None:
            share = rgb/255
            rgb = np.minimum(np.where(share > 1/255, share, 0) @ inks, 255)
        cover = np.minimum(mask[:, :, 2:3]/128, 1)  # The lowest byte of a texel counts.
        skin = skin*(1-cover)+rgb*cover
    return skin


class Coat(kits.Look):
    """The materials of a car in the light of the street. skin has the colours of the paint, in the places of the car's own picture."""
    def __init__(self, street, textures, images, lights, skin, tint=None, stickers=None, pictures=None):
        super().__init__(street, textures, images, lights)
        self.skin, self.tint, self.stickers, self.pictures = skin, tint, stickers or {}, pictures or {}
        self.stuck = {}

    def _new(self, material, texture, cover):
        # The traffic has materials of its own for its paint and its windows.
        material = TRAFFIC.get(material, material)
        if texture not in self.stickers:
            return super()._new(art.GLASS if material == art.DECAL else material, texture, cover)
        number = kits.OTHER-1000-len(self.stuck)
        self.stuck[number] = self.stickers[texture]
        return number

    def picture(self, texture):
        return self.pictures[texture] if texture in self.pictures else super().picture(texture)

    def colour(self, mat, points, normals, uv):
        rgb, opaque = super().colour(mat, points, normals, uv)
        paint, glass = mat == art.PAINT, np.isin(mat, [art.GLASS, art.BORDER])
        if paint.any():
            tint = art._sample(self.skin, uv[paint])[:, :3]
            rgb[paint] = fleet.coat(self.images[art.PAINT], tint, points[paint, 2], normals[paint], uv[paint])
        shine = fleet.panes(normals[glass])
        rgb[glass] = rgb[glass]+shine if self.tint is None else (rgb[glass]*.3+shine*2.2)*self.tint
        lit(rgb, mat, points)
        for number, image in self.stuck.items():
            use = mat == number
            if use.any():
                texel = art._sample(image, uv[use])
                opaque[use] = texel[:, 3] >= 107
                rgb[use] = texel[:, :3]*(.62+.3*np.maximum(normals[use, 2:3], 0))+14
        return np.clip(rgb, 0, 255), opaque


class Pieces:
    """Solids with materials of their own as one surface."""
    def __init__(self):
        self.looks, self.materials, self.corners, self.numbers = [], [], [], []

    def add(self, points, mat, look):
        """Take the corners of some faces with their materials."""
        for material, away in ((art.BADGE, .006), (art.PLATE, .009)):  # They would lie in the paint otherwise.
            points["p"][mat == material] += points["n"][mat == material]*away
        found, index = np.unique(mat, return_inverse=True)
        self.numbers.append(index.reshape(-1)+len(self.materials))
        self.materials += found.tolist()
        self.looks += [look]*len(found)
        self.corners.append(points)

    def surface(self):
        points = np.concatenate(self.corners)
        count = points.size
        return mesh.Surface(points["p"].reshape(-1, 3).astype(float), np.arange(count).reshape(-1, 3), np.concatenate(self.numbers),
                            points["uv"].astype(float), points["n"].astype(float))

    def colour(self, mat, points, normals, uv):
        rgb, opaque = np.zeros((len(mat), 3)), np.ones(len(mat), bool)
        materials = np.array(self.materials)
        for look in dict.fromkeys(self.looks):
            use = np.array([other is look for other in self.looks])[mat]
            if use.any():
                rgb[use], opaque[use] = look.colour(materials[mat[use]], points[use], normals[use], uv[use])
        return rgb, opaque


class Ride:
    """A car with everything that its driver has chosen. Without a preset it is one of the traffic, in one of its skins."""
    def __init__(self, street, car, chosen=None, skin=1):
        self.street, self.car, self.mine, self.chosen, self.number = street, car, key(car), chosen or {}, skin
        self.tuned, self.models, self.textures = chosen is not None, street.models(car), street.textures(car)
        self.mounts = np.frombuffer(art._car_type(street.raw, car)[0], "<f4", 4*12, 0x120).reshape(4, 12)  # Hub, radius, width and tracks.
        require(np.all(abs(self.mounts[:, :3]) < 4) and np.all((self.mounts[:, 4] > .1) & (self.mounts[:, 4] < .8)), f"{car} has bad wheels")
        self.ground = float(np.mean(self.mounts[:, 2]-self.mounts[:, 4]))
        self.slots = {part.slot: part for part in street.of_car(self.mine) if part.level == part.number == 0 and part.slot < PAINT}
        for slot, value in self.chosen.items():
            part = street.part(slot, value, self.mine) if slot < PAINT else None
            if part is not None:
                self.slots[slot] = part
        # A wide body has its own bumpers, sides, skirts and places for decals.
        wide = WIDE in self.slots
        for slot in (1, 2, 5, 10, *range(22, 26)) if wide else range(26, 30):
            self.slots.pop(slot, None)
        self.wide = wide

    def pick(self, slot, of=None):
        """The part of a kind without a solid that the preset names for a slot."""
        return self.street.part(slot if of is None else of, self.chosen.get(slot, 0), self.mine)

    # ---------------------------------------------------------- its colours

    def picture(self, name):
        found = self.textures.get(name)
        return None if found is None else np.asarray(found)

    def images(self):
        """The pictures of the materials that a car of the PC game has. The traffic lacks some of them."""
        found = kits._rubber(self.textures)
        for mat, name in ((art.PAINT, self.car+("_DOORLINE_WIDEBODY" if self.wide else "_DOORLINE")), (art.TIRE, self.car+"_TIRE"),
                          (art.BADGE, self.car+"_BADGING"), (art.UNDER, "CARBOTTOM"), (art.PLATE, "LICENSE_PLATE")):
            image = self.picture(name)
            if image is not None:
                found[mat] = image
        return found

    def vinyls(self):
        """The layers of vinyl on the paint, as layered() takes them."""
        used, found = [], []
        for i in range(4):
            vinyl = self.street.vinyl.get(self.chosen.get(VINYLS+i, 0))
            if vinyl is None or vinyl in used or VINYL not in vinyl.more:
                continue
            used.append(vinyl)
            name = f"{self.car}_{self.street.text(vinyl.more[VINYL])}"
            image, mask = (self.street.vinyls(self.car).get(name+end) for end in ("", "_MASK"))
            if image is None or mask is None:
                continue
            inks = [self.pick(INKS+4*i+n, PAINT) for n in range(3)]
            inks = np.array([plain if ink is None else looks.colour(ink.more) for ink, plain in zip(inks, np.eye(3)*255)])
            found.append((np.asarray(image), np.asarray(mask), inks if vinyl.more.get(REMAP) else None))
        return found

    def skin(self):
        """The paint with its vinyls, in the places of the car's own picture."""
        if not self.tuned:
            image = self.picture(f"{self.car}_SKIN{self.number}")
            require(image is not None, f"{self.car} has no skin {self.number}")
            return image[:, :, :3].astype(float)
        paint = self.pick(PAINT)
        require(paint is not None, f"a rival's {self.car} has no paint")
        layers, (rgb, shown) = self.vinyls(), self.street.tint(paint)
        size = layers[0][0].shape[:2] if layers else (1, 1)
        return np.clip(layered(np.tile(rgb, (*size, 1)), layers)*shown, 0, 255)

    def decals(self, slot):
        """The pictures of the stickers on one of the places for them, by the textures that its solid asks for."""
        area, found = self.slots[slot], {}
        zone = slot-HOOD_DECAL if slot < 26 else slot-HOOD_DECAL-4
        form = FORMS.get(area.more.get(SHAPE))
        for n in range(PLACES if form else 0):
            brand = self.pick(BRANDS+PLACES*zone+n, BRANDS-1)
            image = None if brand is None or NAME not in brand.more else self.textures.get(kits.key_from(form, brand.more[NAME]))
            if image is not None:
                found[key(f"DUMMY_DECAL{n+1}")] = np.asarray(image)
        return found

    def tinted(self):
        """The colour of the windows, or None if they are plain."""
        part = self.pick(TINT)
        of = None if part is None else self.street.materials.get(part.more.get(looks.MATERIAL))
        return None if of is None else np.clip(of["front"]/max(of["front"].max(), 1e-3), .15, 1)

    def neon(self):
        """The colour of the light below the car. Black is none."""
        part = self.pick(NEON)
        if part is None or not part.level:
            return 0, 0, 0
        light = looks.colour(part.more)*(part.more.get(key("ALPHA"), 255) & 255)
        return tuple(np.rint(255*light/self.street.brightest).astype(int).tolist())

    # ----------------------------------------------------------- its shape

    def coat(self, skin, slot=None):
        """The materials of its parts, of one with a paint of its own, or of a place for stickers."""
        lights = {}
        for light, at, name in (art.LAMP, 14, "BRAKELIGHT"), (mesh.HEADLAMP, 13, "HEADLIGHT"):
            own = key(f"{self.car}_{name}")
            lights[light] = self.slots[at].more.get(kits.TEXTURE, own) if at in self.slots else own
        if slot == SPOILER and self.slots[slot].level and self.pick(SPOILER_PAINT, PAINT):
            rgb, shown = self.street.tint(self.pick(SPOILER_PAINT, PAINT))
            skin = np.clip(rgb*shown, 0, 255)[None, None]
        pictures = {} if self.tuned else {key(f"{self.car}_SKIN1"): self.picture(f"{self.car}_SKIN{self.number}")}
        look = Coat(self.street, self.textures, self.images(), lights, skin, self.tinted(),
                    self.decals(slot) if slot in range(HOOD_DECAL, 30) else None, pictures)
        for solid in map(self.solid, (13, 14)):
            if solid is not None:
                look.house(solid)
        return look

    def solid(self, slot):
        part = self.slots.get(slot)
        return None if part is None or part.car != self.mine else self.models.of(part)

    def wheels(self, skin):
        """The surfaces of all four wheels, and where they stand: axle, outer side, radius and width."""
        part, shared = self.slots.get(17), key("WHEELS")
        require(part is not None and part.car in (self.mine, shared), f"{self.car} has no wheels")
        folder = "WHEELS" if part.car == shared else self.car
        solid, textures, look = self.street.models(folder).of(part), self.street.textures(folder), self.coat(skin)
        require(solid is not None, f"{self.car} has no solid for its wheels")
        colour, base = self.pick(RIM_PAINT, PAINT), part.more.get(kits.TEXTURE)
        if colour is not None and part.level and base is not None:
            image, mask = (textures.get(kits.key_from(end, base)) for end in ("_WHEEL", "_WHEEL_INNER_MASK"))
            if image is not None and mask is not None and image.size == mask.size:
                share = (np.asarray(mask)[:, :, 2:3] >> 4)/15
                image = np.array(image)
                image[:, :, :3] = image[:, :, :3]*(1-share+share*looks.colour(colour.more)/255)
                look.pictures[kits.key_from("_WHEEL", base)] = image
        look.textures = textures
        solid.faces[solid.faces[:, 3] == art.WHEEL_BACK, 3] = art.TIRE
        found, places = [], []
        for mount in self.mounts:
            width, track = mount[5] or kits.WIDTH, mount[8 if self.wide else 7]
            side = 1 if track >= 0 else -1
            points, mat = kits.corners(solid, look)
            size = np.array([-side, -side*width/kits.WIDTH, 1])
            points["p"] = points["p"]*size+[mount[0], track, mount[2]]
            points["n"] = points["n"]*[-side, -side, 1]
            found.append((points, mat, look))
            places.append((float(mount[0]), float(track), float(mount[4]), float(width)))
        return found, places

    def fittings(self, solids, skin):
        """The exhausts and the plate, in the places that the body has marked for them."""
        found, rear = [], sorted(solids, key=lambda slot: slot not in (2, WIDE))
        marks = [solids[slot] for slot in rear]
        pipe, shared = self.slots.get(15), key("EXHAUST")
        if pipe is not None and pipe.car in (self.mine, shared):
            folder = "EXHAUST" if pipe.car == shared else self.car
            solid, look = self.street.models(folder).of(pipe), self.coat(skin)
            look.textures = self.street.textures(folder)
            found += [(solid, look, matrix) for matrix in kits.marked(marks, kits.PIPES) if solid is not None]
        if self.tuned:                # The traffic has no place for a plate.
            found += [(self.street.plate, self.coat(skin), matrix) for matrix in kits.marked(marks, kits.PLATES)[:1]]
        return [(*kits.corners(solid, look, art._attached(matrix), matrix[3, :3]), look) for solid, look, matrix in found]

    def mark(self, solids, looks):
        """A colour for its mark on the map: what most of its paint shows, but never darker than one can see."""
        areas, colours = [], []
        for slot, solid in solids.items():
            points, mat = kits.corners(solid, looks[slot])
            use = mat == art.PAINT
            if use.any():
                corners = points["p"][use].astype(float)
                areas.append(mesh._length(np.cross(corners[:, 1]-corners[:, 0], corners[:, 2]-corners[:, 0])))
                colours.append(art._sample(looks[slot].skin, points["uv"][use].mean(1).astype(float))[:, :3])
        require(areas, f"{self.car} has no paint")
        area, colour = np.concatenate(areas), np.concatenate(colours)
        _, like = np.unique((colour/48).astype(int), axis=0, return_inverse=True)
        most = like.reshape(-1) == np.bincount(like.reshape(-1), area).argmax()
        return bright(np.average(colour[most], axis=0, weights=area[most]))

    def block(self):
        """The car as the disc has it, and the colour of its mark."""
        skin, pieces, shape, wing, colour = self.skin(), Pieces(), [], None, (90, 90, 90)
        solids = {slot: solid for slot in (*BODY, SPOILER) for solid in [self.solid(slot)] if solid is not None}
        require(solids, f"{self.car} has no body")
        plain = self.coat(skin)
        own = {slot: self.coat(skin, slot) if slot in (SPOILER, *range(HOOD_DECAL, 30)) else plain for slot in solids}
        # A scoop would make a ridge along the whole roof, so only the pictures have it.
        roof = next((part for part in self.street.of_car(self.mine) if part.slot == ROOF and part.level == part.number == 0), None)

        def grounded(points):
            points["p"] -= np.float32([0, 0, self.ground])
            return points

        for slot, solid in solids.items():
            points, mat = kits.corners(solid, own[slot])
            if not len(mat):
                continue
            corners = grounded(points)["p"].astype(float)
            if slot == SPOILER:
                low, high, body = corners.min((0, 1)), corners.max((0, 1)), np.concatenate(shape).reshape(-1, 3)
                under = body[(body[:, 0] > low[0]) & (body[:, 0] < high[0]) & (abs(body[:, 1]) < .6*high[1]), 2]
                if len(under) and high[2] > under.max()+.09:
                    wing, colour = (low, high), behind(points, mat, own[slot])
                    continue          # A lip on the boot is a part of the body instead.
            if slot == ROOF and roof is not None and self.models.of(roof) is not None:
                corners = grounded(kits.corners(self.models.of(roof), plain)[0])["p"].astype(float)
            pieces.add(points, mat, own[slot])
            shape.append(corners)
        wheels, places = self.wheels(skin)
        for points, mat, look in self.fittings(solids, skin)+wheels:
            pieces.add(grounded(points), mat, look)
        body = np.concatenate(shape).reshape(-1, 3)
        model = shell(mesh.Surface(body, np.arange(len(body)).reshape(-1, 3), None, None, None), places, wing)
        return block(model, *bake(pieces.surface(), pieces.colour, model, colour, places), self.neon()), self.mark(solids, own)


def bright(colour):
    """The same colour, light enough for a mark on the dark map."""
    colour = np.array(colour, float)
    return np.rint(colour*235/colour.max() if colour.max() > 120 else 60+colour).astype(int).tolist()


def behind(points, mat, look):
    """The colour that something shows to a viewer behind and above it."""
    corners, middle = points["p"].astype(float), {name: points[name].mean(1).astype(float) for name in ("p", "n", "uv")}
    normal = mesh._unit(middle["n"])
    area = mesh._length(np.cross(corners[:, 1]-corners[:, 0], corners[:, 2]-corners[:, 0]))
    rgb, _ = look.colour(mat, middle["p"], normal, middle["uv"])
    return np.average(rgb, axis=0, weights=area*np.maximum(normal @ [-.6, 0, .8], 0)+1e-9)


# ----------------------------------------------------------------- package

def job(data, cache, car):
    """All cars of one model, for a process of its own: those of the rivals and those of the traffic.

    A row without a block tells why a car is left out. The menu has a hundred others for its place.
    """
    library = visuals.Library(data, cache)

    def make():
        street = Street(library.root)
        rows, blocks = [], []

        def add(row, *what, **more):
            try:
                raw, row["mark"] = Ride(street, car, *what, **more).block()
                blocks.append(raw)
            except ValueError as error:
                row["left_out"] = str(error)
            rows.append(row)

        for preset in presets(art.source(library.root, FRONT)).values():
            if preset.car == car and street.part(PAINT, preset.parts.get(PAINT, 0)) is not None:
                add(dict(car=car, name=preset.name, key=preset.key), preset.parts)
        weight, skins = traffic(street.raw).get(car, (0, []))
        for skin in skins:
            add(dict(car=car, name=f"{car} {skin}", weight=weight/len(skins)), skin=skin)
        return rows, blocks
    vinyls = [name for name in [f"Cars/{car}/VINYLS.BIN"] if (library.root/name).is_file()]
    rows, blocks = kits._kept(library, "rides-"+car, [car, "WHEELS", "EXHAUST", "PLATES"], make, [*SCRIPTS, FRONT, *vinyls])
    blocks = iter(blocks)
    return [row if "left_out" in row else dict(row, raw=next(blocks)) for row in rows]


def write(package, data, jobs=1):
    """Put the cars of all rivals and of the traffic into a v19 package. Returns their rows, also of those that it lacks."""
    root, data = Path(package).resolve(strict=True), Path(data).resolve(strict=True)
    require(not (root/cast.FOLDER).exists(), "the package has its other cars already")
    base = json.loads(local(root, "diagnostics/course.manifest.json").read_bytes())
    require(digest(local(data, visuals.STREAM).read_bytes()) == base["sha256"][visuals.STREAM],
            "select the game data that the package was built from")
    garage = json.loads(local(root, "garage/index.json").read_bytes())["cars"]
    driven = {preset.car for preset in presets(art.source(data, FRONT)).values()}
    cars = [car for car in garage if car in driven]+list(traffic(art.source(data, kits.GLOBAL)))
    with ProcessPoolExecutor(jobs) as pool:
        made = [pool.submit(job, data, root.parent/"art-cache", car) for car in cars]
        rows = [row for work in made for row in work.result()]
    made = [row for row in rows if "raw" in row]
    cast.keep(root, digest(local(root, "nsfu.images.json").read_bytes()),
              [row for row in made if "key" in row], [row for row in made if "weight" in row])
    return rows


def sheet(rows, across=4):
    """Pictures of some cars, each from behind and from its side."""
    size, tiles = (240, 150), []
    for row in rows:
        tiles.append(np.hstack([picture(row["raw"], turn, size, zoom=1.7) for turn in (-25, 90)]))
        tiles[-1][:6, :40] = row["mark"]
    tiles += [np.zeros_like(tiles[0])]*(-len(tiles) % across)
    return np.vstack([np.hstack(tiles[i:i+across]) for i in range(0, len(tiles), across)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, type=Path, help="a v19 package with a garage")
    parser.add_argument("--data", required=True, type=Path, help="the folder with the PC game's data")
    parser.add_argument("--jobs", type=int, default=min(6, os.cpu_count()), help="models to convert at the same time")
    parser.add_argument("--pictures", type=Path, help="a new folder for pictures of every car")
    args = parser.parse_args()
    cars = {}
    for row in write(args.package, args.data, args.jobs):
        if "left_out" in row:
            print(json.dumps(row))
        else:
            cars.setdefault(row["car"], []).append(row)
    for car, some in cars.items():
        found = [unpack(row["raw"]) for row in some]
        print(json.dumps(dict(car=car, cars=len(some), points=max(len(shape["xyz"]) for shape in found),
                              triangles=max(len(shape["faces"]) for shape in found))))
    if args.pictures:
        args.pictures.mkdir(parents=True)
        for car, some in cars.items():
            Image.fromarray(sheet(some)).save(args.pictures/f"{car}.png")


if __name__ == "__main__":
    main()
