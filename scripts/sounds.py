# SPDX-License-Identifier: Apache-2.0
"""Turn the recordings of the PC game into the groups of soundbank.py, for the sound chip of board v21.

The player's own game data has them in banks. How a bank stores its sounds follows Michael Malura's re-nfsu,
engine/audio/sound_bank.cpp, pt_header.cpp and ea_xa.cpp, and which of them the game plays engine/audio/game_sounds.cpp
and race_sounds.cpp. See NOTICE. Changed for NSFU-BH: the four loops of an engine play side by side instead of one alone.
For that, this listens to them and finds the speed at which each one was recorded.
"""
import argparse
from dataclasses import replace
from itertools import product
import json
from pathlib import Path
import struct

import numpy as np
from PIL import Image, ImageDraw

import car_art as art
from convert import require
from garage import digest, local
import kits
import soundbank
from soundbank import Clip
import visuals

BANK = "Sound/{}_MB.abk"
ENGINES = 2, 0, 0, 0, 0, 0, 2, 2, 1, 3, 2, 2, 3, 2, 2, 3, 1, 0, 2, 1  # The engine of each car, in the order of the game's list.
SHIFTS = "SML", "MED", "MED", "LRG"  # The gears of each level of the engine.
PLAIN, PACKED = 8, 10             # How a bank stores its samples: 16 bits, or four with EA's ADPCM, which needs no tag.
LAST, BEFORE = (0, .9375, 1.796875, 1.53125), (0, 0, -.8125, -.859375)
FRAME, WHOLE = 15, 61             # Bytes for 28 samples: packed, and as they are.


# ------------------------------------------------------------------- banks

def tags(raw, at):
    """What the header of a sound says, as numbers."""
    require(raw[at:at+2] == b"PT", "a sound without its header")
    found, at = {}, at+4
    while raw[at] != 0xff:
        tag, at = raw[at], at+1
        if tag >= 0xfc:               # Filling, or a tag without a value.
            continue
        size, at = raw[at], at+1
        if size == 0xff:
            size, at = int.from_bytes(raw[at:at+4], "big"), at+4
        require(at+size < len(raw), "the header of a sound is cut off")
        if size <= 4:
            found[tag] = int.from_bytes(raw[at:at+size], "big", signed=size < 4)
        at += size
    return found


def unpacked(raw, at, count):
    """So many samples of EA's ADPCM. Each one follows from the two before it."""
    pcm, last, before = [], 0., 0.
    while len(pcm) < count:
        head = raw[at]
        if head == 0xee:              # Samples as they are. The two that the next ones need take the place of the last two.
            last, before, *whole = struct.unpack_from(">30h", raw, at+1)
            pcm += whole[:26]+[before, last]
            at += WHOLE
            continue
        require(head >> 4 < 4 and at+FRAME <= len(raw), "a sound is damaged")
        one, two, step = LAST[head >> 4], BEFORE[head >> 4], 0. if head & 15 > 12 else 2.**(12-(head & 15))
        for pair in raw[at+1:at+FRAME]:
            for code in (pair >> 4, pair & 15):
                last, before = last*one+(code-16*(code > 7))*step+before*two, last
                pcm.append(last)
        at += FRAME
    return np.trunc(np.clip(pcm[:count], -32768, 32767))


def bank(raw, places):
    """The sounds at these places of a bank. The first place has the number one."""
    try:
        size, start, length = (struct.unpack_from("<I", raw, at)[0] for at in (0x14, 0x20, 0x24))
        require(raw[:4] == b"ABKC" and size == len(raw) and start+length <= size and raw[start:start+4] == b"BNKl", "not a sound bank")
        raw, found = raw[start:start+length], []
        require(max(places) < struct.unpack_from("<H", raw, 6)[0], "a sound bank has too few sounds")
        for place in places:
            row = 0x14+4*place
            about = tags(raw, row+struct.unpack_from("<I", raw, row)[0])
            count, at, how = about.get(0x85, 0), about[0x88], about.get(0xa0, PACKED)
            require(about.get(0x82, 1) == 1 and how in (PLAIN, PACKED) and count > 0 and at >= 0, "a sound of a kind that this cannot read")
            pcm = np.frombuffer(raw, "<i2", count, at) if how == PLAIN else unpacked(raw, at, count)
            loop = (about[0x86], about[0x87]+1) if 0x87 in about else None
            require(not loop or 0 <= loop[0] < loop[1] <= count, "a loop outside of its sound")
            found.append(Clip(pcm, about.get(0x84, 22050) & 0xffff, loop))
        return found
    except (IndexError, KeyError, struct.error) as error:
        raise ValueError("a sound bank is damaged") from error


