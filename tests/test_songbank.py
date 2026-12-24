# SPDX-License-Identifier: Apache-2.0
"""How songs are packed for the disc of board v21, and how a package keeps them."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import demo_songs
import songbank
from songbank import RATE, SAMPLES, SECTOR, Song

CC = shutil.which("clang", path=os.environ.get("BOOTHUSH_ARM_LLVM_BIN") or os.environ.get("PATH")) or shutil.which("cc")
RANDOM = np.random.default_rng(2)


def music(count):
    """Chords and noise, with something else on each side."""
    t = np.arange(count)/RATE
    return np.stack([sum(2500*np.sin(2*np.pi*f*t+f) for f in chord)+RANDOM.normal(0, 200, count) for chord in ((110, 277, 1320), (82, 660, 2093))], 1)


def noise(pcm, heard):
    """Decibels between the samples and what is wrong with a copy of them."""
    return 10*np.log10(np.mean(np.square(pcm, dtype=float))/np.mean(np.square(np.subtract(pcm, heard, dtype=float))))


SQUARE = np.tile([[32767, -32768]]*40+[[-32768, 32767]]*40, (60, 1))


class Sectors(unittest.TestCase):
    def test_a_song_comes_back(self):
        """Silence follows up to the end of its last sector."""
        pcm = music(5*SAMPLES-700)
        raw = songbank.packed(pcm)
        self.assertEqual(len(raw), 5*SECTOR)
        heard = songbank.unpacked(raw)
        self.assertGreater(noise(pcm, heard[:len(pcm)]), 28)
        self.assertFalse(heard[len(pcm)+songbank.FRAME:].any())
        self.assertFalse(songbank.unpacked(songbank.packed(np.zeros((3000, 2)))).any())

    def test_a_song_that_was_packed_before(self):
        """Its frames lie in the same places, so hardly anything is lost."""
        once = songbank.unpacked(songbank.packed(music(4*SAMPLES)))
        self.assertGreater(noise(once, songbank.unpacked(songbank.packed(once))), 45)

    def test_the_loudest_sound(self):
        """No sample turns around where it is too loud."""
        heard = songbank.unpacked(songbank.packed(SQUARE))
        self.assertTrue((np.sign(heard[:len(SQUARE)]) == np.sign(SQUARE)).all())

    def test_every_sector_alone(self):
        raw = songbank.packed(music(6*SAMPLES))
        whole = songbank.unpacked(raw)
        for i in range(6):
            np.testing.assert_array_equal(songbank.unpacked(raw[i*SECTOR:(i+1)*SECTOR]), whole[i*SAMPLES:(i+1)*SAMPLES])

    def test_damage(self):
        raw = songbank.packed(music(SAMPLES))
        for name, bad in (("nothing", b""), ("cut off", raw[:-1]), ("a filter that does not exist", raw[:8]+b"\x40"+raw[9:]),
                          ("a step that does not exist", raw[:8]+b"\x0d"+raw[9:])):
            with self.subTest(name), self.assertRaises(ValueError):
                songbank.unpacked(bad)

    @unittest.skipUnless(CC, "requires a C compiler")
    def test_the_program_of_the_board(self):
        """src/xa.h unpacks to the same samples, to the last bit."""
        rough = RANDOM.normal(0, 14000, (7*SAMPLES, 2))
        raw = b"".join(map(songbank.packed, (music(9*SAMPLES), SQUARE, rough, np.zeros((SAMPLES, 2)))))
        with TemporaryDirectory() as tmp:
            exe = Path(tmp)/"song.exe"
            subprocess.run([CC, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", ROOT/"tests/song.c", "-o", exe], check=True, capture_output=True)
            heard = subprocess.run([exe], input=raw, check=True, capture_output=True).stdout
        np.testing.assert_array_equal(np.frombuffer(heard, "<i2").reshape(-1, 2), songbank.unpacked(raw))


class Package(unittest.TestCase):
    songs = [Song(music(3000), "First & Last", "Nobody"), Song(4*music(2500), "Loud", "Somebody (Else)", True)]

    def test_what_a_package_keeps(self):
        with TemporaryDirectory() as tmp:
            notes = songbank.keep(tmp, "a base", iter(self.songs))
            rows = songbank.load(tmp, "a base")
            self.assertEqual([(row["title"], row["artist"], row["menu"]) for row in rows],
                             [("FIRST AND LAST", "NOBODY", False), ("LOUD", "SOMEBODY (ELSE)", True)])
            for row, song in zip(rows, self.songs):
                raw = (Path(tmp)/songbank.FOLDER/f"{row['sha256']}.bin").read_bytes()
                self.assertEqual(raw, songbank.packed(song.pcm))
                self.assertAlmostEqual(row["level"], min(1, songbank.LOUD/songbank.loudness(song.pcm)), delta=.001)
            self.assertEqual([note["seconds"] for note in notes], [.1, .1])
            with self.assertRaisesRegex(ValueError, "another package"):
                songbank.load(tmp, "another base")
        self.assertEqual(songbank.load(ROOT/"tests", "a base"), [])

    def test_what_a_package_refuses(self):
        first, second = self.songs
        for name, made, message in (("order", [second, first], "come last"), ("nothing", [], "no songs"), ("too many", [first]*(songbank.MOST+1), "no room"),
                                    ("a letter", [Song(first.pcm, "Caf\u00e9", "Nobody")], "other letters"),
                                    ("a long name", [Song(first.pcm, "One", "N"*songbank.ARTIST)], "other letters")):
            with self.subTest(name), TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, message):
                songbank.keep(tmp, "", made)

    def test_loudness(self):
        """It is that of the loud parts, so a quiet start does not matter."""
        pcm = np.concatenate((np.zeros((10*RATE, 2)), np.full((10*RATE, 2), 3000)))
        self.assertAlmostEqual(songbank.loudness(pcm), 3000, delta=1)


class Demo(unittest.TestCase):
    def test_the_made_up_songs(self):
        """The first one is heard on both sides, stays below the limit and never lasts too long."""
        song = next(iter(demo_songs.songs()))
        self.assertFalse(song.menu)
        self.assertTrue(30 < len(song.pcm)/RATE < 90)
        self.assertLess(abs(song.pcm).max(), 32768)
        self.assertLess(abs(np.log2(np.std(song.pcm[:, 0])/np.std(song.pcm[:, 1]))), .5)
        self.assertGreater(np.std(song.pcm[:, 0]-song.pcm[:, 1])/np.std(song.pcm), .1)


if __name__ == "__main__":
    unittest.main()
