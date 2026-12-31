# SPDX-License-Identifier: Apache-2.0
"""Two made-up cars whose parts can be exchanged, for the packages of demo.py.

The real cars need the owner's PC data. These are traced from a few measures instead. They have the same
eleven blocks, so the garage, the showroom and the race can be tried and tested anywhere.
"""
import numpy as np
from PIL import Image, ImageDraw

import car_art as art
from convert import require
import kits
import mesh
from presets import named
import shapes
import stickers

DARK, METAL = art.UNDER, art.CHROME
# Tail, nose, half the width, height, axles, both ends of the roof and of the windows, height of the deck.
MEASURES = dict(COUPE=(-2.2, 2.2, .9, 1.26, (1.3, -1.35), (.1, -.7), (.8, -1.35), .93),
                HATCH=(-2.15, 1.95, .87, 1.44, (1.2, -1.35), (.2, -1.45), (.95, -1.95), .96))
RADIUS = .32
BEND = (0, 1), (.4, .985), (.72, .9), (.9, .55), (1, 0)  # The curve of both bumpers, from the middle to the side.
# How many of each part a car has besides its own one, and the level of each. Those of the fourth level are prizes.
OFFERS = {"body": (4, 4), "front bumper": (1, 2, 3), "rear bumper": (1, 2, 3), "skirts": (1, 2), "hood": (1, 2, 4), "roof scoop": (1,),
          "spoiler": (1, 1, 2, 3, 4), "headlights": (2,), "taillights": (2,), "rims": (1, 1, 2, 3, 4), "exhaust": (1, 2)}
BRANDS = {"rims": ("", "NOVA", "NOVA", "KITE", "KITE", "NOVA")}


def patch(grid, mat, inside=(0, 0, .5)):
    """A grid of points as a smooth surface that faces away from a place inside the car."""
    grid = np.asarray(grid, float)
    n, m = grid.shape[:2]
    along, across = (np.gradient(grid, axis=axis) for axis in (0, 1))
    normals = mesh._unit(np.cross(along, across))
    outward = np.einsum("ijk,ijk->", normals, grid-np.asarray(inside))
    normals = (normals if outward > 0 else -normals).reshape(-1, 3)
    u, v = np.meshgrid(np.linspace(0, 1, n), np.linspace(0, 1, m), indexing="ij")
    uv = np.column_stack((u.ravel(), v.ravel()))
    a = np.arange(n*m).reshape(n, m)
    faces = np.concatenate([np.stack(corners, -1).reshape(-1, 3) for corners in
                            ((a[:-1, :-1], a[1:, :-1], a[1:, 1:]), (a[:-1, :-1], a[1:, 1:], a[:-1, 1:]))])
    return mesh.Surface(grid.reshape(-1, 3), faces, np.full(len(faces), mat), uv[faces], normals[faces])


def flip(surface):
    """The same on the other side of the car."""
    turn = np.array([1, -1, 1])
    return mesh.Surface(surface.xyz*turn, surface.faces, surface.mat, surface.uv, surface.normals*turn)


def join(*surfaces):
    """One surface whose pieces share the points where they touch."""
    xyz = np.concatenate([s.xyz for s in surfaces])
    starts = np.cumsum([0, *(len(s.xyz) for s in surfaces[:-1])])
    faces = np.concatenate([s.faces+start for s, start in zip(surfaces, starts)])
    _, first, index = np.unique(np.rint(xyz*4000).astype(int), axis=0, return_index=True, return_inverse=True)
    return mesh._compact(mesh.Surface(xyz[first], index.reshape(-1)[faces], *(np.concatenate([getattr(s, name) for s in surfaces])
                                                                              for name in ("mat", "uv", "normals"))))


def box(low, high, mat):
    """The five sides of a box that one can see from above."""
    (x0, y0, z0), (x1, y1, z1) = low, high
    middle = [(a+b)/2 for a, b in zip(low, high)]
    return join(*(patch(np.array(side).reshape(2, 2, 3), mat, middle) for side in (
        ((x0, y0, z0), (x0, y1, z0), (x0, y0, z1), (x0, y1, z1)), ((x1, y0, z0), (x1, y1, z0), (x1, y0, z1), (x1, y1, z1)),
        ((x0, y0, z0), (x1, y0, z0), (x0, y0, z1), (x1, y0, z1)), ((x0, y1, z0), (x1, y1, z0), (x0, y1, z1), (x1, y1, z1)),
        ((x0, y0, z1), (x1, y0, z1), (x0, y1, z1), (x1, y1, z1)))))


