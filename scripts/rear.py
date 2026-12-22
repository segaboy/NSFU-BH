# SPDX-License-Identifier: Apache-2.0
"""Build a private direct-color skyline and asphalt strip for the 32X mirror."""
from pathlib import Path
import tempfile

import numpy as np
from PIL import Image, ImageOps

if __package__:
    from .convert import COURSES, require, source
    from .nightscape import _skyline
    from .textures import TextureIndex
else:
    from convert import COURSES, require, source
    from nightscape import _skyline
    from textures import TextureIndex


def _words(rgb):
    r, g, b = np.moveaxis(np.asarray(rgb).clip(0, 255).astype(np.uint32), 2, 0) >> 3
    # Two direct-color pixels per little-endian ARM store. Reserve 0 for
    # transparent corners and preserve the VDP priority flag on the glass.
    pixels = 0x8000 | np.maximum(1, r | (g << 5) | (b << 10))
    return pixels[:, ::2] | (pixels[:, 1::2] << 16)


def _art(index, track):
    skyline = ImageOps.mirror(_skyline(index, track).crop((0, 42, 1024, 231)))
    sky = np.asarray(skyline.resize((192, 12), Image.Resampling.LANCZOS), float)
    # A small bright pass keeps distant windows visible after minification.
    peaks = np.asarray(skyline.resize((960, 180), Image.Resampling.BILINEAR), float)
    lights = peaks.reshape(12, 15, 192, 5, 3).max(axis=(1, 3))
    sky += np.maximum(lights - 98, 0) * .26
    pavement = index.require("RDP_ROADSTRIP_DRIFT_MA" if track==1302 else "RDP_ROAD_AA").convert("RGB")
    road = np.asarray(pavement.resize((128, 32), Image.Resampling.LANCZOS), float)
    y, x = np.indices(road.shape[:2])
    road = road * [.63, .67, .8] + [1, 4, 8]
    for col, tint in [(13, [55, 45, 28]), (40, [15, 19, 26]),
                      (83, [23, 24, 20]), (108, [39, 51, 72])]:
        glow = np.exp(-abs(x - col) / 4) * (.5 + .5 * np.cos(y * 1.57 + x * .4))
        road += glow[:, :, None] * tint
    return {"rear_city": _words(sky), "rear_pavement": _words(road)}


def bake(data, track, path):
    """Write rear_art.h in the guest compiler's private include directory."""
    require(type(track) is int and track in COURSES + (1201, 1302), "unknown course")
    track = source(track)[0]
    root = Path(data).resolve(strict=True)
    path = Path(path)
    require(path.suffix == ".h" and not path.is_symlink() and
            not path.resolve().is_relative_to(root), "invalid rear art destination")
    sources = ["Tracks/STREAML1RA.BUN", f"Tracks/TEX{track}TRACK.BIN"]
    if track in (1201,1302):
        sources.extend(["Tracks/STREAML1RB.BUN",f"Tracks/STREAML1RB_{track}.BUN"])
    write(_art(TextureIndex(root, sources), track), path)


def write(art, path):
    lines = ["#pragma once"]
    for name, values in art.items():
        h, w = values.shape
        lines.append(f"static const uint32_t {name}[{h}][{w}]={{")
        for row in values:
            lines.append("{" + ",".join(f"0x{int(word):08x}u" for word in row) + "},")
        lines.append("};")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        fresh = Path(tmp) / path.name
        fresh.write_text("\n".join(lines) + "\n", encoding="ascii")
        fresh.replace(path)
