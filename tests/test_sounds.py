# SPDX-License-Identifier: Apache-2.0
"""The converter for the sounds of the PC game, with made-up ones in files like the game's."""
from dataclasses import replace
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
        for cylinders, unlike, slow in ((4, .05, 2300), (4, .3, 1900), (6, .08, 2450), (6, .2, 1800), (8, .2, 2100)):
            with self.subTest(cylinders=cylinders, unlike=unlike), mock.patch.object(demo_sounds, "ENGINES", ((cylinders, unlike, slow, 8000),)):
                recordings = [demo_sounds.motors(random, 0, level) for level in range(2)]
                often = sounds.ignitions(*recordings)
                for loops, (engine, exhaust, sure) in zip(recordings, often, strict=True):
                    wanted = [loop.speed*cylinders/120 for loop in loops[0]]
                    np.testing.assert_allclose((engine, exhaust), (wanted, wanted), rtol=.01)
                    self.assertGreater(sure, .2)
                count, fits = sounds.cylinders(recordings, often)
                self.assertEqual((count, max(fits, key=fits.get)), (cylinders, cylinders))

    def test_loops_with_other_rates(self):
        """The game has loops that somebody recorded at other speeds, until they played the same note."""
        random, (cylinders, turns) = np.random.default_rng(10), pcgame.TUNED
        recordings = [[pcgame.tuned(random, level, exhaust) for exhaust in (False, True)] for level in range(2)]
        often = sounds.ignitions(*recordings)
        for engine, exhaust, sure in often:
            np.testing.assert_allclose((engine, exhaust), [np.array((1, 2, 1, 2))*turns*cylinders/120]*2, rtol=.01)
            self.assertGreater(sure, .5)
        self.assertEqual(sounds.cylinders(recordings, often)[0], cylinders)

    def test_the_loops_of_an_engine_agree(self):
        """One that would fit better an octave higher follows the others."""
        def near(*steps):
            return lambda f: np.max([height-abs(sounds.OCTAVE*np.log2(f/sounds.scale(step)))/99 for step, height in steps], 0)
        usual, lone = (near((200, 1.), (296, .9)), near((296, 1.))), (near((200, .5), (296, 1.)), near((296, 1.)))
        with mock.patch.object(sounds, "repeats", side_effect=[*usual*3, *lone]):
            (engine, exhaust, _), = sounds.ignitions([[None]*4]*2)
        for side in (engine, exhaust):
            np.testing.assert_allclose(side, sounds.scale([200, 296]*2), rtol=1e-3)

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


class Curves(unittest.TestCase):
    """The tables in front of the sounds of an engine."""
    curves = soundbank.usual(7600)

    def side(self, number, slow=1900., loud=(9, 6, 9, 1), **more):
        code = pcgame.engine_code(replace(self.curves, loud=self.curves.loud[number], slow=self.curves.slow[number]), slow, loud, **more)
        return sounds.tables(pcgame.sound_bank([None], code=code))

    def test_where_they_are(self):
        """They describe themselves, so it does not matter what stands in front of them, or how many bytes a value has."""
        plain = self.side(0)
        self.assertEqual([(len(values), most) for most, values in plain], sounds.TABLES)
        self.assertEqual(plain[0][1].tolist(), [9, 6, 9, 1])
        for small, room in (((0,), 1), ((1,), 5), ((0, 1), 100)):
            with self.subTest(small=small, room=room):
                found = self.side(0, small=small, room=room)
                self.assertEqual([values.itemsize for _, values in found], [2]*5+[1 if i in small else 2 for i in range(2)]+[2, 2, 1, 1])
                for (_, values), (_, other) in zip(found, plain, strict=True):
                    np.testing.assert_array_equal(values, other)
        self.assertEqual(sounds.tables(pcgame.sound_bank([None])), [])

    def test_what_they_say(self):
        """The curves come back, each side with its own. The table for the speed counts from the first loop."""
        curves, loud, speeds = sounds.blend([self.side(0), self.side(1)], np.array([[1900., 3800., 1900., 3800.]]*2))
        np.testing.assert_allclose(curves.speed[1:], self.curves.speed[1:], rtol=.01)
        np.testing.assert_allclose(curves.loud, self.curves.loud, atol=.01)
        np.testing.assert_allclose(curves.slow, self.curves.slow, atol=.02)
        np.testing.assert_allclose(loud, [[1, 6/9, 1, .25]]*2)
        self.assertEqual(speeds.tolist(), [[1900, 3800, 1900, 3800]]*2)

    def test_the_right_octave(self):
        """Who hears the loops an octave too low or too high finds the same engine, because its redline is where that of a car is."""
        sides = [self.side(0), self.side(1)]
        for octave in (.5, 1., 2.):
            with self.subTest(octave=octave):
                curves, _, speeds = sounds.blend(sides, octave*np.array([[1900., 3800., 1900., 3800.]]*2))
                self.assertAlmostEqual(curves.speed[-1], 7600, delta=5)
                self.assertEqual(speeds[0].tolist(), [1900, 3800, 1900, 3800])

    def test_a_bank_without_them(self):
        heard = np.array([[1900., 3800., 1900., 3800.]]*2)
        for sides in ([[], []], [self.side(0), self.side(1)[:-1]]):
            curves, loud, speeds = sounds.blend(sides, heard)
            self.assertIsNone(curves)
            self.assertEqual((loud.tolist(), speeds.tolist()), ([[1]*4]*2, heard.tolist()))

    def test_how_loud_the_loops_are(self):
        for values, expected in (((0, 1, 2, 3), [1]*4), ((1, 2, 3, 4), [1]*4), ((0, 0, 0, 0), [1]*4), ((800, 400, 100, 0), [1, .5, .25, .25])):
            with self.subTest(values=values):
                self.assertEqual(sounds.balance(np.array(values)).tolist(), expected)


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
        """This finds their speeds, which nobody wrote down, and the curves that blend them."""
        for family, cylinders in enumerate([engine[0] for engine in demo_sounds.ENGINES[:3]]+[pcgame.TUNED[0]]):
            for level in range(4):
                name = f"engine {family} {level}"
                found, made, notes = self.found[name], self.made[name], self.notes[name]
                with self.subTest(name):
                    self.assertEqual((notes["cylinders"], notes["curves"]), (cylinders, True))
                    self.assertEqual(notes["balance"], [[1]*4 if family < 3 else [1, .7, .8, .25]]*2)
                    np.testing.assert_allclose([clip.speed for clip in found[:8]], [clip.speed for clip in made[:8]], rtol=.01)
                    np.testing.assert_allclose(found.curves.speed[1:], made.curves.speed[1:], rtol=.015)
                    np.testing.assert_allclose(found.curves.loud, made.curves.loud, atol=.01)
                    np.testing.assert_allclose(found.curves.slow, made.curves.slow, atol=.02)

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
