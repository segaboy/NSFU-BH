# SPDX-License-Identifier: Apache-2.0
"""Draw the showroom behind the car on the garage pages.

It is an own picture, computed from a few walls and light tubes, so it needs no game data. src/room.h has the
cameras. The round plate below the car stays black, because the guest draws it, with the car's shadow and its
neon light.
"""
from pathlib import Path
import re

import numpy as np

SIZE = 640, 480
PLATE = 2.7                   # Its radius in metres.
FOCAL = 400.                  # Pixels, at the zoom 256.
FINE = 2                      # Rays per pixel along each axis.
# The room around the middle of the plate, in metres: right of it, behind it and above the floor.
LEFT, RIGHT, BACK, FRONT, TOP = -8.5, 7.5, 5.6, -9.5, 4.3
# Light tubes: two ends, colour and radius. The first ones hang below the ceiling.
WHITE, CYAN, AMBER = (1., .97, .9), (.12, .75, 1.), (1., .45, .1)
TUBES = [
    *(((x, y, 4.05), (x, y+2.6, 4.05), np.array(WHITE)*1.5, .035) for x in (-4.6, 0., 4.6) for y in (-5.2, -1.3, 2.4)),
    *(((-6.6, 5.45, z), (6.2, 5.45, z), np.array(CYAN)*.5, .018) for z in (2.02, 2.14)),
    *(((x, 5.3, .12), (x, 5.3, 1.75), np.array(AMBER)*.7, .02) for x in (-6.9, -2.35, 2.35, 6.5)),
]
COLUMNS = (-6.9, -2.35, 2.35, 6.5)  # Where the wall has pillars, and how wide they are.
PILLAR = .36


def cameras():
    """The cameras of src/room.h: the place of the plate on the screen, distance, height and focal length."""
    text = (Path(__file__).resolve().parents[1]/"src/room.h").read_text("utf-8")
    rows = re.findall(r"\{(-?\d+),(-?\d+),(\d+),(\d+),(\d+)\}", re.search(r"room_camera\[\w+\]=\{(.*?)\};", text, re.S)[1])
    return [(int(x), int(y), int(away)/1024, int(eye)/1024, FOCAL*int(zoom)/256) for x, y, away, eye, zoom in rows]


def _light(points, normal):
    """The light of all tubes on points of a surface, as an integral over each tube."""
    total = np.zeros_like(points)
    for a, b, colour, _ in TUBES:
        way, along = np.array(a)-points, np.array(b)-np.array(a)
        square, middle, length = (way*way).sum(1)+.01, way @ along, along @ along
        area = np.maximum(square*length-middle*middle, 1e-6)
        ends = [(t, np.sqrt(square+2*t*middle+t*t*length)) for t in (1, 0)]
        plain, rising = (first-last for first, last in zip(*(
            ((length*t+middle)/area/root, -(middle*t+square)/area/root) for t, root in ends)))
        total += np.maximum((way @ normal)*plain+(along @ normal)*rising, 0)[:, None]*colour*np.sqrt(length)
    return total


class Wall:
    """A flat side of the room with a map of the light on it."""
    def __init__(self, axis, at, spans, inward, texture):
        self.axis, self.at, self.texture = axis, at, texture
        self.others = [k for k in range(3) if k != axis]
        self.low = np.array([span[0] for span in spans])
        self.size = np.array([span[1]-span[0] for span in spans])
        self.cells = np.maximum((self.size*14).astype(int), 8)
        grid = np.stack(np.meshgrid(*[(np.arange(n)+.5)/n for n in self.cells], indexing="ij"), -1).reshape(-1, 2)
        points = np.empty((len(grid), 3))
        points[:, self.others], points[:, axis] = self.low+grid*self.size, at
        normal = np.zeros(3)
        normal[axis] = inward
        self.map = _light(points, normal).reshape(*self.cells, 3)

    def shade(self, points):
        flat = points[:, self.others]
        spot = np.clip((flat-self.low)/self.size*self.cells-.5, 0, self.cells-1.001)
        i, f = spot.astype(int), spot % 1
        light = sum(self.map[i[:, 0]+a, i[:, 1]+b]*((f[:, 0] if a else 1-f[:, 0])*(f[:, 1] if b else 1-f[:, 1]))[:, None]
                    for a in (0, 1) for b in (0, 1))
        return light*self.texture(flat)


