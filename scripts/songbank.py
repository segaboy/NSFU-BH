# SPDX-License-Identifier: Apache-2.0
"""Pack songs for the music of board v21, and keep them in a v19 package for the disc of hub.py.

A song takes four bits for each sample, in the way of the PC game's own music, EA's ADPCM. The filters and steps follow
Michael Malura's re-nfsu, engine/audio/ea_xa.cpp. See NOTICE. Changed for NSFU-BH: a song is cut into sectors of the disc.
Each of them starts with what its first samples need of the ones before it, so that a program can unpack any sector
alone. src/mixer.c does that on the ARM7, and unpacked() has the same numbers.
Nothing in here knows a file of the PC game, so demo.py uses it too.
"""
from dataclasses import dataclass
import json
from pathlib import Path
import struct

import numpy as np

if __package__:
    from .convert import require
    from . import garage as g
else:
    from convert import require
    import garage as g

FOLDER = "songs"
RATE = 22050                      # Samples in a second on each side.
SECTOR = 2048
FRAME, SMALL = 28, 15             # The samples of a frame, and its bytes: the filter and the step, then two samples in each.
FRAMES = 68                       # On each side of a sector. The left one comes first in every pair.
SAMPLES = FRAMES*FRAME            # Of a sector: 86 milliseconds.
LAST, BEFORE = np.array([0, 240, 460, 392]), np.array([0, 0, -208, -220])  # The filters, in parts of 256.
RING = 512                        # Frames that src/mixer.c has unpacked on each side.
STEPS = 13                        # Each step is half of the one before it. The last one is one.
MOST, TITLE, ARTIST = 28, 32, 32  # Songs in HubSongs of src/hub.h, and the letters of their names with a zero behind them.
LISTED, SONG = struct.Struct("<4sI2H4x"), struct.Struct(f"<IHBx{TITLE}s{ARTIST}s")
LETTERS = set(" !#$'(),-./0123456789:?ABCDEFGHIJKLMNOPQRSTUVWXYZ")  # What h_char of src/instruments.h can write.
LOUD = 6500                       # What a loud part of a song has at most, where 32,768 divided by the root of two is full.


@dataclass
class Song:
    """A song: a column of samples for each side, and its names."""
    pcm: np.ndarray
    title: str
    artist: str
    menu: bool = False            # It is for the menu and not for the races, until the player wants that.


# ---------------------------------------------------------------- sectors

def whole(pcm):
    """The song as numbers of 16 bits, with silence up to the end of its last sector."""
    pcm = np.clip(np.rint(np.asarray(pcm, float)), -32768, 32767).astype(np.int64).reshape(-1, 2)
    return np.pad(pcm, ((0, -len(pcm) % SAMPLES), (0, 0)))


def packed(pcm):
    """The sectors of a song. pcm has a column for each side."""
    pcm = whole(pcm)
    count = len(pcm)//SAMPLES
    lanes = 16*pcm.reshape(count, SAMPLES, 2).transpose(0, 2, 1).reshape(2*count, SAMPLES)  # All sectors go side by side.
    ahead = np.concatenate((np.zeros((2, 2), np.int64), pcm))                               # The two samples before each one.
    history = np.stack((ahead[1:-1:SAMPLES], ahead[0:-2:SAMPLES]), 2)[:count]               # Sector, side, and the last one first.
    last, before = 16*history.reshape(-1, 2).T
    frames = np.empty((2*count, FRAMES, SMALL), np.uint8)
    for frame in range(FRAMES):
        heads, codes, last, before = _frame(lanes[:, frame*FRAME:(frame+1)*FRAME], last, before)
        frames[:, frame, 0] = heads
        frames[:, frame, 1:] = (codes[:, ::2] & 15) << 4 | codes[:, 1::2] & 15
    raw = np.empty((count, SECTOR), np.uint8)
    raw[:, :8] = history.reshape(count, 4).astype("<i2").view(np.uint8)
    raw[:, 8:] = frames.reshape(count, 2, FRAMES, SMALL).transpose(0, 2, 1, 3).reshape(count, -1)
    return raw.tobytes()


def _frame(wanted, last, before):
    """The best filter and step for a frame of each lane. All numbers are in sixteenths."""
    # What each filter leaves of the samples says which steps are worth a try.
    past = np.column_stack((before, last, wanted))
    left = abs(wanted[:, None]-((past[:, None, 1:-1]*LAST[:, None]+past[:, None, :-2]*BEFORE[:, None]) >> 8)).max(2)
    need = np.ceil(np.log2(np.maximum(left, 1)/(7.5*16))).astype(np.int64)
    shift = np.clip(STEPS-1-need[:, :, None]+np.array([-1, 0, 1]), 0, STEPS-1).reshape(len(wanted), -1)
    which = np.repeat(np.arange(4), 3)[None]
    one, two, wide = LAST[which], BEFORE[which], 24-shift
    half, now, old = 1 << (wide-1), np.repeat(last[:, None], 12, 1), np.repeat(before[:, None], 12, 1)
    error, codes = np.zeros(shift.shape), np.empty((FRAME, *shift.shape), np.int8)
    for i in range(FRAME):
        guess = now*one+old*two
        code = np.clip(((wanted[:, i:i+1] << 8)-guess+half) >> wide, -8, 7)
        now, old = (guess+(code << wide)+128) >> 8, now
        codes[i] = code
        error += np.square((now-wanted[:, i:i+1]).astype(float))
    best, lane = error.argmin(1), np.arange(len(wanted))
    return best//3 << 4 | shift[lane, best], codes[:, lane, best].T.astype(np.uint8), now[lane, best], old[lane, best]


