# SPDX-License-Identifier: Apache-2.0
"""Pack sounds for the sound chip of board v21, and keep them in a v19 package for the disc of hub.py.

The game has groups of sounds: what every race needs, the engines of the rivals, and one group each for the engine,
the tyres and the nitrous of the player's car, of which the menu loads the ones that fit the car. src/voices.h says
what lies in a group. A group has its place in the 2 MB of sound memory and so a budget. Its sounds stay as they are
while they fit. After that the longest ones take four bits for each sample, and at last fewer samples.
The group of an engine also has the curves that blend its loops, as src/blend.h does it.
Nothing in here knows a file of the PC game, so demo.py uses it too.
"""
from dataclasses import dataclass, replace
import json
from pathlib import Path
import re
import struct
from tempfile import TemporaryDirectory

import numpy as np

if __package__:
    from .convert import require
    from . import garage as g
else:
    from convert import require
    import garage as g

FOLDER = "sounds"
HEADER = (g.SRC/"voices.h").read_text("utf-8")
AT = {name: int(value, 16) for name, value in re.findall(r"#define SOUND_(\w+) (0x[0-9a-f]+)u", HEADER)}
FAMILIES = LEVELS = LOOPS = 4     # Of the engines, and the loops of each.
POINTS = 65                       # The curves of an engine have so many, from standstill to its redline.
GROUPS = "common", "rivals", "engine", "tyres", "nitrous"
SOUNDS = dict(common=15, rivals=FAMILIES, engine=2*LOOPS+2, tyres=2, nitrous=3)
BUDGET = dict(common=400 << 10, rivals=200 << 10, engine=640 << 10, tyres=200 << 10, nitrous=160 << 10)
# The groups to choose from, in the order of HubSounds in src/hub.h.
BANKS = {"common": "common", "rivals": "rivals", **{f"engine {family} {level}": "engine" for family in range(FAMILIES) for level in range(LEVELS)},
         "tyres": "tyres", "tyres 2": "tyres", "drift tyres": "tyres", "drift tyres 2": "tyres", "nitrous": "nitrous", "nitrous 2": "nitrous"}
GROUP, SOUND = struct.Struct("<4s2I4x"), struct.Struct("<I3H2BI")
BLEND = struct.Struct(f"<{2*LOOPS}I{POINTS+1}H{8*(POINTS+3)}B")
LISTED = struct.Struct(f"<4sI{len(GROUPS)}I{2*len(BANKS)}I24B")
SECTOR = 2048
PLAIN, PACKED = 0, 2              # Formats of the chip: 16 bits, and the four bits of Yamaha's ADPCM.
CHIP = 44100                      # Samples in a second.
LONGEST = 65535                   # The chip counts the samples of a sound with 16 bits.
SLOWEST = 8000                    # Samples in a second, if a group has to save space.
STEPS = 230, 230, 230, 230, 307, 409, 512, 614


@dataclass
class Clip:
    """A recording. Its loop starts at the first sample and ends in front of the second one."""
    pcm: np.ndarray
    rate: float
    loop: tuple = None
    level: float = 1.             # How loud it is beside the others.
    speed: float = 0.             # Of the engine in a loop, in turns per minute.


@dataclass
class Curves:
    """How an engine changes from standstill to its redline, in even steps.

    The engine and its exhaust have two pairs of loops each, a slow and a fast one: the first pair while the car coasts,
    the second one on the throttle.
    """
    speed: np.ndarray             # How fast it sounds, in turns per minute.
    loud: np.ndarray              # Of each pair for each side, from 0 to 1.
    slow: np.ndarray              # The share of its slow loop. 0 is silent, 1 leaves nothing to the fast one.


class Engine(list):
    """The sounds of an engine in the order of src/voices.h, and the curves that blend its loops."""
    def __init__(self, sounds, curves):
        super().__init__(sounds)
        self.curves = curves


# -------------------------------------------------------------- recordings

