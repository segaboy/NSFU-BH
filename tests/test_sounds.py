# SPDX-License-Identifier: Apache-2.0
"""The converter for the sounds of the PC game, with made-up ones in files like the game's."""
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"scripts"), str(ROOT/"tests")]
import demo_sounds
import pcgame
import soundbank
from soundbank import Clip
import sounds

RATE = 22050


class Banks(unittest.TestCase):
    def test_the_header_of_a_sound(self):
        """Values have the highest byte first and a sign, but four bytes are a plain number. Tags without a value and long texts are passed over."""
        head = b"PT\0\0"+b"\xfc\xfd\xfe"+b"\x84\2\xac\x44"+b"\x85\3\1\0\0"+b"\x86\1\xff"+b"\x88\4\x80\0\0\1"+b"\x8a\xff\0\0\0\6abcdef"+b"\xa0\1\x0a\xff"
        self.assertEqual(sounds.tags(b"??"+head, 2), {0x84: 0xac44-0x10000, 0x85: 0x10000, 0x86: -1, 0x88: 0x80000001, 0xa0: 10})
        for raw in (b"XX\0\0\xff", head[:-3], b"PT\0\0\x85\xff\0\0\1\0ab\xff"):
            with self.subTest(raw=raw), self.assertRaises((ValueError, IndexError)):
                sounds.tags(raw, 0)

    def test_four_bits_for_a_sample(self):
        """By hand: a frame without a filter, one that follows the last sample, and one with samples as they are."""
        plain = bytes([0x04, 0x17, 0x8f])+bytes(12)      # Steps of 256: 1, 7, -8, -1, and then silence.
        follows = bytes([0x1c, 0x10])+bytes(13)          # Steps of 1 on top of 15/16 of the sample before.
        whole = b"\xee"+struct.pack(">30h", 160, -320, *range(28))
        pcm = sounds.unpacked(plain+whole+follows, 0, 84)
        self.assertEqual(pcm[:5].tolist(), [256, 1792, -2048, -256, 0])
        self.assertEqual(pcm[28:56].tolist(), [*range(26), -320, 160])
        self.assertEqual(pcm[56:59].tolist(), [151, 141, 132])  # 151, 141.56 and 132.7 without their fractions.
        loud = bytes([0x20, *[0x77]*14])
        self.assertEqual(sounds.unpacked(loud, 0, 28).max(), 32767)
        for raw in (plain[:9], bytes([0x54, *bytes(14)])):
            with self.subTest(raw=raw), self.assertRaises((ValueError, IndexError)):
                sounds.unpacked(raw, 0, 28)

    def test_a_bank(self):
        """Both ways to store samples, an empty place, and a loop whose last sample the file names."""
        random = np.random.default_rng(3)
        smooth = np.rint(8000*np.sin(np.arange(1500)/9)+random.normal(0, 60, 1500))
        raw = pcgame.sound_bank([Clip(smooth, RATE, (100, 1400)), None, Clip(smooth, 44100)], small=(3,))
        first, third = sounds.bank(raw, (1, 3))
        self.assertEqual((first.rate, first.loop, third.rate, third.loop), (RATE, (100, 1400), 44100, None))
        np.testing.assert_array_equal(first.pcm, smooth)
        self.assertGreater(10*np.log10(np.mean(smooth**2)/np.mean((third.pcm-smooth)**2)), 30)
        self.assertEqual((sounds.looped(third).loop, sounds.looped(first).loop, sounds.once(first).loop), ((0, 1500), (100, 1400), None))
        damaged = bytearray(raw)
        damaged[0x30+0x5c+0x14+4] = 0xff                  # Where the header of the first sound lies.
        for name, bad, places in (("cut off", raw[:-1], (1,)), ("another file", b"RIFF"+raw[4:], (1,)), ("no such sound", raw, (4,)),
                                  ("a header elsewhere", bytes(damaged), (1,)), ("empty", raw, (2,))):
            with self.subTest(name), self.assertRaises(ValueError):
                sounds.bank(bad, places)