# The picture for all of the paint is as if somebody had unfolded the car: rows for its left side, for what looks up,
# and for its right side. Both ends of the car lie before and behind what looks up. Below them is a corner for a spoiler.
SIDE, SCALE = 512, 84             # Texels, and texels of a metre.
LEFT, TOP, RIGHT, CORNER = 6, 134, 314, 446  # The first row of each.
START, FLOOR, CEILING, WIDE = 12, .1, 1.5, 1.03  # The column of the first place, two heights, and half the width of the middle rows.


class Car:
    """The measures of a car and the surfaces that follow from them."""
    def __init__(self, name):
        self.tail, self.nose, self.b, self.h, self.axles, self.roof, self.glass, self.deck = MEASURES[name]
        self.back, self.front = self.tail+.42, self.nose-.45

    def width(self, x):
        return self.b*np.interp(x, (self.tail, self.back, -.5, .8, self.front, self.nose), (.84, .96, 1, 1, .97, .78))

    def top(self, x):
        return np.interp(x, (self.tail, self.back, self.glass[0], self.front, self.nose),
                         (self.deck-.03, self.deck, self.deck, self.deck-.1, self.deck-.24))

    def sill(self, x):
        """The lower edge of the side, with an arch over each wheel."""
        arch = [RADIUS+.02+np.sqrt(np.maximum(0, .37**2-(x-axle)**2)) for axle in self.axles]
        return max(.2, *(high if abs(x-axle) < .37 else 0 for high, axle in zip(arch, self.axles)))

    def ring(self, x, rows=slice(None), low=None, flare=0.):
        """The left half of a cut through the hull, from the sill to the middle of the deck."""
        w, top = self.width(x), self.top(x)
        base = self.sill(x) if low is None else low
        belt = top-.13
        points = [(.93*w+flare, base), (.99*w+flare/2, base+.4*(belt-base)), (w, base+.75*(belt-base)), (.97*w, belt),
                  (.8*w, top-.03), (.42*w, top), (0, top+.012)]
        return [(x, y, z) for y, z in points][rows]

    def stations(self, first, last):
        own = {first, last, *(axle+d for axle in self.axles for d in (-.37, -.31, -.18, 0, .18, .31, .37))}
        own |= set(np.linspace(first, last, max(2, round((last-first)/.4))))
        found = sorted(x for x in own if first-1e-6 <= x <= last+1e-6)
        return [x for i, x in enumerate(found) if not i or x-found[i-1] > .03]

    def between(self):
        """The part of the sill between the wheels."""
        return min(self.axles)+.37, max(self.axles)-.37

    # ------------------------------------------------- the picture of its paint

    def fold(self, end):
        """The height below which the front, or the tail if end is negative, lies on the picture as if it were unfolded."""
        return self.top(self.nose if end > 0 else self.tail)

    def dress(self, surface, spoiler=False):
        """The same surface with the places of its paint on the picture. The paint of a spoiler has a corner of its own."""
        (x, y, z), normal = np.moveaxis(surface.xyz[surface.faces], -1, 0), mesh._unit(surface.normals.mean(1))
        side, end = abs(normal[:, 1]) > .72, np.sign(normal[:, :1])
        folded = np.where(~side & (abs(normal[:, 0]) > .5), 1, 0)[:, None]*end*np.maximum(0, np.where(end > 0, self.fold(1), self.fold(-1))-z)
        row = np.where(side[:, None], np.where(normal[:, 1:2] > 0, LEFT+(z-FLOOR)*SCALE, RIGHT+(CEILING-z)*SCALE), TOP+(WIDE-y)*SCALE)
        places = np.stack((START+(x-self.tail+.75+folded)*SCALE, row), -1)
        if spoiler:
            places = np.stack((START+(y+1)*20, CORNER+24+(x-self.tail)*20), -1)
        paint = surface.mat == art.PAINT
        require(((places[paint] > 0) & (places[paint] < SIDE)).all(), "paint outside of the picture")
        return mesh.Surface(surface.xyz, surface.faces, surface.mat, np.where(paint[:, None, None], places/SIDE, surface.uv), surface.normals)

    def unfolded(self, fine=1):
        """What lies at each texel of the picture: how far along the car, how far across from its middle and which rows, or -1.
        fine is the number of samples of a texel along each axis."""
        row, column = (np.mgrid[:fine*SIDE, :fine*SIDE]+.5)/fine
        along, across, part = (column-START)/SCALE+self.tail-.75, np.zeros(row.shape), np.full(row.shape, -1)
        for i, (first, high, value) in enumerate(((LEFT, CEILING-FLOOR, WIDE+CEILING-FLOOR-(row-LEFT)/SCALE), (TOP, 2*WIDE, WIDE-(row-TOP)/SCALE),
                                                  (RIGHT, CEILING-FLOOR, -WIDE-(row-RIGHT)/SCALE))):
            here = (row > first-3) & (row < first+high*SCALE+3)
            across[here], part[here] = value[here], i
        return along, across, part

    def lines(self, wide=False):
        """The lines of the doors on the picture, with a transparency of their own, as in the PC game. A wide body has others."""
        im = Image.new("RGBA", (4*SIDE, 4*SIDE), (0, 0, 0, 0))
        pen, (a, b) = ImageDraw.Draw(im), self.between()
        a, b, belt = a+.28, b-.05, self.deck-.15
        for row in (lambda z: LEFT+(z-FLOOR)*SCALE, lambda z: RIGHT+(CEILING-z)*SCALE):
            def spot(x, z):
                return 4*(START+(x-self.tail+.75)*SCALE), 4*row(z)
            sill = .4 if wide else .28
            pen.line([spot(*p) for p in ((a, belt), (a-.06, .55), (a+.1, sill), (b-.04, sill), (b, .5), (b-.02, belt))], (12, 14, 20, 255), 6)
            pen.line([spot(a+.1, belt-.1), spot(a+.26, belt-.1)], (12, 14, 20, 255), 12)
        return np.asarray(im.resize((SIDE, SIDE), Image.BOX))

    # ------------------------------------------- the places for its stickers

    def zones(self):
        """The rectangles for stickers on the paint: for each layout of each zone their left, right, upper and lower edge, as one
        reads them. On a side these are places along the car and heights, and on the hood places across the car and along it."""
        def grid(left, right, top, bottom, columns, rows):
            wide, high, found = (right-left)/columns, (bottom-top)/rows, []
            for j in range(rows):
                for i in range(columns):
                    found.append((left+(i+.04)*wide, left+(i+.96)*wide, top+(j+.06)*high, top+(j+.94)*high))
            return found

        (a, b), axle = self.between(), min(self.axles)
        # The front is on the left of the left side.
        door, wing = (b-.15, a+.4, self.deck-.17, .48), (axle+.33, axle-.3, self.deck-.145, .73)
        turned = [(right, left, top, bottom) for left, right, top, bottom in (door, wing)]
        hood = -.55, .55, self.glass[0]+.15, self.front-.1
        return {"left door": [grid(*door, 2, 3)], "right door": [grid(*turned[0], 2, 3)], "left panel": [grid(*wing, n, 1) for n in (1, 2)],
                "right panel": [grid(*turned[1], n, 1) for n in (1, 2)], "hood": [grid(*hood, 2, n) for n in (2, 4)]}

    def flank(self, x, z):
        """How far the side is from the middle of the car at some height."""
        y, _, high = zip(*[(y, x, z) for x, y, z in self.ring(x, slice(0, 4))])
        return np.interp(z, high, y)

    def lid(self, x, y):
        """The height of the hood that the car comes with."""
        across, high = zip(*[(y, z) for _, y, z in self.ring(x, slice(3, 7))][::-1])
        return np.interp(abs(y), across, high)

    def glazing(self, end, rise, side):
        """A place on the windshield, or on the rear window if end is negative. rise goes from the deck to the roof, and side from -1 to 1."""
        (x0, z0), (x1, z1) = ((self.glass[0], self.deck-.03), (self.roof[0], self.h-.045)) if end > 0 else \
            ((self.glass[1], self.deck-.03), (self.roof[1], self.h-.045))
        bow, high = .05*np.sin(np.pi*rise)*(1-side*side)+.02, np.interp(abs(side), (0, .4/.56, 1), (.045, .035, 0))
        return x0+(x1-x0)*rise+np.sign(x0)*bow, side*(.72-.16*rise)*self.b*.92, z0+(z1-z0+high)*rise+bow

    def banner(self, end, u, v):
        """The same for a spot of the sticker on a window, which goes from 0 to 1 from left to right and from the upper edge down."""
        return self.glazing(end, .86-.17*v, .82*(2*u-1)*np.sign(end))

    def panes(self, surface, texels):
        """The places for stickers on both windows of the body, for shapes.block(). The rear one shows some texels at first."""
        spots = np.stack(np.meshgrid(np.linspace(0, 1, 13), np.linspace(0, 1, 4), indexing="ij"), -1).reshape(-1, 2)
        return [(shapes.pane(np.array([self.banner(end, u, v) for u, v in spots]), spots, surface), shown)
                for end, shown in ((1, np.zeros_like(texels)), (-1, texels))]

    # ------------------------------------------------------------- blocks

    def body(self):
        a, b = self.between()
        sides = [patch([self.ring(x, slice(0, 4)) for x in self.stations(first, last)], art.PAINT)
                 for first, last in ((self.back, a), (b, self.front))]
        sides.append(patch([self.ring(x, slice(1, 4)) for x in self.stations(a, b)], art.PAINT))
        sides.append(patch([self.ring(x, slice(3, 5)) for x in np.linspace(*self.glass, 6)], art.PAINT))
        # The tail above the rear bumper.
        trunk = patch([self.ring(x, slice(3, 7)) for x in (self.tail, self.back, (self.back+self.glass[1])/2, self.glass[1])], art.PAINT)
        corner = patch([self.ring(x, slice(0, 4), .6) for x in (self.tail, self.back)], art.PAINT)
        panel = patch([[(self.tail, y*s, z) for s in (0, .5, 1)] for _, y, z in self.ring(self.tail, slice(0, 6), .6)], art.PAINT)
        plates = [patch([[(x, y*side, z+up) for up in (0, .12)] for y in (-.26, .26)], art.PLATE, (0, 0, z))
                  for x, z, side in ((self.tail-.015, .62, 1), (self.nose+.03, .41, -1))]
        # Roof, windows and their frames.
        (front, rear), (base, end), h, b = self.roof, self.glass, self.h, self.b
        frame = [(base, .72*b, self.deck-.01), (front, .56*b, h-.045), (rear, .56*b, h-.045), (end, .72*b, self.deck-.01)]
        crown = (.56, 0), (.4, .035), (0, .045)
        roof = patch([[(x, y*b, h-.045+z) for y, z in crown] for x in np.linspace(front, rear, 4)], art.PAINT)
        side = patch([[p, (p[0], .82*b, self.deck-.04)] for p in frame], art.PAINT)
        pane = patch([[(x, .802*b, self.deck+.02), (x, .588*b, h-.09)] for x in np.linspace(front-.1, rear+.16, 4)], art.GLASS)

        def slope(lower, upper, inset, mat):
            """A window or its frame, from below the deck to the edge of the roof."""
            (x0, _, z0), (x1, _, z1) = lower, upper
            z0 -= .02
            rise = np.linspace(inset, 1-inset, 4)
            bow = .05*np.sin(np.pi*rise)
            lift = .02 if mat == art.GLASS else 0
            return patch([[(x0+(x1-x0)*t+np.sign(x0)*(k*(1-y*y)+lift), y*(.72+(.56-.72)*t)*b*(1-inset),
                            z0+(z1-z0+high)*t+k*(1-y*y)+lift) for y, high in ((side/.56, high) for side, high in crown[::-1])]
                          for t, k in zip(rise, bow)], mat)

        windows = [slope(lower, upper, inset, mat) for lower, upper in ((frame[0], frame[1]), (frame[3], frame[2]))
                   for inset, mat in ((0, art.PAINT), (.08, art.GLASS))]
        mirror = box((base-.35, .84*b, self.deck-.02), (base-.2, 1.02*b, self.deck+.11), art.PAINT)
        wells = [patch([[(axle+x, .55*b, z) for z in (.22, .74)] for x in (-.42, .42)], DARK, (axle, 0, .5)) for axle in self.axles]
        floor = patch([[(x, y*b, .23) for y in (0, .84)] for x in np.linspace(self.tail+.1, self.nose-.15, 5)], DARK, (0, 0, .8))
        half = join(*sides, trunk, panel, corner, roof, side, pane, *windows, mirror, *wells, floor)
        return join(half, flip(half), *plates)

    def bumper(self, end, style=0):
        """The front one if end is positive. It has a mouth. The other styles reach lower, and a rear one has a diffuser then."""
        x, inner = (self.nose, self.front) if end > 0 else (self.tail, self.back)
        low = .2-.03*(style > 0)-.02*(style > 1)
        high = self.top(self.nose) if end > 0 else .6
        out = .05*(style == 3)+.02*(style == 1)
        rows = [(low, .93), (low+.1, 1.), (low+.24, 1.), (high-.08, .97), (high, .9)]
        grid = [[(inner+(x+end*out-inner)*f*w, self.b*.97*s, z) for z, w in rows] for s, f in BEND]
        parts = [patch(grid, art.PAINT)]
        if end > 0:
            parts.append(patch([[self.nosed(s, 0), self.nosed(s, 1)] for s, _ in BEND], art.PAINT))
        if style or end > 0:
            z0, z1 = (low+.05, low+.05+.07*max(style, 1)) if end > 0 else (low+.02, low+.05+.03*style)
            reach = (.48+.128*style)/(self.b*.97)
            curve = [(s, f) for s, f in BEND if s < reach]+[(reach, np.interp(reach, *zip(*BEND)))]
            parts.append(patch([[(inner+(x+end*out-inner)*f+end*.012, self.b*.97*s, z) for z in (z0, z1)] for s, f in curve], DARK))
        half = join(*parts)
        return join(half, flip(half))

    def nosed(self, s, t):
        """A place on the nose above the front bumper: s goes from the middle to the side, t up to the hood."""
        x = (self.nose-self.front)*np.interp(s, *zip(*BEND))*.9
        low, high = self.top(self.nose), self.top(self.front)-.1*np.interp(s, (.9, 1), (0, 1))
        return self.front+x*(1-t), self.b*.97*s, low+(high-low)*t

    def flared(self, xyz, style):
        """These points on a wide body. Its sides stand out, most of all over the wheels."""
        x, y, z = np.moveaxis(np.asarray(xyz, float), -1, 0)
        near = np.max([np.cos(np.pi/2*np.clip((x-axle)/.62, -1, 1))**2 for axle in self.axles], 0)
        low = np.clip((self.deck-.05-z)/.12, 0, 1)
        return np.stack((x, y*(1+low*(.02*style+(.1-.03*style)*near)), z), -1)

    def wide(self, style):
        """A body with both bumpers and the skirts in it."""
        whole = join(self.body(), self.bumper(1, 4-style), self.bumper(-1, 4-style), self.skirts(3-style, self.stations(*self.between())))
        return mesh.Surface(self.flared(whole.xyz, style), whole.faces, whole.mat, whole.uv, whole.normals)

    def further(self, style):
        """How much further out the wheels in front and at the rear stand under a wide body."""
        return tuple(self.flared((axle, .94*self.b, RADIUS), style)[1]-.94*self.b for axle in self.axles)

    def pipes(self, style=0):
        """Where the rear bumper of a style has its exhausts."""
        z = .235-.02*(style > 1)
        places = [(self.tail-.03, side*.5*self.b, z) for side in ((1, -1) if style in (0, 2) else (1,))]
        return places if style < 3 else [(self.tail-.08, 0., z+.03)]

    def skirts(self, style=0, along=None):
        """Both of them, with a cut at some places along the car."""
        a, b = self.between()
        out, low, grid = .035*style, .2-.03*style, []
        for x in np.linspace(a, b, 6) if along is None else along:
            (_, y, z), (_, wide, _) = self.ring(x, slice(0, 2), low, out*(1-.5*abs(2*(x-a)/(b-a)-1)))
            grid.append([(x, .8*self.b, low), (x, y, z), (x, wide, self.ring(x)[1][2])])
        half = patch(grid, art.PAINT)
        return join(half, flip(half))

    def hood(self, style=0):
        def bulge(x, y):
            t = (x-self.glass[0])/(self.front-self.glass[0])
            return .05*min(style, 2)*np.exp(-(y/.3)**4)*np.sin(np.pi*np.clip(t*1.1, 0, 1))
        grid = [[(x, y, z+bulge(x, y)) for x, y, z in self.ring(x, slice(3, 7))] for x in np.linspace(self.glass[0], self.front, 5)]
        half = [patch(grid, art.PAINT)]
        for back in (.35, .65)[:style-1] if style > 1 else ():
            half.append(patch([[(x, y, self.top(x)+.012+bulge(x, y)) for y in (.1, .26)] for x in (self.glass[0]+back, self.glass[0]+back+.15)], DARK))
        half = join(*half)
        return join(half, flip(half))

    def scoop(self):
        x = self.roof[0]-.12
        cowl = patch([[(x-.38*t, y*.2, self.h-.01+.085*(1-t)*(1-.35*abs(y))) for y in (-1, 0, 1)] for t in (0, .5, 1)], art.PAINT)
        mouth = patch([[(x, y*.2, z) for z in (self.h-.02, self.h-.01+.085*(1-.35*abs(y)))] for y in (-1, 0, 1)], DARK, (x-.3, 0, self.h))
        return join(cowl, mouth)

    def spoiler(self, style):
        """A lip, a wing on two posts, a higher one and two with more levels."""
        x, z = self.tail+.08, self.top(self.tail)
        span, rise = .74*self.b, (.05, .17, .26, .3, .38)[style]
        if style == 0:
            return patch([[(x+.2*t, y*span, z+rise*(1-t)) for y in (-1, -.5, 0, .5, 1)] for t in (0, .5, 1)], art.PAINT)
        wings = [box((x-.06, -span, z+high), (x+.18, span, z+high+.028), art.PAINT) for high in (rise, .7*rise, .4*rise)[:max(1, style-1)]]
        posts = [box((x+.02, side*.42-.02, z-.02), (x+.12, side*.42+.02, z+rise), DARK) for side in (1, -1)]
        ends = [box((x-.08, side*span-.012, z+rise-.05), (x+.2, side*span+.012, z+rise+.07), art.PAINT) for side in (1, -1)]
        return join(*wings, *posts, *ends)

    def lamps(self, end, style=0):
        """Two lights. The ones at the front stand a little out of the nose."""
        if end < 0:
            y, z = .42*self.b+.06*style, (.71, self.top(self.tail)-.05)
            half = patch([[(self.tail-.02, side, height) for height in z] for side in (y, .8*self.b)], art.LAMP)
        else:
            half = patch([[np.add(self.nosed(s, t), (.02, 0, .02)) for t in (.1, .65-.08*style)] for s in np.linspace(.5-.05*style, .88, 4)],
                         mesh.HEADLAMP)
        return join(half, flip(half))

    def brakes(self):
        """Where the brake lights glow."""
        return [(self.tail-.03, side*.62*self.b, .5*(.71+self.top(self.tail)-.05)) for side in (1, -1)]

    def beams(self, style=0):
        """Where the headlights shine."""
        x, y, z = np.add(self.nosed(.69-.025*style, .375-.04*style), (.03, 0, .02))
        return [(x, side*abs(y), z) for side in (1, -1)]

    def wheels(self):
        """Tyres and rims. The styles of a rim only differ in their picture."""
        turn = np.linspace(0, 2*np.pi, 13)
        found = []
        for axle in self.axles:
            def circle(r, y):
                return [(axle+r*np.cos(a), y, RADIUS+r*np.sin(a)) for a in turn]
            hub, out = (axle, .7*self.b, RADIUS), .94*self.b
            tread = patch([circle(RADIUS, out-.2), circle(RADIUS, out-.02)], art.TIRE, hub)
            wall = patch([circle(RADIUS, out-.02), circle(.7*RADIUS, out)], art.TIRE, hub)
            back = patch([circle(RADIUS, out-.2), circle(.5*RADIUS, out-.2)], art.TIRE, (axle, self.b, RADIUS))
            disc = patch([circle(.7*RADIUS, out), circle(.02, out-.03)], mesh.WHEEL_METAL, hub)
            # The picture of the rim lies flat on the disc.
            corners = disc.xyz[disc.faces]
            disc.uv[:] = .5+(corners[:, :, [0, 2]]-[axle, RADIUS])*[1, -1]*(.5/(.72*RADIUS))
            found += [tread, wall, back, disc]
        half = join(*found)
        return join(half, flip(half))

    @staticmethod
    def exhaust(style=0):
        """One pipe, around the place where a bumper has it."""
        r, turn = .045+.015*style, np.linspace(0, 2*np.pi, 9)

        def circle(radius, x):
            return [(x, radius*np.cos(a), radius*np.sin(a)) for a in turn]
        return join(patch([circle(r, .16), circle(r, -.02)], METAL, (0, 0, 0)),
                    patch([circle(r, -.02), circle(.7*r, -.015)], METAL, (.5, 0, 0)), patch([circle(.7*r, -.015), circle(.002, .02)], DARK, (.5, 0, 0)))


