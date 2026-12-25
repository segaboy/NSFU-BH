# SPDX-License-Identifier: Apache-2.0
"""Pack movies for the PlayStation of board v22, and keep them in a v19 package for the disc of hub.py.

A picture is a bitstream of the PlayStation's second kind, as its own games have it on their discs: for each block of
eight by eight pixels its mean, and then the run lengths and levels of MPEG-1. movie.py unpacks it on the R3000A, and
the motion decoder makes a picture of that. A picture takes one quantizer for all of its blocks. This looks for the
finest one that keeps the picture below a number of bytes. The sound is packed as songbank.py does it with a song.
Nothing in here knows a file of the PC game, so demo.py uses it too.
"""
from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path
import re
import struct
import sys
from typing import Iterable

import numpy as np

if __package__:
    from .convert import require
    from . import garage as g, songbank
else:
    from convert import require
    import garage as g
    import songbank

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
import moviecode  # noqa: E402

FOLDER = "movies"
MOST, TITLE = 32, 32              # Movies in HubMovies of src/hub.h, and the letters of a name with a zero behind them.
SCENES, WHEN = 16, ("before", "won", "lost")  # Events of the career with movies, and when these play.
FIRST = "shop", "drag", "drift"   # What a career shows once: at the first visit to the shop, and before the first race of a kind.
LISTED, MOVIE = struct.Struct("<4s2I2B3s3x64s"), struct.Struct(f"<3I2H3Bx{TITLE}s")
BYTES = 18000                     # For a picture. That is 540 KB in a second, and the drive reads 8 MB.

SIDE, BLOCKS = 16, 6              # A square of pixels, and its blocks: two of colors and four of brightness.
WIDE, HIGH = 320, 224             # The most that the motion decoder can do thirty times a second.
RATE = 30
RING = 1 << int(re.search(r"MOVIE_RING_BYTES=1<<(\d+)", (Path(moviecode.__file__).parent/"movie.h").read_text(encoding="ascii"))[1])
CODES = 22000                     # The most runs and levels in one picture. The R3000A has time for so many.
FINEST, COARSEST = 1, 63
ORDER = np.array(moviecode.DIAGONAL)
STEPS = np.array(moviecode.STEPS, np.float32)[ORDER]
WAVES = np.array([[np.cos((2*x+1)*u*np.pi/16)*(.5 if u else .5**1.5) for x in range(8)] for u in range(8)], np.float32)
ROUND = .42                       # Less than one half: a level just above a step is not worth its bits.


@dataclass
class Movie:
    """A movie. Its pictures come one by one, because all of them together take a lot of memory."""
    title: str
    pictures: Iterable            # The three planes of each one, as split() makes them.
    pcm: np.ndarray | None = None # The sound, with a column for each side at the rate of a song.
    place: str = ""               # "start" for one that plays when the game starts, or a word of FIRST.
    scenes: tuple = ()            # Events of the career, each with a word of WHEN.


@dataclass(frozen=True)
class Picture:
    scale: int                    # The quantizer.
    codes: int                    # The runs and levels.
    raw: bytes                    # As in the movie, with the header of movie.h.


@lru_cache
def _codes():
    """The bits and their number for each run and level, with the sign as the last bit. Without a code it is an escape."""
    value, length = np.zeros((63, 512), np.int64), np.zeros((63, 512), np.int64)
    for (run, level), code in moviecode.CODES.items():
        value[run, level], length[run, level] = int(code, 2) << 1, len(code)+1
    return value, length


