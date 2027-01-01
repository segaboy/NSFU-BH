# SPDX-License-Identifier: Apache-2.0
"""Take the songs of the PC game into a v19 package, for the music of board v21.

The player's own game data has all of them in one file. How it stores a song follows Michael Malura's re-nfsu,
engine/audio/stream_bank.cpp, scdl.cpp and ea_xa.cpp, and their names are those of its song_titles.cpp. See NOTICE.
Changed for NSFU-BH: all parts of a song are unpacked side by side, which takes a second here and not a minute, and
songbank.py packs the samples again, in sectors for the disc.
"""
import argparse
import json
from pathlib import Path
import struct

import numpy as np

from convert import require
from garage import digest, local
import songbank
from songbank import RATE, Song
from sounds import BEFORE, FRAME, LAST, WHOLE, tags
import visuals

FILE, MOST = "SNDSTREAMS/STRM_Music_UG0_MB.ast", 1 << 28  # The file with all songs, and more bytes than it has.
SHORT, LANE = 28, 68              # The samples of a frame, and how many frames are played one after another.
MENU = 19                         # The first of the songs for the menu.
SONGS = (                         # In the order of the file, which starts with a piece that is not on this list.
    ("Doomsday", "Overseer"), ("Born Too Slow", "The Crystal Method"), ("Out of Control", "Rancid"), ("Two-Lane Blacktop", "Rob Zombie"),
    ("Kimosabe", "BT"), ("The Only", "Static-X"), ("Broken Promises", "Element Eighty"), ("Fortress Europe", "Asian Dub Foundation"),
    ("Invisible", "Hotwire"), ("And the Hero Will Drown", "Story of the Year"), ("The Wonders of You", "Andy Hunter"),
    ("Action Radius", "Junkie XL"), ("Quarter", "Fuel"), ("Sucked In", "Jerk"), ("Snapshot", "Fluke"), ("Ride", "lostprophets"),
    ("Supermoves", "Overseer"), ("Glitterball", "FC Kahuna"), ("Swallow", "Blindside"),
    ("Get Low", "Lil Jon & the Eastside Boyz"), ("Smashing the Gas (Get Faster)", "Mystikal"), ("Who's Who", "Dilated Peoples"),
    ("Keep It Coming", "Nate Dogg"), ("Body Rock", "X-ecutioners"), ("Need For Speed", "Petey Pablo"), ("24's", "T.I."))


# -------------------------------------------------------------------- file

def streams(raw, sides=2, rate=RATE):
    """What is in the file: for each piece of it, and for each block of that, the place of both sides, its end and its samples."""
    found, at = [], 0
    try:
        while (at := _filled(raw, at)) < len(raw):
            tag, size = struct.unpack_from("<4sI", raw, at)
            require(tag == b"SCHl" and 12 <= size <= len(raw)-at, "a song without its header")
            about, blocks, says, at = tags(bytes(raw[at:at+size]), 8), [], None, at+size
            while tag != b"SCEl":
                tag, size, number = struct.unpack_from("<4s2I", raw, at)
                require(tag in (b"SCCl", b"SCDl", b"SCEl") and 8 <= size <= len(raw)-at, "a song is damaged")
                if tag == b"SCCl":
                    says = number     # How many blocks there are.
                if tag == b"SCDl":
                    places = [at+12+4*sides+place for place in struct.unpack_from(f"<{sides}I", raw, at+12)]
                    blocks.append((places, at+size, number & 0x7fffffff))
                at += size
            require(about.get(0x82, 1) == sides and about.get(0x84, RATE) == rate and 0xa0 not in about,
                    "a song of a kind that this cannot read")
            require(says in (None, len(blocks)) and sum(count for *_, count in blocks) == about.get(0x85), "a song has lost some blocks")
            found.append(blocks)
    except (IndexError, struct.error) as error:
        raise ValueError("the file with the songs is damaged") from error
    return found


def _filled(raw, at):
    """The next byte from here on that is not zero. Nothing else lies between two pieces."""
    while at < len(raw):
        there = np.flatnonzero(raw[at:at+65536])
        if len(there):
            return at+int(there[0])
        at += 65536
    return len(raw)