def _grain(flat, seed, size):
    """Slow stains, the same in every run."""
    grid = np.random.default_rng(seed).random((64, 64))
    spot = flat/size % 64
    i, f = spot.astype(int), spot % 1
    f = f*f*(3-2*f)
    j = (i+1) % 64
    return (grid[i[:, 0], i[:, 1]]*(1-f[:, 0])*(1-f[:, 1])+grid[j[:, 0], i[:, 1]]*f[:, 0]*(1-f[:, 1]) +
            grid[i[:, 0], j[:, 1]]*(1-f[:, 0])*f[:, 1]+grid[j[:, 0], j[:, 1]]*f[:, 0]*f[:, 1])


def _floor(flat):
    stain = .5*_grain(flat, 1, 1.3)+.3*_grain(flat, 2, .4)+.2*_grain(flat, 3, .11)
    seams = np.minimum(abs((flat[:, 0]+1.75) % 3.5-1.75), abs((flat[:, 1]+1.2) % 3.5-1.75))
    return np.outer(.055+.05*stain, (.95, 1., 1.1))*np.where(seams < .012, .35, 1)[:, None]


def _back(flat):
    x, z = flat.T
    ribs = .5+.5*np.cos(z*2*np.pi/.14)
    tone = .16+.07*ribs-.02*_grain(flat, 4, .7)
    for middle in COLUMNS:
        tone = np.where(abs(x-middle) < PILLAR, .22-.05*_grain(flat, 5, .3), tone)
        tone = np.where(abs(abs(x-middle)-PILLAR) < .02, .05, tone)
    tone = np.where(z > 3.05, .17-.04*_grain(flat, 6, .5), tone)
    tone = np.where(abs(z-3.05) < .02, .04, tone)
    return np.outer(tone*np.where(z < .12, .4, 1), (.92, .98, 1.12))


def _side(flat):
    y, z = flat.T
    blocks = np.where((abs((z+.1) % .4-.2) > .192) | (abs((y+.4*(np.floor((z+.1)/.4) % 2)) % .8-.4) > .392), .6, 1)
    return np.outer((.17-.05*_grain(flat, 7, .5))*blocks*np.where(z < .9, .55, 1), (.95, 1., 1.1))


def _ceiling(flat):
    beams = abs((flat[:, 1]+.9) % 1.8-.9) < .1
    return np.outer(np.where(beams, .13, .07), (.95, 1., 1.1))


def _trace(walls, start, ways, blur=0.):
    """What rays from one point or many meet: the colour there, with the glow of the tubes that they pass.

    blur makes a ray wider with every metre, for the floor.
    """
    start = np.broadcast_to(start, ways.shape)
    near, hit = np.full(len(ways), np.inf), np.full(len(ways), -1)
    for k, wall in enumerate(walls):
        with np.errstate(divide="ignore", invalid="ignore"):
            t = (wall.at-start[:, wall.axis])/ways[:, wall.axis]
        ahead = (t > 1e-4) & (t < near)
        near[ahead], hit[ahead] = t[ahead], k
    points = start+ways*near[:, None]
    colour = np.zeros_like(ways)
    for k, wall in enumerate(walls):
        mine = hit == k
        if mine.any():
            colour[mine] = wall.shade(points[mine])
    unit = ways/np.linalg.norm(ways, axis=1)[:, None]
    far = np.linalg.norm(points-start, axis=1)
    for a, b, light, radius in TUBES:
        a, along = np.array(a), np.array(b)-np.array(a)
        # The nearest points of the ray and of the tube.
        gap = start-a
        d1, d2, d3 = unit @ along, along @ along, (gap*unit).sum(1)
        t = np.clip(((gap @ along)-d1*d3)/np.maximum(d2-d1*d1, 1e-9), 0, 1)
        s = np.clip(t*d1-d3, 0, far+.03)
        distance = np.linalg.norm(gap+unit*s[:, None]-along*t[:, None], axis=1)
        if blur:
            wide = radius+blur*s
            colour += (1.6*radius/wide*np.exp(-(distance/wide)**2))[:, None]*light
        else:
            glow = np.clip((radius*1.25-distance)/(radius*.5), 0, 1)*2.4+.0012/(distance*distance+.004)+.02*np.exp(-distance*4)
            colour += glow[:, None]*light
    return colour, points, hit