def unpacked(raw):
    """The samples of these sectors, with a column for each side. src/mixer.c has to come to the same numbers."""
    require(raw and len(raw) % SECTOR == 0, "a song without whole sectors")
    sectors = np.frombuffer(raw, np.uint8).reshape(-1, SECTOR)
    last, before = 16*sectors[:, :8].copy().view("<i2").astype(np.int64).reshape(-1, 2, 2).transpose(2, 0, 1)
    frames = sectors[:, 8:].reshape(len(sectors), FRAMES, 2, SMALL)
    require((frames[..., 0] < 64).all() and (frames[..., 0] & 15 < STEPS).all(), "a song is damaged")
    pcm = np.empty((len(sectors), SAMPLES, 2), np.int16)
    for frame in range(FRAMES):
        head, pairs = frames[:, frame, :, 0], frames[:, frame, :, 1:].astype(np.int64)
        one, two, wide = LAST[head >> 4], BEFORE[head >> 4], 24-(head & 15).astype(np.int64)
        codes = np.stack((pairs >> 4, pairs & 15), 3).reshape(len(sectors), 2, FRAME)
        codes -= 16*(codes > 7)
        for i in range(FRAME):
            last, before = (last*one+before*two+(codes[..., i] << wide)+128) >> 8, last
            pcm[:, frame*FRAME+i] = np.clip((last+8) >> 4, -32768, 32767)
    return pcm.reshape(-1, 2)


def loudness(pcm):
    """Of the loud parts of a song: one second in ten is louder."""
    pcm = np.asarray(pcm, float)
    count = max(1, len(pcm)//RATE)
    seconds = [np.sqrt(np.mean(np.square(part))) for part in np.array_split(pcm, count)]
    return float(np.quantile(seconds, .9))


# ----------------------------------------------------------------- package

def letters(name, room):
    """A name as the board writes it, in capital letters."""
    name = " ".join(name.upper().replace("&", " AND ").replace('"', "").split())
    require(name and len(name) < room and set(name) <= LETTERS, "the name of a song has other letters than the board")
    return name


def keep(package, base, songs):
    """Write the songs, those for the races first. songs gives them one by one, because all together take a lot of memory."""
    folder, rows, notes = Path(package)/FOLDER, [], []
    folder.mkdir()
    for song in songs:
        require(not rows or song.menu >= rows[-1]["menu"], "the songs for the menu come last")
        raw, loud = packed(song.pcm), loudness(song.pcm)
        back = unpacked(raw).astype(float)
        noise = np.sqrt(np.mean(np.square(back-whole(song.pcm))))
        rows.append(dict(title=letters(song.title, TITLE), artist=letters(song.artist, ARTIST), menu=bool(song.menu), sha256=g.digest(raw),
                         level=round(min(1, LOUD/max(loud, 1)), 4)))
        (folder/f"{rows[-1]['sha256']}.bin").write_bytes(raw)
        notes.append(dict(title=rows[-1]["title"], seconds=round(len(song.pcm)/RATE, 1), megabytes=round(len(raw)/1e6, 2),
                          loud=round(float(20*np.log10(max(loud, 1)/32768)), 1), noise=round(float(20*np.log10(max(noise, .01)/max(loud, 1))), 1)))
    require(0 < len(rows) <= MOST, "the disc has no songs, or no room for all of them")
    (folder/"index.json").write_text(json.dumps(dict(version=1, base_sha256=base, songs=rows), indent=1)+"\n", encoding="utf-8")
    return notes


def load(package, base):
    """The rows of the songs. There are none in a package without them."""
    path = Path(package)/FOLDER/"index.json"
    if not path.is_file():
        return []
    index = json.loads(path.read_text("utf-8"))
    require(index["version"] == 1 and index["base_sha256"] == base and 0 < len(index["songs"]) <= MOST, "the songs belong to another package")
    return index["songs"]


def listed(songs, sectors, target):
    """The HubSongs of a package. sectors has the first sector and the number of sectors of each song."""
    menu = next((i for i, song in enumerate(songs) if song["menu"]), len(songs))
    return LISTED.pack(b"NHM2", target, len(songs), menu)+b"".join(
        SONG.pack(lba, count, max(1, round(255*song["level"])), letters(song["title"], TITLE).encode("ascii"), letters(song["artist"], ARTIST).encode("ascii"))
        for song, (lba, count) in zip(songs, sectors))