def pictures(rim=0, lamp=0, car=None):
    """What the materials show. Without a car the paint has no lines."""
    def blank(size, colour):
        im = Image.new("RGBA", size, colour)
        return im, ImageDraw.Draw(im)

    tyre, pen = blank((64, 32), (58, 58, 62, 255))
    for x in range(0, 64, 8):
        pen.line((x, 0, x+4, 32), (30, 30, 32, 255), 2)
    light, pen = blank((64, 32), (120, 10, 8, 255))
    for i in range(2+lamp):
        r = 11 if not lamp else 8
        pen.ellipse((64*(i+.5)/(2+lamp)-r, 16-r, 64*(i+.5)/(2+lamp)+r, 16+r), (255, 70, 50, 255), (60, 4, 4, 255))
    front, pen = blank((64, 32), (30, 34, 42, 255))
    for i in range(2+lamp):
        pen.ellipse((64*(i+.5)/(2+lamp)-9, 7, 64*(i+.5)/(2+lamp)+9, 25), (236, 240, 230, 255), (120, 128, 140, 255))
    # Behind the spokes one sees the brake.
    across = (np.indices((128, 128)).reshape(2, -1)[::-1]-63.5)/61
    brake, _, there = kits.brakes(*across)
    behind = np.where((there | (np.hypot(*across) > 1))[:, None], brake, (18, 19, 22)).reshape(128, 128, 3).astype(np.uint8)
    wheel = Image.fromarray(np.dstack((behind, np.full((128, 128), 255, np.uint8))))
    spokes(ImageDraw.Draw(wheel), rim, (190, 196, 206, 255), (200, 206, 216, 255), (120, 126, 136, 255))
    plate, pen = blank((64, 16), (232, 226, 200, 255))
    pen.rectangle((8, 4, 55, 11), (40, 50, 90, 255))
    floor, _ = blank((8, 8), (40, 42, 46, 255))
    lines = np.zeros((8, 8, 4), np.uint8) if car is None else car.lines()
    return {art.PAINT: lines, art.TIRE: np.asarray(tyre), art.LAMP: np.asarray(light), mesh.HEADLAMP: np.asarray(front),
            mesh.WHEEL_METAL: np.asarray(wheel), art.PLATE: np.asarray(plate), art.UNDER: np.asarray(floor)}


