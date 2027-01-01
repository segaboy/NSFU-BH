# SPDX-License-Identifier: Apache-2.0
"""Turn the recordings of the PC game into the groups of soundbank.py, for the sound chip of board v21.

The player's own game data has them in banks. How a bank stores its sounds follows Michael Malura's re-nfsu,
engine/audio/sound_bank.cpp, pt_header.cpp and ea_xa.cpp, and which of them the game plays engine/audio/game_sounds.cpp
and race_sounds.cpp. See NOTICE. Changed for NSFU-BH: the four loops of an engine play side by side instead of one alone.
For that, this listens to them and finds the speed at which each one was recorded, and it reads the curves of their bank.
"""
import argparse
from dataclasses import replace
import json
import math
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


def filled(raw):
    """The places of a bank that have a sound."""
    start, = struct.unpack_from("<I", raw, 0x20)
    return [place for place in range(struct.unpack_from("<H", raw, start+6)[0]) if struct.unpack_from("<I", raw, start+0x14+4*place)[0]]


def looped(clip):
    return replace(clip, loop=clip.loop or (0, len(clip.pcm)))


def once(clip):
    return replace(clip, loop=None)


# ------------------------------------------------------ the speed of a loop

OCTAVE = 96                       # Steps of the scale on which this compares frequencies.
LOWEST, SPAN = 10., 9*OCTAVE      # Hertz of its first step, and all of its steps.
FIRING = 40., 480.                # Hertz between which the cylinders of a car ignite in these loops.
BETWEEN = 1/2, 1/3, 2/3, 1/4, 3/4, 1/5, 2/5, 3/5, 4/5  # Of the time from one ignition to the next.
CYLINDERS = 4, 6, 8
SLOWEST, FASTEST = 3400, 9500     # Turns per minute between which the fastest loop of an engine lies.
USUAL = 8500                      # Few engines go beyond this one.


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


