# SPDX-License-Identifier: Apache-2.0
"""The converter for the songs of the PC game, with made-up ones in a file like the game's."""
from pathlib import Path
import shutil
import struct
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"scripts"), str(ROOT/"tests")]
import pcgame
import songbank
import songs
import sounds


def noise(pcm, heard):
    """Decibels between the samples and what is wrong with a copy of them."""
    return 10*np.log10(np.mean(np.square(pcm, dtype=float))/np.mean(np.square(np.subtract(pcm, heard, dtype=float))))


class File(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as tmp:
            cls.heard = pcgame.write_songs(tmp)
            cls.raw = (Path(tmp)/songs.FILE).read_bytes()

    def read(self, raw):
        return songs.streams(np.frombuffer(raw, np.uint8))

    def test_every_sample(self):
        """The lanes that are played side by side give the same samples as one after another, also in blocks that end within a
        frame, and in frames whose samples are not packed."""
        raw = np.frombuffer(self.raw, np.uint8)
        found = songs.streams(raw)
        self.assertEqual(len(found), 1+len(songs.SONGS))
        for i, (blocks, heard) in enumerate(zip(found, self.heard)):
            with self.subTest(piece=i):
                pcm = np.trunc(np.clip(songs.unpacked(raw, blocks), -32768, 32767))
                self.assertLessEqual(abs(pcm-heard).max(), 1)  # A sample close to a whole number may fall on its other side.
                self.assertGreater((pcm == heard).mean(), .999)

    def test_lanes(self):
        """A filter that forgets slowly, and a loud start of one lane in the lane before."""
        random = np.random.default_rng(6)
        which, adds = random.integers(0, 4, 3*songs.LANE+5), random.integers(-8, 8, (3*songs.LANE+5, songs.SHORT))*64.
        which[::7] = 1
        last = before = 0.
        wanted = []
        for one, two, row in zip(np.array(sounds.LAST)[which], np.array(sounds.BEFORE)[which], adds):
            for add in row:
                last, before = last*one+before*two+add, last
                wanted.append(last)
        np.testing.assert_allclose(songs.played(which, adds), wanted, atol=1e-6)

    def test_damage(self):
        """Another kind of file, one that is cut off, and pieces that do not fit together."""
        first = self.raw.index(b"SCDl")

        def changed(at, raw):
            return self.raw[:at]+raw+self.raw[at+len(raw):]

        head = self.raw.index(b"\x82\x01\x02")  # Two sides.
        bad = {"another file": b"RIFF"+self.raw[4:], "cut off": self.raw[:-200], "a part of an unknown kind": changed(first, b"SCXl"),
               "a part with a wrong size": changed(first+4, struct.pack("<I", 1 << 30)), "one side": changed(head+2, b"\1"),
               "a lost block": changed(self.raw.index(b"SCCl")+8, struct.pack("<I", 3)),
               "other samples": changed(first+8, struct.pack("<I", 588))}
        for name, raw in bad.items():
            with self.subTest(name), self.assertRaises(ValueError):
                self.read(raw)
        blocks = self.read(self.raw)[0]
        for name, raw in (("a filter that does not exist", changed(blocks[0][0][0], b"\x47")), ("a frame outside of its block", changed(blocks[0][0][1]+15*19, b"\xee"))):
            with self.subTest(name), self.assertRaisesRegex(ValueError, "damaged"):
                songs.unpacked(np.frombuffer(raw, np.uint8), blocks)


class Package(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        _, cls.data, cls.root = pcgame.package(cls.tmp.name)
        cls.heard = pcgame.write_songs(cls.data)[1:]
        cls.notes = songs.write(cls.root, cls.data)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_the_list(self):
        """The songs have the order and the names of the game's list. The piece before them is not one of them."""
        rows = songbank.load(self.root, songbank.g.digest((self.root/"nsfu.images.json").read_bytes()))
        self.assertEqual([row["menu"] for row in rows], [False]*19+[True]*7)
        self.assertEqual((rows[2]["title"], rows[19]["artist"], rows[25]["title"]), ("OUT OF CONTROL", "LIL JON AND THE EASTSIDE BOYZ", "24'S"))
        self.assertTrue(all(max(len(row["title"]), len(row["artist"])) < 32 for row in rows))
        self.assertEqual([note["uneven"] for note in self.notes], [0]*4+[2]+[0]*21)
        for row, heard, note in zip(rows, self.heard, self.notes):
            with self.subTest(song=row["title"]):
                pcm = songbank.unpacked((self.root/songbank.FOLDER/f"{row['sha256']}.bin").read_bytes())
                self.assertLess(len(pcm)-len(heard), songbank.SAMPLES)
                self.assertFalse(pcm[len(heard)+28:].any())  # Silence follows.
                self.assertGreater(noise(heard, pcm[:len(heard)]), 25)
                self.assertGreater(-note["noise"], 25)

    def test_songs_that_were_packed_before(self):
        """Where the frames lie as in the file, hardly anything is lost."""
        self.assertGreater(min(-note["noise"] for i, note in enumerate(self.notes) if i not in (2, 4)), 40)

    def test_what_it_refuses(self):
        with self.assertRaisesRegex(ValueError, "already"):
            songs.write(self.root, self.data)
        with TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, "built from"):
            songs.write(pcgame.another(self.root, tmp), self.data)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)/"package"
            shutil.copytree(self.root, root, ignore=shutil.ignore_patterns(songbank.FOLDER))
            data = Path(tmp)/"data"
            for name in (songs.FILE, songs.visuals.STREAM):
                (data/name).parent.mkdir(parents=True)
                shutil.copyfile(self.data/name, data/name)
            raw = (data/songs.FILE).read_bytes()
            (data/songs.FILE).write_bytes(raw[:raw.rindex(b"SCHl")])
            with self.assertRaisesRegex(ValueError, "other songs"):
                songs.write(root, data)


if __name__ == "__main__":
    unittest.main()