def frames(raw, at, end, count):
    """Where each frame for so many samples starts. Few blocks have frames of the longer kind, with samples as they are."""
    many = -(-count//SHORT)
    starts = at+FRAME*np.arange(many)
    if not many or starts[-1]+FRAME <= end and (raw[starts] != 0xee).all():
        return starts
    starts = []
    for _ in range(many):
        starts.append(at)
        require(at < end, "a song is damaged")
        at += WHOLE if raw[at] == 0xee else FRAME
    require(at <= end, "a song is damaged")
    return np.array(starts)


def steps(raw, starts):
    """The filter of each of these frames, and what it adds to that for each sample."""
    heads = raw[starts]
    plain = np.flatnonzero(heads == 0xee)
    heads[plain] = 0
    require((heads < 0x40).all(), "a song is damaged")
    pairs = raw[starts[:, None]+np.arange(1, FRAME)]
    codes = np.stack((pairs >> 4, pairs & 15), 2).reshape(-1, SHORT).astype(np.int8)
    shift = (heads & 15).astype(int)
    adds = (codes-16*(codes > 7))*np.where(shift > 12, 0, 2.**(12-shift))[:, None]
    for i in plain:                   # The two samples that the next frame needs take the place of the last two.
        last, before, *samples = struct.unpack_from(">30h", raw, starts[i]+1)
        adds[i] = *samples[:-2], before, last
    return heads >> 4, adds


def played(which, adds):
    """The samples of these frames. Each one follows from the two before it, so this cuts them into lanes, which it plays all at
    once: first to find out what comes before each lane, because a wrong start is soon forgotten, and then again."""
    count, lanes = len(adds), -(-len(adds)//LANE)
    more = lanes*LANE-count
    one, two = (np.array(filters)[np.pad(which, (0, more)).reshape(lanes, LANE).T] for filters in (LAST, BEFORE))
    adds = np.pad(adds, ((0, more), (0, 0))).reshape(lanes, LANE*SHORT).T
    start, pcm = np.zeros((2, lanes)), np.empty_like(adds)
    while True:
        last, before = start
        for i, add in enumerate(adds):
            last, before = last*one[i//SHORT]+before*two[i//SHORT]+add, last
            pcm[i] = last
        follows = np.pad([last[:-1], before[:-1]], ((0, 0), (1, 0)))
        if abs(follows-start).max() < .01:
            return pcm.T.reshape(-1)[:count*SHORT]
        start = follows


def unpacked(raw, blocks):
    """The samples of a song, with a column for each side."""
    both = []
    for which in range(len(blocks[0][0])):
        starts = [frames(raw, places[which], end, count) for places, end, count in blocks]
        both.append(played(*steps(raw, np.concatenate(starts))))
    # A block can end within a frame. The next one starts with a new frame then.
    used = np.concatenate([np.arange(-(-count//SHORT)*SHORT) < count for *_, count in blocks])
    return np.stack(both, 1)[used]


# ---------------------------------------------------------------- the game

def write(package, data):
    """Put the songs into a v19 package. Returns what each one is like."""
    root, data = Path(package).resolve(strict=True), Path(data).resolve(strict=True)
    require(not (root/songbank.FOLDER).exists(), "the package has its songs already")
    base = json.loads(local(root, "diagnostics/course.manifest.json").read_bytes())
    require(digest(local(data, visuals.STREAM).read_bytes()) == base["sha256"][visuals.STREAM],
            "select the game data that the package was built from")
    raw = np.asarray(np.memmap(local(data, FILE, MOST), np.uint8, "r"))
    found = streams(raw)[1:]
    require(len(found) == len(SONGS), "the file has other songs")
    notes = songbank.keep(root, digest(local(root, "nsfu.images.json").read_bytes()), (
        Song(unpacked(raw, blocks), title, artist, i >= MENU) for i, (blocks, (title, artist)) in enumerate(zip(found, SONGS))))
    return [dict(note, blocks=len(blocks), uneven=sum(count % SHORT > 0 for *_, count in blocks[:-1])) for note, blocks in zip(notes, found)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, type=Path, help="a v19 package with a garage")
    parser.add_argument("--data", required=True, type=Path, help="the folder with the PC game's data")
    args = parser.parse_args()
    notes = write(args.package, args.data)
    for note in notes:
        print(json.dumps(note))
    print(json.dumps(dict(songs=len(notes), minutes=round(sum(note["seconds"] for note in notes)/60, 1),
                          megabytes=round(sum(note["megabytes"] for note in notes), 1))))


if __name__ == "__main__":
    main()
