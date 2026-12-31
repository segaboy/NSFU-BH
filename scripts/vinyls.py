# SPDX-License-Identifier: Apache-2.0
"""Turn the vinyls of the PC game's cars into the layers of skins.py, for the garage of the menu.

The player's own game data has a list of vinyls and two pictures of each one for every car: its colours, and how much
of the paint they cover. How both are stored follows Michael Malura's re-nfsu, engine/assets/car_livery.cpp and
engine/gfx/car_skin.cpp, and what the shop has engine/game/livery_shop.cpp. See NOTICE. Changed for NSFU-BH: a layer
keeps 15 colours or shares of colours, and a vinyl has a short name that is the same on every car.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import re

import numpy as np
from PIL import Image

import bodywork
import car_art as art
from convert import require
from garage import digest, local
import kits
import shapes
import skins
import style
from textures import TextureIndex
import visuals

key = art.key
SCRIPTS = "vinyls.py", "skins.py"  # Besides those of kits.py.
SLOT, BODY = 31, skins.GROUPS.index("BODY")
PICTURE, REMAP, INKS = key("TEXTURE"), key("REMAP"), key("NUMREMAPCOLOURS")
BODIES = 5                        # Vinyls that are made for the shape of one car.
# The keys of prizes and of vinyls for other drivers, which the original never offers.
HIDDEN = frozenset(map(key, ("SAMANTHA", "EDDIE", "JUNKMAN", "MELISSA", "DDAY", "CUSTOM11", "CUSTOM24", *(f"CUSTOM{i}" for i in range(27, 36)), "CUSTOM37")))
MARKS = np.array([(255, 0, 0, 191), (0, 255, 0, 191), (0, 0, 255, 191), (255, 0, 255, 191)])  # Places for parts with a paint of their own.
LONGEST = 13                      # Letters of a name.
PAINT, COLOURS = (150, 156, 164), ((226, 40, 32), (240, 240, 240), (250, 190, 20))  # For pictures to look at.


def named(names):
    """Short names for the small letters of the menu, and no two alike. Some differ only in what does not fit."""
    found = []
    for name in names:
        name = " ".join(re.sub("[^A-Z0-9./-]", " ", name.upper()).split()) or "VINYL"
        short, number = name[:LONGEST].strip(), 1
        while short in found:
            number += 1
            short = f"{name[:LONGEST-1-len(str(number))].strip()} {number}"
        found.append(short)
    return found


def offers(parts, car):
    """The vinyls that the original's shop has for a car, each with its name, in the order of their groups.

    The list of parts is the same for all cars, so a vinyl has one name on all of them.
    """
    mine, found = {key(f"{car}_BODY_{i+1}"): f"BODY {i+1}" for i in range(BODIES)}, []
    vinyls = [part for part in parts if part.slot == SLOT and PICTURE in part.more and part.key not in HIDDEN]
    for group in range(BODY):
        some = [part for part in vinyls if part.number == group]
        found += zip(named(part.name for part in some), some)
    return found+[(mine[part.key], part) for part in vinyls if part.number == BODY and part.key in mine]


def corner(textures):
    """The places of a skin that belong to parts with a paint of their own. The original paints them over all vinyls."""
    marks = textures.get("DUMMY_SKIN1")
    if marks is None:
        return np.zeros((1, 1), bool)
    return (np.asarray(marks)[:, :, None] == MARKS).all(3).any(2)


def fitted(mask, height, width):
    """The same places on a picture of another size."""
    return mask[np.arange(height)*mask.shape[0]//height][:, np.arange(width)*mask.shape[1]//width]


def layer(picture, mask, own, inks):
    """Pack a vinyl. Returns it with the mean distance of what it adds to a texel and leaves of the paint, from 0 to 255."""
    require(picture.shape == mask.shape, "a vinyl of another size than its mask")
    parts, cover = picture[:, :, :3], np.minimum(mask[:, :, 2]/128, 1)  # The lowest byte of a texel counts.
    cover[fitted(own, *cover.shape)] = 0
    raw = skins.pack(parts, cover, inks)
    return raw, skins.away(raw, parts, cover)


def convert_car(shared, car):
    """The lines of its doors, the ones of a wide body or None, its vinyls as skins.keep() takes them, and what they are like."""
    textures, pictures = kits._textures(shared.data, car), TextureIndex(shared.data, [f"Cars/{car}/VINYLS.BIN"])
    own, rows, off, lost = corner(textures), [], [], []
    lines, wide = (None if found is None else skins.doors(np.asarray(found)) for found in map(textures.get, (car+"_DOORLINE", car+"_DOORLINE_WIDEBODY")))
    require(lines is not None, f"nobody knows where the doors of {car} are")
    for name, part in offers(shared.parts, car):
        pair = [pictures.get(f"{car}_{shared.text(part.more[PICTURE])}{end}") for end in ("", "_MASK")]
        if None in pair:
            lost.append(name)
            continue
        inks = min(skins.INKS, part.more.get(INKS, 0) or 1) if part.more.get(REMAP) else 0
        raw, away = layer(*map(np.asarray, pair), own, inks)
        rows.append(dict(raw=raw, name=name, group=part.number, level=part.level, key=part.key))
        off.append(away)
    require(rows, f"{car} has no vinyls")
    return lines, wide, rows, dict(off=[round(float(value), 1) for value in (np.mean(off), max(off))], lost=lost)


# ----------------------------------------------------------------- package

ROW = "name", "group", "level", "key"


def job(data, cache, car):
    """One car, for a process of its own."""
    library = visuals.Library(data, cache)

    def make():
        lines, wide, rows, facts = convert_car(kits.Shared(library.root), car)
        return dict(facts=facts, wide=wide is not None, vinyls=[[row[name] for name in ROW] for row in rows]), \
            [lines, *([] if wide is None else [wide]), *(row["raw"] for row in rows)]
    rows, (lines, *layers) = kits._kept(library, "vinyls-"+car, [car], make, [*SCRIPTS, f"Cars/{car}/VINYLS.BIN"])
    wide = layers.pop(0) if rows["wide"] else None
    return lines, wide, [dict(zip(ROW, row), raw=raw) for row, raw in zip(rows["vinyls"], layers, strict=True)], rows["facts"]


def write(package, data, jobs=1):
    """Put the vinyls of all cars into a v19 package with body parts. Returns what they are like."""
    root, data = Path(package).resolve(strict=True), Path(data).resolve(strict=True)
    require(not (root/skins.FOLDER).exists(), "the package has its vinyls already")
    base = json.loads(local(root, "diagnostics/course.manifest.json").read_bytes())
    require(digest(local(data, visuals.STREAM).read_bytes()) == base["sha256"][visuals.STREAM],
            "select the game data that the package was built from")
    base = digest(local(root, "nsfu.images.json").read_bytes())
    require(bodywork.load(root, base), "a package needs the body parts of kits.py before its vinyls")
    cars = json.loads(local(root, "garage/index.json").read_bytes())["cars"]
    with ProcessPoolExecutor(jobs) as pool:
        made = [pool.submit(job, data, root.parent/"art-cache", car) for car in cars]
        found = {car: work.result() for car, work in zip(cars, made)}
    prizes = style.thresholds(art.source(data, kits.GLOBAL))
    skins.keep(root, base, {car: (lines, wide, [dict(row, level=min(row["level"], 3), points=style.unlocked(prizes, car, row["group"], row["level"], row["key"]))
                                                for row in rows]) for car, (lines, wide, rows, _) in found.items()})
    return {car: dict(vinyls=len(rows), inks=np.bincount([skins.about(row["raw"])["inks"] for row in rows], minlength=skins.INKS+1).tolist(),
                      largest=max(len(row["raw"]) for row in rows), megabytes=round(sum(len(row["raw"]) for row in rows)/1e6, 1), **facts)
            for car, (_, _, rows, facts) in found.items()}


# ---------------------------------------------------------------- pictures

def some(rows):
    """The first and the last vinyl of each group."""
    ends = {}
    for row in rows:
        ends.setdefault(row["group"], [row, row])[1] = row
    return [row for first, last in ends.values() for row in ([first] if first is last else [first, last])]


def sheet(blocks, lines, rows, across=4):
    """A car with some of its vinyls, each from the front and from behind."""
    size, blocks, tiles = (320, 180), [shapes.unpack(raw) for raw in blocks], []
    for row in some(rows):
        skin = skins.mixed(PAINT, [(row["raw"], COLOURS), (lines, COLOURS)])
        tiles.append(np.hstack([shapes.picture(blocks, turn, size, 1.4, 6., 1.8, skin=skin) for turn in (205, 40)]))
    tiles += [np.zeros_like(tiles[0])]*(-len(tiles) % across)
    return np.vstack([np.hstack(tiles[i:i+across]) for i in range(0, len(tiles), across)])


def flat(lines, rows, across=20):
    """All vinyls of a car as they lie on its skin."""
    tiles = [skins.colours(skins.mixed(PAINT, [(row["raw"], COLOURS), (lines, COLOURS)]))[2::4, 2::4] for row in rows]
    tiles += [np.zeros_like(tiles[0])]*(-len(tiles) % across)
    return np.vstack([np.hstack(tiles[i:i+across]) for i in range(0, len(tiles), across)])


def draw(folder, data, package, car):
    """Write both sheets of a car, which the cache has already."""
    lines, _, rows, _ = job(data, package.parent/"art-cache", car)
    kinds, _ = bodywork.load(package, digest((package/"nsfu.images.json").read_bytes()))[car]
    blocks = [(package/bodywork.FOLDER/f"{parts[0]['sha256']}.bin").read_bytes() for parts in kinds if parts[0]["sha256"]]
    for name, picture in ((car, sheet(blocks, lines, rows)), (car+"-all", flat(lines, rows))):
        Image.fromarray(picture).save(Path(folder)/f"{name}.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, type=Path, help="a v19 package with a garage and body parts")
    parser.add_argument("--data", required=True, type=Path, help="the folder with the PC game's data")
    parser.add_argument("--jobs", type=int, default=min(6, os.cpu_count()), help="cars to convert at the same time")
    parser.add_argument("--pictures", type=Path, help="a new folder for pictures of every car with its vinyls")
    args = parser.parse_args()
    found = write(args.package, args.data, args.jobs)
    for car, facts in found.items():
        print(json.dumps(dict(car=car, **facts)))
    package = args.package.resolve()
    numbers = skins.numbered(skins.load(package, digest((package/"nsfu.images.json").read_bytes())))
    print(json.dumps(dict(vinyls=len(numbers), most=skins.NUMBERS, megabytes=round(sum(path.stat().st_size for path in (package/skins.FOLDER).glob("*.bin"))/1e6, 1))))
    if args.pictures:
        args.pictures.mkdir(parents=True)
        with ProcessPoolExecutor(args.jobs) as pool:
            list(pool.map(draw, *zip(*[(args.pictures, args.data, package, car) for car in found])))


if __name__ == "__main__":
    main()