def resampled(clip, rate):
    """The clip with another number of samples in a second. A loop goes on behind its end as it goes on in the chip."""
    start, end = clip.loop or (0, len(clip.pcm))
    count = max(16, round((end-start)*rate/clip.rate))
    step = (end-start)/count if clip.loop else clip.rate/rate  # A loop needs a whole number of samples.
    lead = int(np.ceil(start/step-1e-9)) if clip.loop else 0
    at = np.arange(lead+count if clip.loop else max(16, int(len(clip.pcm)/step)))*step
    wide = max(1., step)
    near = np.arange(-int(np.ceil(12*wide))+1, int(np.ceil(12*wide))+1)
    index = np.floor(at).astype(int)[:, None]+near
    away = (at[:, None]-index)/wide
    weight = np.sinc(away)*np.cos(np.pi*np.clip(away/12, -1, 1)/2)**2
    if clip.loop:
        index = np.where(index >= end, start+(index-start) % (end-start), index)
    inside = (index >= 0) & (index < len(clip.pcm))
    values = np.asarray(clip.pcm, float)[np.clip(index, 0, len(clip.pcm)-1)]*inside
    pcm = (values*weight).sum(1)/weight.sum(1)
    return replace(clip, pcm=pcm, rate=clip.rate/step, loop=(lead, lead+count) if clip.loop else None)