def looped(clip):
    return replace(clip, loop=clip.loop or (0, len(clip.pcm)))


def once(clip):
    return replace(clip, loop=None)


# ------------------------------------------------------ the speed of a loop

OCTAVE = 96                       # Steps of the scale on which this compares frequencies.
LOWEST, SPAN = 10., 9*OCTAVE      # Hertz of its first step, and all of its steps.
FIRING = 22., 480.                # Hertz between which the cylinders of a car ignite.
CHOICES = 12                      # Candidates for each loop.
BETWEEN = 1/2, 1/3, 2/3, 1/4, 3/4, 1/5, 2/5, 3/5, 4/5  # Of the time from one ignition to the next.


def scale(at):
    """The frequencies of these steps."""
    return LOWEST*2**(np.asarray(at)/OCTAVE)


def outline(clip):
    """How far a loop stands out at each step of the scale against what lies around it. A tone is above zero, a gap below."""
    pcm = np.asarray(clip.pcm[slice(*clip.loop)], float)
    loud = abs(np.fft.rfft((pcm-pcm.mean())*np.hanning(len(pcm)+1)[1:]))
    loud = 20*np.log10(np.maximum(loud, loud.max()*1e-4)+1e-9)
    fine = np.interp(scale((np.arange(8*SPAN)-3.5)/8), np.arange(len(loud))*clip.rate/len(pcm), loud, right=loud.min())
    fine = fine.reshape(-1, 8).max(1)
    around = np.convolve(np.pad(fine, OCTAVE//2, "edge"), np.ones(OCTAVE+1)/(OCTAVE+1), "valid")
    return np.clip((fine-around)/10, -1.5, 2)


def repeats(clip):
    """How well each step fits as the frequency of the ignitions: the sound repeats after each of them, and nowhere between.

    This returns a function, because the last search needs smaller steps. The sound gets a flat spectrum before, so
    that it does not matter which tones the car and its exhaust amplify.
    """
    pcm = np.asarray(clip.pcm[slice(*clip.loop)], float)
    power, wide = abs(np.fft.rfft(pcm-pcm.mean()))**2, round(300*len(pcm)/clip.rate)
    total = np.cumsum(np.pad(power, (wide+1, wide), "reflect"))
    f = np.arange(len(power))*clip.rate/len(pcm)
    power *= (f > 20)/(1+(f/1200)**4)/(total[2*wide+1:]-total[:-2*wide-1]+1e-9)
    same = np.fft.irfft(power, len(pcm))
    same = same[:len(same)//2]/same[0]

    def fit(f):
        late = clip.rate/np.asarray(f)
        at = {part: [np.interp((n-part)*late, np.arange(len(same)), same) for n in range(1, 7)] for part in (0, *BETWEEN)}
        return np.mean(at[0], 0)-np.mean(np.max([at[part] for part in BETWEEN], 0), 0)
    return fit


def speeds(engine, exhaust):
    """The frequency of the ignitions in each loop, and how sure this is from 0 to 1.

    Many frequencies fit a single loop, such as the half and the double of the right one. But all loops of an engine
    show the same pattern of tones at different heights, and those at the same place of both banks have the same speed.
    """
    loops = [*engine, *exhaust]
    lines, tests = np.array(list(map(outline, loops))), list(map(repeats, loops))
    fits = 2*np.array([test(scale(np.arange(SPAN))) for test in tests])
    first, last = (round(OCTAVE*np.log2(f/LOWEST)) for f in FIRING)
    choices = []
    for fit in fits:
        peak = np.flatnonzero((fit[1:-1] >= fit[:-2]) & (fit[1:-1] > fit[2:]))+1
        peak = peak[(peak >= first) & (peak <= last)]
        choices.append(peak[np.argsort(-fit[peak])][:CHOICES])
    pattern = np.arange(-OCTAVE, round(3.3*OCTAVE))  # From an octave below the ignitions to their tenth multiple.

    def alike(i, j):
        """How well the patterns of two loops lie on each other for all pairs of their candidates."""
        a, b = ([lines[k][np.clip(at+pattern, 0, SPAN-1)] for at in choices[k]] for k in (i, j))
        return np.array([[np.corrcoef(x, y)[0, 1] for y in b] for x in a])

    def side(which):
        """The best sets of candidates for one bank."""
        sets = np.array(list(product(*(range(len(choices[i])) for i in which))))
        score = sum(fits[i][choices[i][sets[:, n]]] for n, i in enumerate(which))
        for n, i in enumerate(which):
            for m in range(n):
                score = score+alike(which[m], i)[sets[:, m], sets[:, n]]
        at = np.sort(np.array([choices[i][sets[:, n]] for n, i in enumerate(which)]), 0)
        # Loops of the same speed would be of no use, and nobody records them further apart than this.
        score = score-3*np.sum((np.diff(at, axis=0) < .1*OCTAVE) | (np.diff(at, axis=0) > 1.6*OCTAVE), 0)
        score = score-np.square(at.mean(0)/OCTAVE-np.log2(110/LOWEST))
        best = np.argsort(-score)[:300]
        return sets[best], score[best]
    half = len(engine)
    groups = [side(range(half)), side(range(half, len(loops)))]
    steps = [np.array([choices[i][sets[:, n]] for n, i in enumerate(which)]) for (sets, _), which in
             zip(groups, (range(half), range(half, len(loops))))]
    same = (abs(steps[0][:, :, None]-steps[1][:, None, :]) <= 2).sum(0)
    total = groups[0][1][:, None]+groups[1][1][None]+1.5*same
    a, b = np.unravel_index(np.argmax(total), total.shape)
    found = np.concatenate((steps[0][:, a], steps[1][:, b]))
    # The best set in which the engine has another speed somewhere says how clear this one is.
    other = total[(abs(steps[0]-steps[0][:, [a]]) > 3).any(0)]
    sure = float(np.clip((total[a, b]-other.max())/3, 0, 1)) if len(other) else 1.
    result = []
    for test, at in zip(tests, found):
        near = scale(at+np.linspace(-1, 1, 41))
        result.append(float(near[np.argmax(test(near))]))
    return result[:half], result[half:], sure


# ---------------------------------------------------------------- the game

COMMON = (("GLOBAL/FE_COMMON", (1, 2, 3, 4, 5, 6, 11)), ("IG_GLOBAL/WIND_00", (1,)), ("IG_GLOBAL/SCRAPE", (1,)),
          ("IG_GLOBAL/IMPACT", (1, 2, 3, 4, 5, 6)))
TYRES = {"tyres": "SKID_PAV", "tyres 2": "SKID_PAV2", "drift tyres": "SKIDS_DRIFT", "drift tyres 2": "SKIDS_DRIFT2"}
NITROUS = {"nitrous": "Nitrous_00", "nitrous 2": "Nitrous_01"}
FASTEST = 8500                    # Turns per minute at which somebody may have recorded an engine.


def read(data, name, places):
    return bank(local(data, BANK.format(name)).read_bytes(), places)


def ladder(loops, ignitions, cylinders):
    """The loops of an engine in the order of their speeds. One that is as fast as the one before it is left out."""
    found = []
    for often, loop in sorted(zip(ignitions, loops), key=lambda pair: pair[0]):
        speed = 120*often/cylinders   # Each cylinder ignites once in two turns.
        if not found or speed > 1.06*found[-1].speed:
            found.append(replace(loop, speed=speed))
    return found


def engines(data):
    """All engines for soundbank.BANKS, and how sure their speeds are."""
    found, sure = {}, {}
    for family in range(soundbank.FAMILIES):
        folders = [f"CAR_{family}/ENG_UG_{level}/" for level in range(soundbank.LEVELS)]
        loops = [[list(map(looped, read(data, f"{folder}C{family}U{level}_M0_{side}", (1, 2, 3, 4)))) for side in ("ENG", "EXH")]
                 for level, folder in enumerate(folders)]
        often = [speeds(*both) for both in loops]
        # Four cylinders, unless they would have turned too fast.
        fast = 120*np.median([max(engine) for engine, _, _ in often])
        cylinders = next((count for count in (4, 6) if fast/count <= FASTEST), 8)
        for level, folder in enumerate(folders):
            name = f"engine {family} {level}"
            sides = [ladder(loops[level][side], often[level][side], cylinders) for side in (0, 1)]
            found[name] = soundbank.engine(*sides, list(map(once, read(data, folder+f"SHIFTING_{SHIFTS[level]}", (1, 2)))))
            sure[name] = dict(cylinders=cylinders, sure=round(often[level][2], 2))
    return found, sure


def banks(data):
    """Everything that soundbank.BANKS names, and what to know about the engines."""
    common = [clip for name, places in COMMON for clip in read(data, name, places)]
    found, sure = engines(data)
    found["common"] = soundbank.common(list(map(once, common[:7])), looped(common[7]), looped(common[8]), list(map(once, common[9:])))
    found["rivals"] = soundbank.rivals(found)
    found.update({name: soundbank.tyres(*map(looped, read(data, "SKIDS/"+file, (1, 2)))) for name, file in TYRES.items()})
    for name, file in NITROUS.items():
        burn, burnt, ignite = read(data, "NOS/"+file, (1, 2, 3))
        found[name] = soundbank.nitrous(looped(burn), once(burnt), once(ignite))
    return found, sure


def write(package, data):
    """Put the sounds into a v19 package. Returns what each group is like."""
    root, data = Path(package).resolve(strict=True), Path(data).resolve(strict=True)
    require(not (root/soundbank.FOLDER).exists(), "the package has its sounds already")
    base = json.loads(local(root, "diagnostics/course.manifest.json").read_bytes())
    require(digest(local(data, visuals.STREAM).read_bytes()) == base["sha256"][visuals.STREAM],
            "select the game data that the package was built from")
    raw = art.source(data, kits.GLOBAL)
    cars = {car: art._car_type(raw, car)[1] for car in json.loads(local(root, "garage/index.json").read_bytes())["cars"]}
    require(max(cars.values()) < len(ENGINES), "a car without an engine")
    found, sure = banks(data)
    notes = soundbank.keep(root, digest(local(root, "nsfu.images.json").read_bytes()), found, {car: ENGINES[number] for car, number in cars.items()})
    return found, {name: dict(sure.get(name, {}), sounds=notes[name]) for name in soundbank.BANKS}


# ---------------------------------------------------------------- pictures

def sheet(loops):
    """The spectrum of each loop of an engine, with a line at every multiple of the frequency at which this heard its ignitions."""
    high = 90
    image = Image.new("RGB", (2*SPAN, high*len(loops)), "white")
    draw = ImageDraw.Draw(image)
    for i, (loop, cylinders) in enumerate(loops):
        often = loop.speed*cylinders/120
        for order in range(1, 17):
            x = 2*OCTAVE*np.log2(order*often/LOWEST)
            draw.line((x, high*i+2, x, high*i+high-3), fill=(230, 40, 40) if order == 1 else (255, 180, 180))
        draw.line([(2*x, high*i+high-28-24*y) for x, y in enumerate(outline(loop))], fill="black")
        draw.text((4, high*i+3), f"{round(loop.speed)}", fill="blue")
    return image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, type=Path, help="a v19 package with a garage")
    parser.add_argument("--data", required=True, type=Path, help="the folder with the PC game's data")
    parser.add_argument("--pictures", type=Path, help="a new folder for pictures of what this heard in the loops of each engine")
    args = parser.parse_args()
    found, notes = write(args.package, args.data)
    for name, about in notes.items():
        print(json.dumps(dict(bank=name, **about)))
    if args.pictures:
        args.pictures.mkdir(parents=True)
        for name, about in notes.items():
            if "cylinders" in about:
                loops = [(loop, about["cylinders"]) for loop in found[name][:2*soundbank.LOOPS] if loop]
                sheet(loops).save(args.pictures/f"{name.replace(' ', '-')}.png")


if __name__ == "__main__":
    main()