def split(rgb):
    """The brightness and both colors of a picture, with one color for two by two pixels."""
    red, green, blue = np.moveaxis(np.asarray(rgb, np.float32), 2, 0)
    bright = .299*red+.587*green+.114*blue
    half = [plane.reshape(len(rgb)//2, 2, -1, 2).mean((1, 3)) for plane in (.5*(blue-bright)/.886+128, .5*(red-bright)/.701+128)]
    return [np.rint(plane).clip(0, 255).astype(np.uint8) for plane in (bright, *half)]


def spectra(planes):
    """The 64 waves of each block, the longest ones first, in the order of the motion decoder: the squares go down the
    first column of the picture, and then down the next one."""
    bright, blue, red = (plane.astype(np.float32)-128 for plane in planes)
    rows, columns = bright.shape[0]//SIDE, bright.shape[1]//SIDE

    def cut(plane, size):
        return plane.reshape(rows, size, columns, size).transpose(2, 0, 1, 3)
    square = cut(bright, 16)
    blocks = np.stack((cut(red, 8), cut(blue, 8), square[:, :, :8, :8], square[:, :, :8, 8:],
                       square[:, :, 8:, :8], square[:, :, 8:, 8:]), 2)
    return (WAVES @ blocks @ WAVES.T).reshape(-1, 64)[:, ORDER]


def _levels(waves, scale):
    """Where the levels are that are not zero, how long the run before each is, and the level."""
    size = np.abs(waves[:, 1:])*(8/(STEPS[1:]*scale))
    found = np.flatnonzero(size >= 1-ROUND)
    level = np.minimum(size.reshape(-1)[found]+ROUND, 511).astype(np.int64)
    place = found+found//63       # Counted with the means, so that a run never reaches into the next block.
    before = np.concatenate(([-1], place[:-1]))
    run = np.where(before//64 == place//64, place-before-1, place % 64)
    return found, run, np.where(waves[:, 1:].reshape(-1)[found] < 0, -level, level)


def _bits(run, level):
    return np.where((length := _codes()[1][run, np.abs(level)]) > 0, length, len(moviecode.ESCAPE)+16)


def _packed(waves, scale, found, run, level):
    """The bitstream and its header."""
    blocks, many = len(waves), len(found)
    size = np.abs(level)
    value, length = (table[run, size] for table in _codes())
    value = np.where(length > 0, value | (level < 0), int(moviecode.ESCAPE, 2) << 16 | run << 10 | level & 1023)
    length = np.where(length > 0, length, len(moviecode.ESCAPE)+16)
    # The mean of each block comes before its runs, and its end behind them.
    which = found//63
    starts = np.searchsorted(which, np.arange(blocks+1))
    all_values, all_lengths = np.empty(2*blocks+many, np.int64), np.empty(2*blocks+many, np.int64)
    means, ends = starts[:-1]+2*np.arange(blocks), starts[1:]+2*np.arange(blocks)+1
    all_values[means], all_lengths[means] = np.rint(waves[:, 0]/2).clip(-512, 511).astype(np.int64) & 1023, 10
    all_values[ends], all_lengths[ends] = int(moviecode.END, 2), len(moviecode.END)
    here = np.arange(many)+2*which+1
    all_values[here], all_lengths[here] = value, length
    stop = np.cumsum(all_lengths)
    item = np.repeat(np.arange(len(stop)), all_lengths)
    bits = all_values[item] >> (stop[item]-1-np.arange(stop[-1])) & 1
    # The R3000A reads up to 32 bits ahead.
    bits = np.concatenate((bits.astype(np.uint8), np.zeros(32+-stop[-1] % 32, np.uint8)))
    stream = np.packbits(bits).view(">u2").astype("<u2").tobytes()
    words = ((2*blocks+many+1)//2+31)//32*32
    return struct.pack("<I4H", 12+len(stream), words, 0x3800, scale, 2)+stream


def picture(planes, most, near=8):
    """A picture with at most so many bytes. `near` is a guess for its quantizer, like that of the picture before it."""
    waves = spectra(planes)
    tried = {}

    def fits(scale):
        if scale not in tried:
            found, run, level = _levels(waves, scale)
            size = 16+(int(_bits(run, level).sum())+12*len(waves)+63)//32*4
            tried[scale] = size <= most and len(found) <= CODES, (found, run, level)
        return tried[scale][0]
    low, high, step = FINEST-1, COARSEST, 1
    scale = min(max(near, FINEST), COARSEST)
    while high-low > 1:           # The finest one that fits lies above low, and not above high.
        if fits(scale):
            high, scale = scale, scale-step
        else:
            low, scale = scale, scale+step
        step *= 2
        if not low < scale < high:
            scale = (low+high)//2
    if not fits(high):
        raise ValueError("a picture does not fit into its bytes")
    found, run, level = tried[high][1]
    return Picture(high, len(found), _packed(waves, high, found, run, level))


def joined(pictures):
    """A movie. No picture goes over the end of the ring that the drive writes it to."""
    raw = bytearray()
    for one in pictures:
        room = RING-len(raw) % RING
        if len(one.raw) > room:
            raw += bytes(room)
        raw += one.raw
    return bytes(raw)


def parts(raw):
    """The pictures of a movie, each with its header."""
    at = 0
    while at < len(raw):
        size = struct.unpack_from("<I", raw, at)[0]
        if not size:
            at = (at//RING+1)*RING
            continue
        if size % 4 or size < 16 or at % RING+size > RING or at+size > len(raw):
            raise ValueError("a movie is damaged")
        yield raw[at:at+size]
        at += size


@lru_cache
def _tree():
    return {code: word for (run, level), plain in moviecode.CODES.items()
            for code, word in ((plain+"0", (run, level)), (plain+"1", (run, -level)))}


def codes(part, squares):
    """What the R3000A makes of a picture: the words for the motion decoder, as halfwords. This is slow, for the checks."""
    size, words, kind, scale, version = struct.unpack_from("<I4H", part)
    if (size, kind, version) != (len(part), 0x3800, 2):
        raise ValueError("a picture without its header")
    bits = "".join(format(half, "016b") for half in np.frombuffer(part, "<u2", offset=12))
    tree, out, at = _tree(), [], 0
    for _ in range(squares*BLOCKS):
        out.append(scale << 10 | int(bits[at:at+10], 2))
        at += 10
        while not bits.startswith(moviecode.END, at):
            if bits.startswith(moviecode.ESCAPE, at):
                out.append(int(bits[at+6:at+22], 2))
                at += 22
                continue
            for length in range(3, 18):
                if found := tree.get(bits[at:at+length]):
                    break
            else:
                raise ValueError("a picture has a code that nobody knows")
            out.append(moviecode.word(*found))
            at += length
        out.append(moviecode.END_CODE)
        at += len(moviecode.END)
    if len(out) > 2*words or at > len(bits):
        raise ValueError("a picture is longer than it says")
    return np.array(out+[moviecode.END_CODE]*(2*words-len(out)), np.uint16)


def shown(part, columns, rows):
    """The picture that the motion decoder makes, but with exact numbers. For the checks."""
    half = codes(part, columns*rows)
    waves = np.zeros((columns*rows*BLOCKS, 64))
    block, k, scale = -1, 64, 0
    for value in half.tolist():
        if k == 64:               # The mean of the next block.
            if value == moviecode.END_CODE:
                continue
            block, k, scale = block+1, 0, value >> 10
            waves[block, 0] = ((value & 1023 ^ 512)-512)*2
        elif value == moviecode.END_CODE:
            k = 64
        else:
            k += (value >> 10)+1
            waves[block, k] = ((value & 1023 ^ 512)-512)*STEPS[k]*scale/8
    natural = np.empty_like(waves)
    natural[:, ORDER] = waves
    pixels = (WAVES.T.astype(float) @ natural.reshape(-1, 8, 8) @ WAVES.astype(float)).reshape(columns, rows, BLOCKS, 8, 8)
    red, blue = (np.kron(pixels[:, :, i], np.ones((2, 2))) for i in range(2))
    bright = np.concatenate((np.concatenate((pixels[:, :, 2], pixels[:, :, 3]), 3),
                             np.concatenate((pixels[:, :, 4], pixels[:, :, 5]), 3)), 2)
    rgb = np.stack((bright+1.402*red, bright-.3437*blue-.7143*red, bright+1.772*blue), 4)
    return np.rint(rgb.transpose(1, 2, 0, 3, 4).reshape(rows*SIDE, columns*SIDE, 3)+128).clip(0, 255).astype(np.uint8)


# ----------------------------------------------------------------- package

def keep(package, base, movies, most=BYTES):
    """Write the movies, those for the start of the game first and in their order."""
    folder, rows, notes, scenes = Path(package)/FOLDER, [], [], {}
    index = dict(version=1, base_sha256=base, intro=0, first=[0]*len(FIRST), scenes=[], movies=rows)
    folder.mkdir()

    def store(raw):
        name = g.digest(raw)
        (folder/f"{name}.bin").write_bytes(raw)
        return name
    for movie in movies:
        packed, near, size = [], 8, None
        for planes in movie.pictures:
            require(size in (None, planes[0].shape), "the pictures of a movie have several sizes")
            size = planes[0].shape
            packed.append(picture(planes, most, near))
            near = packed[-1].scale
        require(packed and len(packed) < 1 << 16 and not (size[0] % SIDE or size[1] % SIDE) and size[0] <= HIGH and size[1] <= WIDE,
                f"the pictures of {movie.title} do not fit the motion decoder")
        raw, loud = joined(packed), songbank.loudness(movie.pcm) if movie.pcm is not None else 0
        rows.append(dict(title=songbank.letters(movie.title, TITLE), sha256=store(raw), columns=size[1]//SIDE, rows=size[0]//SIDE,
                         pictures=len(packed), sound=store(songbank.packed(movie.pcm)) if loud else "",
                         level=round(min(1, songbank.LOUD/max(loud, 1)), 4)))
        number, scales = len(rows), [one.scale for one in packed]
        if movie.place == "start":
            require(index["intro"] == number-1, "the movies for the start come first")
            index["intro"] = number
        elif movie.place:
            index["first"][FIRST.index(movie.place)] = number
        for event, when in movie.scenes:
            scenes.setdefault(event, [0]*len(WHEN))[WHEN.index(when)] = number
        notes.append(dict(title=rows[-1]["title"], seconds=round(len(packed)/RATE, 1), size=[size[1], size[0]], megabytes=round(len(raw)/1e6, 2),
                          quantizer=[int(np.median(scales)), max(scales)], codes=max(one.codes for one in packed),
                          sound=round(len(movie.pcm)/songbank.RATE, 1) if loud else 0))
    index["scenes"] = [[event, *numbers] for event, numbers in sorted(scenes.items())]
    require(0 < len(rows) <= MOST and len(scenes) <= SCENES, "the disc has no movies, or no room for all of them")
    (folder/"index.json").write_text(json.dumps(index, indent=1)+"\n", encoding="utf-8")
    return notes


def load(package, base):
    """What keep() has written, or nothing for a package without movies."""
    path = Path(package)/FOLDER/"index.json"
    if not path.is_file():
        return {}
    index = json.loads(path.read_text("utf-8"))
    require(index["version"] == 1 and index["base_sha256"] == base and 0 < len(index["movies"]) <= MOST, "the movies belong to another package")
    return index


def listed(index, places, target, sound):
    """The HubMovies of a package. places has the first sector and the number of sectors of each file, and the other two
    are the numbers of the drive for the PlayStation's memory and for that of the sound chip."""
    rows, scenes = index["movies"], np.full((SCENES, 1+len(WHEN)), [255, 0, 0, 0], np.uint8)
    for i, scene in enumerate(index["scenes"]):
        scenes[i] = scene
    raw = LISTED.pack(b"NHK1", target, sound, len(rows), index["intro"], bytes(index["first"]), scenes.tobytes())
    for row in rows:
        first, count = places[row["sound"]] if row["sound"] else (0, 0)
        raw += MOVIE.pack(*places[row["sha256"]], first, count, row["pictures"], row["columns"], row["rows"], max(1, round(255*row["level"])),
                          songbank.letters(row["title"], TITLE).encode("ascii"))
    return raw