class Speeds(unittest.TestCase):
    def test_engines_with_known_speeds(self):
        """The speed of each loop, within one percent, for engines whose cylinders are more or less alike."""
        random = np.random.default_rng(8)
        for cylinders, unlike, turns in ((4, .05, (1000, 2300, 4100, 6900)), (4, .3, (1500, 2500, 3900, 5800)), (6, .1, (900, 1900, 3300, 5200))):
            with self.subTest(cylinders=cylinders, unlike=unlike):
                loops = [[demo_sounds.motor(random, cylinders, unlike, speed, 1, exhaust) for speed in turns] for exhaust in (False, True)]
                (engine, exhaust, sure), = often = sounds.speeds(loops)
                wanted = [loop.speed*cylinders/120 for loop in loops[0]]
                np.testing.assert_allclose((engine, exhaust), (wanted, wanted), rtol=.01)
                self.assertGreater(sure, 0)
                count, fits = sounds.cylinders([loops], often)
                self.assertEqual((count, max(fits, key=fits.get)), (cylinders, cylinders))

    def test_engines_on_one_note(self):
        """The game has the loops of an engine on one note. Each of them keeps its octave, also beside other recordings with others."""
        random, (cylinders, turns) = np.random.default_rng(10), pcgame.TUNED
        octaves = (1, 2, 1, 2), (1, 2, 2, 2)
        recordings = [[pcgame.tuned(random, level, exhaust, which) for exhaust in (False, True)] for level, which in enumerate(octaves)]
        often = sounds.speeds(*recordings)
        for (engine, exhaust, sure), which in zip(often, octaves, strict=True):
            np.testing.assert_allclose((engine, exhaust), [np.array(which)*turns*cylinders/120]*2, rtol=.01)
            self.assertGreater(sure, 0)
        self.assertEqual(sounds.cylinders(recordings, often)[0], cylinders)

    def test_eight_cylinders(self):
        """The sound says it where every number would be likely by its speed. If a loop is too short for that, the speed decides."""
        random = np.random.default_rng(9)
        loops = [[demo_sounds.motor(random, 8, .2, speed, 1, exhaust) for speed in (1000, 2100, 3400, 4700)] for exhaust in (False, True)]
        wanted = [loop.speed*8/120 for loop in loops[0]]
        count, fits = sounds.cylinders([loops], [(wanted, wanted, 1.)])
        self.assertEqual((count, max(fits, key=fits.get)), (8, 8))
        for fastest, expected in ((140., 4), (200., 4), (300., 6), (480., 8)):
            with self.subTest(fastest=fastest):
                self.assertEqual(sounds.cylinders([[[Clip(np.arange(50), RATE, (0, 50))], []]], [([fastest], [], 1.)])[0], expected)

    def test_the_recordings_of_an_engine_agree(self):
        """One that also fits with a loop at twice its speed follows the others. If it fits much better there, it stays."""
        steps = np.array([(150, 246), (250, 250), (330, 330), (390, 390)])   # Two sets, the second with a loop an octave higher.
        for better, stays in ((.5, 0), (4., 1)):
            heard = [lambda note, twins, fit=fit: (steps, steps, fit-9*note) for fit in [np.diag((9., 5.))]*3+[np.diag((9., 9.+better))]]
            with self.subTest(better=better), mock.patch.object(sounds, "listen", side_effect=heard), \
                    mock.patch.object(sounds, "repeats", return_value=lambda often: 0):
                found = sounds.speeds(*[[[None]*4]*2]*4)
            for row, which in zip(found, (0, 0, 0, stays), strict=True):
                np.testing.assert_allclose(row[:2], [sounds.scale(steps[:, which])]*2, rtol=.01)

    def test_the_order_of_the_loops(self):
        """The slowest one comes first. Of two with nearly the same speed the louder one is enough."""
        loops = [Clip(np.ones(9)*i, RATE, (0, 9)) for i in range(4)]
        for ignitions, expected in (((200, 50, 103, 100), [(1, 1500), (3, 3000), (0, 6000)]), ((200, 50, 100, 103), [(1, 1500), (3, 3090), (0, 6000)])):
            with self.subTest(ignitions=ignitions):
                found = sounds.ladder(loops, ignitions, 4)
                self.assertEqual([(loop.pcm[0], loop.speed) for loop in found], expected)


class Package(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        _, cls.data, cls.root = pcgame.package(cls.tmp.name)
        cls.made = pcgame.write_sounds(cls.data)
        cls.found, cls.notes = sounds.write(cls.root, cls.data)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_sound_has_its_place(self):
        """The groups hold the recordings of the files, sample by sample, and the tones come from the places that the game plays."""
        self.assertEqual(set(self.found), set(soundbank.BANKS))
        for name, clips in self.found.items():
            for i, (clip, made) in enumerate(zip(clips, self.made[name], strict=True)):
                with self.subTest(bank=name, sound=i):
                    if made is None:
                        self.assertIsNone(clip)
                        continue
                    self.assertEqual((clip.rate, clip.loop), (made.rate, made.loop))
                    self.assertAlmostEqual(clip.level*soundbank.loudness(clip)/(made.level*soundbank.loudness(made)), 1, delta=.08)
                    if name == "common" and i in (2, 6):
                        continue                          # These two are packed.
                    np.testing.assert_allclose(clip.pcm*soundbank.loudness(made)/soundbank.loudness(clip), made.pcm, atol=2)
        index = soundbank.load(self.root, sounds.digest((self.root/"nsfu.images.json").read_bytes()))
        self.assertEqual(index["families"], {pcgame.CAR: sounds.ENGINES[1]})  # The second car of the list.

    def test_the_loops_of_an_engine(self):
        """They are in the order of their speeds, which nobody wrote down. The last engine has only two of them for each side."""
        for family, cylinders in enumerate([engine[0] for engine in demo_sounds.ENGINES[:3]]+[pcgame.TUNED[0]]):
            for level in range(4):
                name = f"engine {family} {level}"
                self.assertEqual(self.notes[name]["cylinders"], cylinders)
                for side in (slice(0, 4), slice(4, 8)):
                    found, made = ([clip.speed for clip in clips[name][side] if clip] for clips in (self.found, self.made))
                    self.assertEqual(len(made), 4 if family < 3 else 2)
                    np.testing.assert_allclose(found, made, rtol=.01)

    def test_pictures(self):
        loops = [(loop, 4) for loop in self.found["engine 0 0"][:8]]
        picture = np.asarray(sounds.sheet(loops))
        self.assertEqual(picture.shape, (8*90, 2*sounds.SPAN, 3))
        self.assertTrue((picture == 0).all(2).any())

    def test_what_it_refuses(self):
        with self.assertRaisesRegex(ValueError, "already"):
            sounds.write(self.root, self.data)
        with TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, "built from"):
            sounds.write(pcgame.another(self.root, tmp), self.data)


if __name__ == "__main__":
    unittest.main()
