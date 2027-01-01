# SPDX-License-Identifier: Apache-2.0
"""Say what a machine can hear in the sounds of the PC game, to choose those that are still missing here.

Prints a line for each bank and each file of streams: the place of every sound, how many seconds it takes, whether it goes round, how
loud it is in decibels below the loudest possible, around how many hertz it lies, and by how many decibels its loudness goes up and
down. Nothing is written. The list describes private files, so keep it private too.
"""
import argparse
import json
from pathlib import Path

import numpy as np

import songs
import sounds

STREAMED = 24000     # Samples in a second of all streams but the music and the speech.
PIECE = .1           # Seconds over which this measures how loud a sound is.


def heard(pcm, rate, loop=None):
    """Seconds, kind, loudness, pitch and swing of some samples. Of a loop only what comes again counts."""
    pcm = np.asarray(pcm, float)
    pcm = (pcm if pcm.ndim == 1 else pcm.mean(1))[slice(*loop) if loop else slice(None)]
    power, wide = np.square(pcm), max(1, round(PIECE*rate))
    pieces = np.array([part.mean() for part in np.array_split(power, max(1, len(pcm)//wide))])
    level = 10*np.log10(np.maximum(pieces, 1)/2**30)
    strength = np.square(np.abs(np.fft.rfft(pcm*np.hanning(len(pcm)))))
    pitch = (strength*np.fft.rfftfreq(len(pcm), 1/rate)).sum()/max(strength.sum(), 1e-9)
    return [round(len(pcm)/rate, 2), "loop" if loop else "once", round(float(10*np.log10(max(power.mean(), 1)/2**30)), 1), int(round(pitch, -1)),
            round(float(level.std()), 1)]


def banks(folder):
    for path in sorted(folder.rglob("*.abk")):
        try:
            raw = path.read_bytes()
            places = sounds.filled(raw)
            clips = sounds.bank(raw, places) if places else []
            yield path, {place: heard(clip.pcm, clip.rate, clip.loop) for place, clip in zip(places, clips)}
        except (ValueError, IndexError, KeyError) as error:
            yield path, str(error)


def streams(folder, most):
    """The first seconds of each stream."""
    for path in sorted(folder.rglob("*.ast")):
        raw = np.asarray(np.memmap(path, np.uint8, "r"))
        for sides, rate in ((2, songs.RATE), (2, STREAMED), (1, songs.RATE), (1, STREAMED)):
            try:
                found = songs.streams(raw, sides, rate)
            except ValueError as error:
                trouble = str(error)
                continue
            rows = {}
            for i, blocks in enumerate(found):
                whole, some, count = sum(count for *_, count in blocks), [], 0
                for block in blocks:
                    if count < most*rate:
                        some.append(block)
                        count += block[-1]
                rows[i] = [round(whole/rate, 2), *heard(songs.unpacked(raw, some), rate)[1:]]
            yield path, dict(sides=sides, rate=rate, streams=rows)
            break
        else:
            yield path, trouble


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path, help="the folder with the PC game's data")
    parser.add_argument("--seconds", type=int, default=10, help="listen to so much of each stream")
    parser.add_argument("--banks", action="store_true", help="leave out the streams")
    args = parser.parse_args()
    folder = args.data.resolve(strict=True)
    for path, about in (*banks(folder), *(() if args.banks else streams(folder, args.seconds))):
        print(json.dumps({"file": path.relative_to(folder).as_posix(), "heard": about}), flush=True)


if __name__ == "__main__":
    main()