def spokes(pen, rim, edge, arm, cap):
    """Draw a rim: its edge, its arms and the cap in the middle."""
    count, thick = ((5, 12), (7, 8), (10, 5), (3, 26), (6, 14), (4, 18))[rim % 6]
    pen.ellipse((2, 2, 125, 125), None, edge, 5)
    for i in range(count):
        a = 2*np.pi*i/count
        pen.line((64, 64, 64+58*np.cos(a), 64+58*np.sin(a)), arm, thick)
    pen.ellipse((52, 52, 76, 76), cap)


def accents(rim):
    """What of a rim takes another colour, as shapes.block() wants it: red for the arms, green for the caliper behind them.
    Nobody can paint the rims that a car comes with."""
    across = (np.indices((128, 128)).reshape(2, -1)[::-1]-63.5)/61
    caliper = np.rint(255*kits.brakes(*across)[1]).reshape(128, 128).astype(np.uint8)
    picture = Image.fromarray(np.dstack((0*caliper, caliper, 0*caliper, 0*caliper+255)))
    spokes(ImageDraw.Draw(picture), rim, (0, 0, 0, 255), (255 if rim else 0, 0, 0, 255), (0, 0, 0, 255))
    picture = np.asarray(picture)

    def shown(mat, points, normals, uv):
        rgb, use = np.zeros((len(mat), 3)), mat == mesh.WHEEL_METAL
        rgb[use] = art._sample(picture, uv[use])[:, :3]
        return rgb, np.ones(len(mat), bool)
    return shown