def picture(camera, walls=None):
    """The showroom as one camera sees it, 640 by 480 with eight bits per colour."""
    x, y, away, eye, focal = camera
    walls = walls or room()
    width, height = SIZE
    px, py = np.meshgrid((np.arange(width*FINE)+.5)/FINE, (np.arange(height*FINE)+.5)/FINE)
    # The lens stands level and right in front of the plate. As for the car, the picture is moved in its plane.
    start = np.array([0, -away, eye])
    ways = np.column_stack(((px.ravel()-x)/focal, np.ones(px.size), (y-py.ravel())/focal))
    colour, points, hit = _trace(walls, start, ways)
    # The floor is polished. It shows the room upside down, and a bit blurred.
    down = np.flatnonzero(hit == 0)
    unit = ways[down]/np.linalg.norm(ways[down], axis=1)[:, None]
    mirror = _trace(walls[1:], points[down], unit*[1, 1, -1], .012)[0]
    colour[down] += mirror*(.09+.7*(1-abs(unit[:, 2]))**5)[:, None]
    middle = np.hypot(*points[down, :2].T)
    colour[down] *= np.where((middle > PLATE) & (middle < PLATE+.12), .3, 1)[:, None]
    ring = np.clip(1-abs(middle-PLATE-.05)/.03, 0, 1)*.7+np.exp(-abs(middle-PLATE-.05)*5)*.05*(middle > PLATE)
    colour[down] += ring[:, None]*np.array(CYAN)
    tone = 255*(1-np.exp(-1.7*np.maximum(colour, 0)))**(1/1.7)
    tone[down[middle <= PLATE]] = 0
    return tone.reshape(height, FINE, width, FINE, 3).mean((1, 3))


def room():
    return [Wall(2, 0., ((LEFT, RIGHT), (FRONT, BACK)), 1, _floor), Wall(1, BACK, ((LEFT, RIGHT), (0, TOP)), -1, _back),
            Wall(0, LEFT, ((FRONT, BACK), (0, TOP)), 1, _side), Wall(0, RIGHT, ((FRONT, BACK), (0, TOP)), -1, _side),
            Wall(2, TOP, ((LEFT, RIGHT), (FRONT, BACK)), -1, _ceiling), Wall(1, FRONT, ((LEFT, RIGHT), (0, TOP)), 1, _side)]


def pack(rgb):
    """The picture for the display of the PowerVR2, with some noise against bands."""
    noise = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]])/16-.5
    noise = np.tile(noise, (SIZE[1]//4, SIZE[0]//4))[:, :, None]
    rgb = np.where(rgb.any(2)[:, :, None], rgb+noise*[8, 4, 8], 0)
    r, g, b = (np.clip(np.rint(rgb[:, :, k]*most/255), 0, most).astype(int) for k, most in enumerate((31, 63, 31)))
    return (r << 11 | g << 5 | b).astype("<u2").tobytes()


def pictures():
    walls = room()
    return [pack(picture(camera, walls)) for camera in cameras()]
