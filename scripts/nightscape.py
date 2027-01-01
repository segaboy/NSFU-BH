# SPDX-License-Identifier: Apache-2.0
"""Offline, track-specific PVR2 distant city and sky texture."""
from array import array
from random import Random
import sys

from PIL import Image, ImageChops, ImageFilter, ImageOps

if __package__:
    from .convert import COURSES, require, source, textures
    from .textures import TextureIndex
else:
    from convert import COURSES, require, source, textures
    from textures import TextureIndex


_WIDTH = 1024
_HORIZON = 212
_HEIGHT = 248
_GROUND = 216  # As in motion.h.


def _grade(image, gains, lift=(0, 0, 0)):
    return image.point([max(0, min(255, int(x * gain + bias)))
                        for gain, bias in zip(gains, lift) for x in range(256)])


def _sky(index):
    # Use the sky band's own cloud shapes and horizon. The cap belongs to the
    # area above the fixed chase camera's field of view.
    band = index.require("SKY_OVERCASTA").convert("RGB")
    sky = Image.new("RGB", (_WIDTH, _HEIGHT))
    sky.paste(band.resize((_WIDTH, _HORIZON + 3), Image.Resampling.BICUBIC))
    # Its lower edge goes on below the towers. They go down when the camera looks up a hill.
    sky.paste(sky.crop((0, _HORIZON + 2, _WIDTH, _HORIZON + 3)).resize((_WIDTH, _HEIGHT - _HORIZON - 3)), (0, _HORIZON + 3))
    if index.lookup("SKY_MOON_A") is None:
        # The overcast material has a strong green cast before night lighting.
        return _grade(sky, (.69, .76, 1.1), (-3, -4, 3))
    moon = index.require("SKY_MOON_A").convert("RGB").resize((42, 42), Image.Resampling.LANCZOS)
    light = Image.new("RGB", sky.size)
    light.paste(moon, (674, 34))
    light = ImageChops.add(light, light.filter(ImageFilter.GaussianBlur(20)))
    return ImageChops.add(sky, _grade(light, (.77, .83, 1.0)))