def blocks(name, finer=None):
    """Every block of a car: for each kind the part that it comes with, then the others. An empty one is None.

    finer can give the parts more triangles, see demo_heavy.py: from a surface, its kind and whether it is a wide body it makes
    another one, and says to which of the old faces each new one belongs.
    """
    import demo_decals  # It takes the places for its stickers from here.
    car = Car(name)
    sizes = {"body": (512, 512), "hood": (128, 128), "roof scoop": (64, 64), "spoiler": (128, 128), "headlights": (128, 32),
             "taillights": (128, 32), "rims": (128, 128), "exhaust": (32, 32)}

    def styles(kind):
        return range(len(OFFERS[kind])+1)

    parts = {
        "body": [car.body(), *(car.wide(i) for i in styles("body") if i)],
        "front bumper": [car.bumper(1, i) for i in styles("front bumper")],
        "rear bumper": [car.bumper(-1, i) for i in styles("rear bumper")],
        "skirts": [car.skirts(i) for i in styles("skirts")],
        "hood": [car.hood(i) for i in styles("hood")],
        "roof scoop": [None, car.scoop()],
        "spoiler": [None, *(car.spoiler(i) for i in range(len(OFFERS["spoiler"])))],
        "headlights": [car.lamps(1, i) for i in styles("headlights")],
        "taillights": [car.lamps(-1, i) for i in styles("taillights")],
        "rims": [car.wheels()],
        "exhaust": [car.exhaust(i) for i in styles("exhaust")],
    }
    parts = {kind: [None if surface is None else car.dress(surface, kind == "spoiler") for surface in row] for kind, row in parts.items()}
    pipes = parts.pop("exhaust")  # They have no place before a bumper gives them one.
    groups = {"body": [0]}, {"body": [1, 2], **{kind: [] for kind in shapes.OWN}}
    race, turning = (shapes.visible(parts, views, groups=groups) for views in (shapes.CHASE, shapes.CHASE+shapes.ROUND))
    everywhere = [np.ones(len(pipe.faces), bool) for pipe in pipes]
    parts["rims"] *= len(styles("rims"))
    for shown in race, turning:
        shown.update(exhaust=everywhere, rims=shown["rims"]*len(styles("rims")))
    parts["exhaust"] = pipes

    def pack(kind, i, **more):
        surface, keep = parts[kind][i], turning[kind][i]
        if surface is None:
            return None
        table, surface = pictures(rim=i if kind == "rims" else 0, lamp=i if kind.endswith("lights") else 0, car=car), shapes.only(surface, keep)
        if kind == "body":
            more["panes"] = car.panes(surface, demo_decals.own(name))
            if i:
                more.update(mounts=[(*car.further(i), 0)], pipes=car.pipes(4-i))
        role = mesh._roles(surface.mat)
        if kind == "spoiler":
            role[role == shapes.PAINT] = kits.SPOILER
        if kind == "exhaust":
            role[surface.mat == METAL] = kits.TIP
        near = race[kind][i][keep]
        more.update({"rear bumper": dict(pipes=car.pipes(i)), "taillights": dict(mounts=car.brakes()), "rims": dict(accent=accents(i)),
                     "headlights": dict(mounts=car.beams(i)), "exhaust": dict(copies=2, mounts=[(0, 0, 0)])}.get(kind, {}))
        if finer:
            surface, of = finer(surface, kind, kind == "body" and i > 0)
            near, role = near[of], role[of]
        return shapes.block(surface, near, lambda *rows: mesh._surface_colour(table, *rows), role=role,
                            size=sizes.get(kind, (128, 64)), **more)[0]

    return {kind: [pack(kind, i) for i in range(len(parts[kind]))] for kind in shapes.BLOCKS}


def choices(name, finer=None):
    """The same as a list for each kind, with the level, the brand and the key of every part, as bodywork.keep() takes them."""
    return [[dict(raw=raw, level=(0, *OFFERS.get(kind, ()))[i], brand=BRANDS[kind][i] if kind in BRANDS else "", key=named(name, kind, i))
             for i, raw in enumerate(raws)] for kind, raws in blocks(name, finer).items()]