def shortened(clip, most):
    """The clip with at most so many samples. A loop is cut, and its end runs into its start. Any other one loses its height."""
    if clip.loop:
        start, end = clip.loop
        if end <= most:
            return replace(clip, pcm=np.asarray(clip.pcm, float)[:end])
        blend = min(most//8, end-start-most)
        if blend < 256:                # There is nothing left behind the cut for this.
            return resampled(clip, clip.rate*(most-16)/end)
        pcm = np.array(clip.pcm[start:start+most], float)
        turn = np.pi/2*(np.arange(blend)+.5)/blend
        pcm[:blend] = pcm[:blend]*np.sin(turn)+np.asarray(clip.pcm, float)[start+most:start+most+blend]*np.cos(turn)
        return replace(clip, pcm=pcm, loop=(0, most))
    return clip if len(clip.pcm) <= most else resampled(clip, clip.rate*(most-16)/len(clip.pcm))


def adpcm(clips):
    """Four bits for each sample of each list. All lists are packed side by side, because each sample needs the one before."""
    most = max(map(len, clips))
    pcm = np.zeros((most+most % 2, len(clips)), np.int64)
    for i, clip in enumerate(clips):
        pcm[:len(clip), i] = clip
    grow, codes = np.array(STEPS), np.zeros(pcm.shape, np.uint8)
    signal, step = np.zeros(len(clips), np.int64), np.full(len(clips), 0x7f)
    for at, wanted in enumerate(pcm):
        away = wanted-signal
        size = np.minimum(4*abs(away)//step, 7)
        change = step*(2*size+1)//8
        signal = np.clip(signal+np.where(away < 0, -change, change), -32768, 32767)
        step = np.clip(step*grow[size]//256, 0x7f, 0x6000)
        codes[at] = size+8*(away < 0)
    pairs = codes[::2] | codes[1::2] << 4
    return [pairs[:(len(clip)+1)//2, i].tobytes() for i, clip in enumerate(clips)]


def played(raw, count):
    """What the chip makes of these four bits."""
    codes = np.frombuffer(raw, np.uint8)
    codes = np.column_stack((codes & 15, codes >> 4)).ravel()[:count]
    out, signal, step = np.empty(count, np.int16), 0, 0x7f
    for at, code in enumerate(map(int, codes)):
        change = step*(2*(code & 7)+1)//8
        signal = min(max(signal+(-change if code & 8 else change), -32768), 32767)
        step = min(max(step*STEPS[code & 7]//256, 0x7f), 0x6000)
        out[at] = signal
    return out


def loudness(clip):
    """Of its loudest 50 milliseconds, or of a whole loop. A sound at full height has 32,768 divided by the root of two."""
    power = np.square(np.asarray(clip.pcm, float))
    if clip.loop:
        return np.sqrt(np.mean(power[slice(*clip.loop)]))
    wide, total = min(len(power), round(.05*clip.rate)), np.cumsum(np.pad(power, (1, 0)))
    return np.sqrt(max((total[wide:]-total[:-wide]).max(), 0)/wide)


def leveled(clips, loud):
    """These sounds with the same gain for all, so that the loudest one has this loudness.

    The samples stay as they are for less. For more they grow, but only until the highest one reaches its limit.
    """
    gain = loud/max(1, *(clip.level*loudness(clip) for clip in clips))
    if gain <= 1:
        return [replace(clip, level=gain*clip.level) for clip in clips]
    gain = min(gain, 32000/max(1, *(abs(np.asarray(clip.pcm, float)).max() for clip in clips)))
    return [replace(clip, pcm=np.asarray(clip.pcm, float)*gain) for clip in clips]


# ------------------------------------------------------------------ groups

# How loud the sounds are beside each other. So it does not matter how loud somebody recorded them.
LOUD = dict(tones=9000, wind=6200, scrape=5700, hits=15000, engine=7600, gears=8500, tyres=6650, burn=4700, gas=11000)


def common(tones, wind, scrape, hits):
    return [*leveled(tones, LOUD["tones"]), *leveled([wind], LOUD["wind"]), *leveled([scrape], LOUD["scrape"]), *leveled(hits, LOUD["hits"])]


def usual(redline, exhaust=.1):
    """Curves for an engine of which nobody knows them. Coasting it grows a little louder with its speed. On the throttle its
    power does that, and the exhaust comes later than the engine by this share of all speeds."""
    at = np.linspace(0, 1, POINTS)

    def power(late):
        return .35+.65*np.sin(np.pi/2*np.clip((at-late)/(.85-late), 0, 1))**2
    return Curves(np.maximum(at, .02)*redline,
                  np.array([[.45+.3*at, power(.05)], [.5+.1*at, power(.05+exhaust)]]),
                  np.array([[np.clip((.62+late-at)/.36, 0, 1)]*2 for late in (0, exhaust)]))


def engine(loops, exhaust, gears, curves):
    """Both sides have a slow and a fast loop while the car coasts, and the same two on the throttle.

    They keep the loudness that they have beside each other. The loudest one of each side is as loud as the other side's.
    """
    return Engine([*leveled(loops, LOUD["engine"]), *leveled(exhaust, LOUD["engine"]), *leveled(gears, LOUD["gears"])], curves)


def tyres(side, spin):
    return [*leveled([side], LOUD["tyres"]), *leveled([spin], LOUD["tyres"])]


def nitrous(burn, burnt, ignite):
    return [*leveled([burn], LOUD["burn"]), *leveled([burnt, ignite], LOUD["gas"])]


def rivals(banks):
    """What is heard of the engines of other cars. From a distance the exhaust is what is left of one, here on the throttle and fast."""
    return [banks[f"engine {family} 1"][2*LOOPS-1] for family in range(FAMILIES)]


def blended(curves, loops):
    """The EngineCurves of src/voices.h for these loops."""
    speed = np.rint(4*np.append(curves.speed, curves.speed[-1])).astype(int)
    parts = [np.pad(np.rint(255*np.asarray(part, float)).astype(int), ((0, 0), (0, 0), (0, 3)), "edge") for part in (curves.loud, curves.slow)]
    require(len(speed) == POINTS+1 and all(part.shape == (2, 2, POINTS+3) and part.min() >= 0 and part.max() <= 255 for part in parts)
            and speed[0] > 0 and speed[-1] < 1 << 16 and (np.diff(speed) >= 0).all(), "the curves of an engine are out of range")
    return BLEND.pack(*(round(2**28/loop.speed) for loop in loops), *speed.tolist(), *(value for part in parts for value in part.ravel().tolist()))


def pack(clips, budget):
    """A SoundGroup of these clips, and how each of them is stored. None is a sound that the player's data lacks."""
    curves = blended(clips.curves, clips[:2*LOOPS]) if isinstance(clips, Engine) else b""
    clips = [clip and shortened(clip, LONGEST) for clip in clips]
    forms = [PLAIN if clip else None for clip in clips]

    def size(i):
        count = len(clips[i].pcm) if clips[i] else 0
        return (count//2+1 if forms[i] == PACKED else 2*count)+3 & ~3

    def most(i):
        # The loops of an engine are heard all the time, so they come last.
        return forms[i] == PLAIN and not clips[i].speed, forms[i] == PLAIN, size(i)
    while GROUP.size+SOUND.size*len(clips)+len(curves)+sum(map(size, range(len(clips)))) > budget:
        i = max((i for i in range(len(clips)) if clips[i]), key=most)
        if forms[i] == PLAIN:
            forms[i] = PACKED
        else:
            require(clips[i].rate > SLOWEST, "too many sounds for their group")
            clips[i] = resampled(clips[i], .8*clips[i].rate)
    pcm = [np.rint(np.clip(clip.pcm, -32768, 32767)).astype("<i2") if clip else None for clip in clips]
    small = [i for i, form in enumerate(forms) if form == PACKED]
    raws = {i: values.tobytes() for i, values in enumerate(pcm) if values is not None}
    if small:
        raws.update(zip(small, adpcm([pcm[i] for i in small])))
    rows, data, at = b"", b"", GROUP.size+SOUND.size*len(clips)+len(curves)
    for i, clip in enumerate(clips):
        if not clip:
            rows += bytes(SOUND.size)
            continue
        start, end = clip.loop or (len(clip.pcm), len(clip.pcm))
        require(0 < end <= LONGEST and 0 <= clip.level <= 1 and clip.rate < 2*CHIP, "a bad sound")
        rows += SOUND.pack(at+len(data), start, end, round(32768*clip.rate/CHIP), forms[i], round(255*clip.level), round(4*clip.speed))
        data += raws[i]+bytes(-len(raws[i]) % 4)
    return GROUP.pack(b"NSG1", len(clips), curves and at-len(curves) or 0)+rows+curves+data, \
        [clip and dict(rate=round(clip.rate), seconds=round(len(clip.pcm)/clip.rate, 2), bits=4 if form == PACKED else 16, level=round(clip.level, 2),
                       loud=round(20*np.log10(max(clip.level*loudness(clip), 1)/32768), 1), **({"speed": round(clip.speed)} if clip.speed else {}))
         for clip, form in zip(clips, forms)]


def about(raw):
    """The rows of a group. Every sound has to lie inside of it."""
    magic, count, curves = GROUP.unpack_from(raw)
    first = GROUP.size+SOUND.size*count+(BLEND.size if curves else 0)
    require(magic == b"NSG1" and first <= len(raw) and curves in (0, first-BLEND.size), "not a group of sounds")
    rows = [dict(zip(("at", "start", "end", "rate", "format", "level", "speed"), row))
            for row in SOUND.iter_unpack(raw[GROUP.size:GROUP.size+SOUND.size*count])]
    for row in rows:
        size = (row["end"]+1)//2 if row["format"] == PACKED else 2*row["end"]
        require(row["start"] <= row["end"] and row["format"] in (PLAIN, PACKED) and row["at"] % 4 == 0 and row["at"]+size <= len(raw)
                and (not size or row["at"] >= first and row["rate"]), "a bad row in a group of sounds")
    return rows


def curves(raw):
    """The curves in the group of an engine."""
    values = np.array(BLEND.unpack_from(raw, GROUP.unpack_from(raw)[2])[2*LOOPS:])
    loud, slow = (part.reshape(2, 2, -1)[:, :, :POINTS]/255 for part in np.split(values[POINTS+1:], 2))
    return Curves(values[:POINTS]/4, loud, slow)


def heard(raw, row):
    """The clip that the chip plays from a row of a group."""
    part = raw[row["at"]:]
    pcm = played(part[:(row["end"]+1)//2], row["end"]) if row["format"] == PACKED else np.frombuffer(part[:2*row["end"]], "<i2")
    return Clip(pcm, CHIP*row["rate"]/32768, (row["start"], row["end"]) if row["start"] < row["end"] else None, row["level"]/255, row["speed"]/4)


# ----------------------------------------------------------------- package

def keep(package, base, banks, families):
    """Write the groups. banks has the clips of each one in BANKS, and families the engine of each car."""
    require(set(banks) == set(BANKS) and all(0 <= family < FAMILIES for family in families.values()), "some sounds are missing")
    folder, notes = Path(package)/FOLDER, {}
    folder.mkdir()
    index = dict(version=2, base_sha256=base, families=families, banks={})
    for name, group in BANKS.items():
        require(len(banks[name]) == SOUNDS[group], f"{name} has another number of sounds")
        require(group != "engine" or isinstance(banks[name], Engine) and all(clip and clip.speed > 0 for clip in banks[name][:2*LOOPS]),
                f"{name} needs its curves, and the speed of each loop")
        raw, notes[name] = pack(banks[name], BUDGET[group])
        about(raw)
        index["banks"][name] = g.digest(raw)
        path = folder/f"{index['banks'][name]}.bin"
        if not path.exists():
            path.write_bytes(raw)
    (folder/"index.json").write_text(json.dumps(index, indent=1)+"\n", encoding="utf-8")
    return notes


def load(package, base):
    """The list of the groups. It is empty for a package without sounds."""
    path = Path(package)/FOLDER/"index.json"
    if not path.is_file():
        return {}
    index = json.loads(path.read_text("utf-8"))
    require(index["version"] == 2 and index["base_sha256"] == base and set(index["banks"]) == set(BANKS), "the sounds belong to another package")
    return index


def places(sizes):
    """Where each group goes in the sound memory. sizes has the bytes of each bank. The drive writes whole sectors."""
    found, at = [], AT["FIRST"]
    for group in GROUPS:
        found.append(at)
        at += max(-(-sizes[name]//SECTOR)*SECTOR for name in BANKS if BANKS[name] == group)
    require(at <= AT["END"], "the sounds do not fit their memory")
    return found


def listed(index, sectors, sizes, cars, target):
    """The HubSounds of a package. sectors has the first sector and the number of sectors of each bank."""
    return LISTED.pack(b"NHA1", target, *places(sizes), *(value for name in BANKS for value in sectors[name]),
                       *(index["families"].get(car, 0) for car in cars), *[0]*(24-len(cars)))


# -------------------------------------------------- the program of the chip

WAVE = 256                        # Samples in one turn of each wave of the bass.


def _level(share):
    """The register of the chip for a share of the full amplitude."""
    return (255 if share < 1e-4 else min(255, max(0, round(-20*np.log10(share)/.375)))) << 8 | 0x20


def _pitch(ratio):
    octave = int(np.floor(np.log2(ratio)))
    return (octave & 15) << 11 | min(1023, round((ratio/2**octave-1)*1024))


def program(bass, loud):
    """The image of the ARM7 on board v21. bass is the one of music.py, whose table of notes the new program plays.

    The older boards have an oscillator instead of the sample player. Its voices have the volumes from 0 to 255 for up to
    1,657.5 of 32,768. loud says how much louder the bass has to leave the new chip, whose stem has another place in the mix.
    """
    with TemporaryDirectory() as tmp:
        code = g.compile_guest(Path(tmp), "mixer", [], AT["BASS"])
    table = b""
    for tick in range(256):
        for voice in range(2):
            pitch, word = struct.unpack_from("<2H", bass, 0x1000+16*tick+4*voice)
            on = word >> 15 and word & 255
            table += struct.pack("<2H", _pitch(max(pitch, 20)*WAVE/CHIP), _level(loud*(word & 255)*6.5/32768 if on else 0))
    turn = 2*np.pi*np.arange(WAVE)/WAVE
    waves = np.rint(32767*np.concatenate((np.sin(turn+.6*np.sin(2*turn)), turn/np.pi-1))).astype("<i2").tobytes()
    return code.ljust(AT["BASS"], b"\0")+table.ljust(AT["WAVES"]-AT["BASS"], b"\0")+waves