def echoes(clip):
    """How much a sound is like itself after a time, for each number of samples up to half of its length.

    It gets a flat spectrum before, so that it does not matter which tones the car and its exhaust amplify.
    """
    pcm = np.asarray(clip.pcm[slice(*clip.loop)], float)
    power, wide = abs(np.fft.rfft(pcm-pcm.mean()))**2, round(300*len(pcm)/clip.rate)
    total = np.cumsum(np.pad(power, (wide+1, wide), "reflect"))
    f = np.arange(len(power))*clip.rate/len(pcm)
    power *= (f > 20)/(1+(f/1200)**4)/(total[2*wide+1:]-total[:-2*wide-1]+1e-9)
    same = np.fft.irfft(power, len(pcm))
    return same[:len(same)//2]/same[0]


def repeats(clip):
    """How well each step fits as the frequency of the ignitions: the sound repeats after each of them, and nowhere between.

    This returns a function, because the last search needs smaller steps.
    """
    same = echoes(clip)

    def fit(f):
        late = clip.rate/np.asarray(f)
        at = {part: [np.interp((n-part)*late, np.arange(len(same)), same) for n in range(1, 7)] for part in (0, *BETWEEN)}
        return np.mean(at[0], 0)-np.mean(np.max([at[part] for part in BETWEEN], 0), 0)
    return fit


def ignitions(*recordings):
    """For each recording of an engine the frequency of the ignitions in its loops and in those of the exhaust, and how sure this
    is from 0 to 1.

    A recording is a list with the loops of the engine and one with those of the exhaust. All loops of an engine in the game
    play one note: the first and the third one the same, and the second and the fourth one an octave higher, also in the
    recordings of its other levels. A single loop often fits as well at the half or the double. All of them together do not.
    """
    fits = [[[repeats(loop) for loop in side] for side in both] for both in recordings]
    first, last = (round(OCTAVE*np.log2(f/LOWEST)) for f in FIRING)
    at = np.arange(first, last-OCTAVE+1)
    total = np.mean([fit(scale(at+OCTAVE*(i % 2))) for both in fits for side in both for i, fit in enumerate(side)], 0)
    note = at[np.argmax(total)]
    sure = float(np.clip((total.max()-total[abs(at-note) > 3].max())/.3, 0, 1))
    # The last search takes smaller steps, and each loop for itself.
    return [(*([float(max(scale(note+OCTAVE*(i % 2)+np.linspace(-2, 2, 81)), key=fit)) for i, fit in enumerate(side)] for side in both), sure) for both in fits]


def cylinders(recordings, often):
    """How many cylinders an engine has, and how well each number fits. often is what ignitions() returns.

    No two cylinders sound the same, so a loop is most like itself when all of them have ignited once. In many engines
    they sit in two rows that ignite in turns, so only even numbers of ignitions compare.
    """
    found = []
    for loops, times in zip(recordings, often):
        for loop, ignitions in zip([*loops[0], *loops[1]], [*times[0], *times[1]]):
            same, late = echoes(loop), loop.rate/ignitions
            after = np.arange(2, min(17, len(same)/late), 2)
            if len(after) > 5:        # The time for 12 ignitions says something about every number.
                like = np.interp(after*late, np.arange(len(same)), same)
                found.append([like[after % count == 0].mean()-like[after % count > 0].mean() for count in CYLINDERS])
    fits = dict(zip(CYLINDERS, np.mean(found, 0).tolist() if found else [0.]*len(CYLINDERS)))
    fast = 120*np.median([max(engine) for engine, _, _ in often])
    usual = next((count for count in CYLINDERS if fast/count <= USUAL), CYLINDERS[-1])
    likely = [count for count in CYLINDERS if SLOWEST <= fast/count <= FASTEST]
    return max(likely or [usual], key=lambda count: fits[count]+.01*(count == usual)), fits


# ---------------------------------------------------------------- the game

COMMON = (("GLOBAL/FE_COMMON", (1, 2, 3, 4, 5, 6, 11)), ("IG_GLOBAL/WIND_00", (1,)), ("IG_GLOBAL/SCRAPE", (1,)),
          ("IG_GLOBAL/IMPACT", (1, 2, 3, 4, 5, 6)))
TYRES = {"tyres": "SKID_PAV", "tyres 2": "SKID_PAV2", "drift tyres": "SKIDS_DRIFT", "drift tyres 2": "SKIDS_DRIFT2"}
NITROUS = {"nitrous": "Nitrous_00", "nitrous 2": "Nitrous_01"}


def read(data, name, places):
    return bank(local(data, BANK.format(name)).read_bytes(), places)


# The program that plays the sounds of an engine lies in front of them, and has its curves as tables. Nobody has described
# them. These are the number of their values and the largest input. In their order: how loud each loop is, how loud its first
# and its last two loops are at each speed, two that say when the fast one of these two takes over, two of which nobody knows
# anything, the speed itself, a quarter of a cosine, one that is on without the pedal, and one that is on with it. So the
# first two loops should be those of a car that coasts, and the last two those on the throttle.
TABLES = [(4, 3), *[(128, 1024)]*6, (1024, 1024), (1024, 1023), *[(128, 32767)]*2]
RECORDED = 4096                   # As fast as recorded, in the table for the speed.
REDLINE = 8000                    # Of a car like those in the game, in turns per minute.


def tables(raw):
    """All tables in front of the sounds of a bank, as pairs of the largest input and the values.

    A table starts with the bytes of a value, the number of values, the largest input, and how many values one step of it is.
    """
    end, found, at = struct.unpack_from("<I", raw, 0x20)[0], [], 0x30
    while at+16 <= end:
        size, count, zero, most, step = struct.unpack_from("<2H2If", raw, at)
        if size in (1, 2) and count > 1 and not zero and most and math.isclose(step*most, count-1, rel_tol=1e-5) and at+16+size*count <= end:
            found.append((most, np.frombuffer(raw, f"<u{size}", count, at+16)))
            at += 16+(size*count+3 & ~3)
        else:
            at += 4
    return found


def balance(values):
    """How loud the four loops are beside each other. This is a guess about their table, so none gets below a quarter."""
    if not values.max() or sorted(values.tolist()) in ([0, 1, 2, 3], [1, 2, 3, 4]):
        return np.ones(4)             # It only counts them.
    return np.clip(values/values.max(), .25, 1)


def blend(sides, heard):
    """The Curves of an engine from the tables of its two sides, how loud each loop is, and how fast it was recorded.

    heard has the speeds that this heard. The first loop says what the table for the speed means. An engine sounds
    the same if all speeds are an octave higher, so the redline tells which one is right.
    """
    if any([(len(values), most) for most, values in side] != TABLES for side in sides):
        return None, np.ones((2, 4)), heard

    def along(values):
        return np.interp(np.linspace(0, 1, soundbank.POINTS), np.linspace(0, 1, len(values)), values)
    speed = along(sides[0][7][1])/RECORDED*heard[0][0]
    octave = 2.**np.round(np.log2(REDLINE/max(speed[-1], 1)))
    loud, slow = (np.array([[along(values)/max(1, *(row.max() for _, row in side[1:5])) for _, values in side[first:first+2]] for side in sides])
                  for first in (1, 3))
    return soundbank.Curves(np.maximum.accumulate(np.maximum(speed*octave, 1)), loud, slow), \
        np.array([balance(side[0][1]) for side in sides]), heard*octave


def engines(data):
    """All engines for soundbank.BANKS, and what this found out about them."""
    found, sure = {}, {}
    for family in range(soundbank.FAMILIES):
        folders = [f"CAR_{family}/ENG_UG_{level}/" for level in range(soundbank.LEVELS)]
        names = [[f"{folder}C{family}U{level}_M0_{side}" for side in ("ENG", "EXH")] for level, folder in enumerate(folders)]
        loops = [[list(map(looped, read(data, name, (1, 2, 3, 4)))) for name in both] for both in names]
        often = ignitions(*loops)
        count, fits = cylinders(loops, often)
        for level, folder in enumerate(folders):
            name = f"engine {family} {level}"
            # Each cylinder ignites once in two turns.
            curves, loud, turns = blend([tables(local(data, BANK.format(side)).read_bytes()) for side in names[level]],
                                        120*np.array(often[level][:2])/count)
            sides = [[replace(loop, speed=float(speed), level=float(share)) for loop, speed, share in zip(*side)] for side in zip(loops[level], turns, loud)]
            gears = list(map(once, read(data, folder+f"SHIFTING_{SHIFTS[level]}", (1, 2))))
            found[name] = soundbank.engine(*sides, gears, curves or soundbank.usual(REDLINE))
            sure[name] = dict(cylinders=count, fits={other: round(fit, 2) for other, fit in fits.items()}, sure=round(often[level][2], 2),
                              curves=bool(curves), redline=round(float(found[name].curves.speed[-1])), balance=np.round(loud, 2).tolist())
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