def _skyline(index, track, planes=False):
    # Recompose authentic facade materials into a cylindrical background.
    # Full-size buildings in the immediate race corridor are separate geometry.
    rng = Random(track)
    canvas = Image.new("RGB", (_WIDTH, _HEIGHT), (9, 12, 18))
    canvas.paste(_sky(index))
    sky = canvas.copy() if planes else None
    alpha = Image.new("L", canvas.size) if planes else None
    textures = {}

    def tile(name):
        if name not in textures:
            textures[name] = index.require(name).convert("RGB")
        return textures[name]

    distant = ("LOD_BLD_BG01", "LOD_BLD_BG02", "LOD_BLD_GEN01", "LOD_BLD_GEN02")
    for x in range(-18, _WIDTH, 10):
        w, h = rng.randint(11, 23), rng.randint(22, 63)
        facade = tile(rng.choice(distant)).resize((w, h), Image.Resampling.BILINEAR)
        canvas.paste(_grade(facade, (.7, .76, .81), (12, 17, 26)), (x, _HORIZON - h + 3))

        if planes:
            alpha.paste(255,(x,_HORIZON-h+3,x+w,_HEIGHT))

    beacons = Image.new("RGB", canvas.size)
    beacon = tile("ARC_TOWERHAZERDLIGHTS").resize((9, 9), Image.Resampling.LANCZOS)
    antenna = index.require("ARC_ANTENNA")
    glass = ("ARC_HTECHC", "ARC_HTECHG", "ARC_HTECHH", "ARC_CTOFFICEB",
             "ARC_CTOFFICEG", "ARC_CITY_WINDOWSLIT", "ARC_OFFICEWINA")

    def tower(x, top, width, far):
        if planes:
            alpha.paste(255,(x,top,x+width,_HEIGHT))
        design = rng.choice(("A", "B", "C", "E", "G", *glass))
        cool = rng.randrange(3) == 0
        tint = (.58, .85, 1.14) if cool else (1.03, .92, .84)
        haze = (8, 12, 19) if far else (3, 6, 11)
        strength = rng.uniform(.69, 1.20) if far else rng.uniform(.92, 1.35)
        family = len(design) == 1

        def face(left, side_width, shade):
            y, row = top, 0
            while y < _HEIGHT:
                if family:
                    # The 03 or 04 textures have roof trims, 01 and 02 repeat.
                    if design in "AB":
                        part = 3 if not row else (2 if design == "A" else 1)
                    else:
                        part = 4 if not row else rng.randint(1, 3)
                    name = f"ARC_BKBUILDING{design}_{part:02d}"
                else:
                    name = design
                material = tile(name)
                height = max(10, int(width * .76 * material.height / material.width))
                fragment = material.resize((side_width, height), Image.Resampling.LANCZOS)
                if row % 2:
                    fragment = ImageOps.mirror(fragment)
                exposure = shade * strength * rng.uniform(.72, 1.05)
                canvas.paste(_grade(fragment, tuple(c * exposure for c in tint), haze), (left, y))
                y += height
                row += 1

        side = rng.randint(3, width // 2)
        if rng.randrange(2):
            face(x, side, .42)
            face(x + side, width - side, 1)
        else:
            face(x, width - side, 1)
            face(x + width - side, side, .42)
        if rng.randrange(3):
            penthouse = (x + width // 3, top - rng.randint(2, 6), x + 2 * width // 3, top)
            canvas.paste((13, 18, 26), penthouse)
            if planes:
                alpha.paste(255,penthouse)
            if top < 148 and rng.randrange(2):
                mast = antenna.resize((9, 18), Image.Resampling.LANCZOS)
                origin = (x + width // 2 - 5, penthouse[1] - 17)
                canvas.paste(_grade(mast.convert("RGB"), (.25, .28, .33)), origin, mast)
                if planes:
                    alpha.paste(255,(*origin,origin[0]+9,origin[1]+18),mast.getchannel("A"))
                beacons.paste(beacon, (origin[0], origin[1] - 4))
        if top <= 144 and not rng.randrange(3):
            beacons.paste(beacon, (x + width - 6, top - 4))

    # Clusters and gaps give each heading its own silhouette.
    for centre in (98, 322, 505, 793, 957):
        for i in range(rng.randint(4, 8)):
            x = centre + rng.randrange(-83, 65)
            top = rng.randint(78, 151) + abs(x - centre) // 2
            tower(x, top, rng.randrange(16, 34), True)
    x = -12
    while x < _WIDTH:
        w = rng.randint(19, 46)
        tower(x, rng.randrange(145, 196), w, False)
        x += w + rng.randint(-5, 8)

    # Diffuse the brightest windows into a small halo, then fade into the
    # ground color below the horizon to avoid a hard line under the 3D road.
    bright = canvas.point(lambda v: max(0, (v - 69) * .65))
    canvas = ImageChops.add(canvas, bright.filter(ImageFilter.GaussianBlur(2.2)))
    canvas = ImageChops.add(canvas, beacons)
    ramp = Image.new("L", (1, _HEIGHT))
    ramp.putdata([min(255, max(0, (y - 205) * 24 if planes else (y - 207) * 7)) for y in range(_HEIGHT)])
    canvas.paste((9, 12, 18), (0, 0, _WIDTH, _HEIGHT), ramp.resize(canvas.size))
    if planes:
        # Transparent pixels reveal the more slowly moving sky on PowerVR2.
        # The plane repeats itself after 256 lines, and it goes down by up to 40 of them when the camera looks up
        # a hill. So nothing is left below the ground, which the street's chip paints.
        import numpy as np
        coverage = (np.asarray(alpha)>96) | (np.asarray(beacons.convert("L"))>60)
        rgb = np.asarray(canvas,dtype=np.uint16)>>3
        bank = np.zeros((256,1024),dtype="<u2")
        coverage[_GROUND:] = False
        bank[:_HEIGHT] = np.where(coverage,0x8000|rgb[:,:,0]|(rgb[:,:,1]<<5)|(rgb[:,:,2]<<10),0)
        return _rgb565(sky),bank.tobytes()
    return canvas


def _rgb565(image):
    # A 4x4 ordered dither keeps gradual sky highlights after 565 quantization.
    matrix = (0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5)
    rgb = image.tobytes()
    out = array("H")
    for i in range(0, len(rgb), 3):
        pixel = i // 3
        bias = matrix[((pixel // _WIDTH) & 3) * 4 + (pixel & 3)]
        r = min(255, rgb[i] + (bias >> 1)) >> 3
        g = min(255, rgb[i + 1] + (bias >> 2)) >> 2
        b = min(255, rgb[i + 2] + (bias >> 1)) >> 3
        out.append((r << 11) | (g << 5) | b)
    out.extend(array("H", [0x0862]) * (_WIDTH * (480 - _HEIGHT)))
    if sys.byteorder != "little":
        out.byteswap()
    return out.tobytes()


def _open(data, course):
    """The textures and the number of a course. Both directions have the same skyline."""
    require(type(course) is int and course in COURSES, "unknown course")
    track = source(course)[0]
    return TextureIndex(data, textures(track)), track


def split_planes(data, track):
    return _skyline(*_open(data, track), True)


def panorama(data, track=1001):
    """Return 1024 x 480 little-endian RGB565 bytes for the PVR2 plane."""
    return _rgb565(_skyline(*_open(data, track)))
