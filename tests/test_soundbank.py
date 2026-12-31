# SPDX-License-Identifier: Apache-2.0
"""How sounds are packed for the sound chip of board v21, and how a package keeps them."""
from dataclasses import replace
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import demo_sounds
import soundbank
from soundbank import Clip

ARM = shutil.which("clang", path=os.environ.get("BOOTHUSH_ARM_LLVM_BIN") or os.environ.get("PATH"))
RATE = 22050


def tone(f, count, height=9000, rate=RATE):
    return height*np.sin(2*np.pi*f*np.arange(count)/rate)


def noise(pcm, heard):
    """Decibels between a sound and what is wrong with a copy of it."""
    return 10*np.log10(np.mean(np.square(pcm, dtype=float))/np.mean(np.square(np.subtract(pcm, heard, dtype=float))))


class Recordings(unittest.TestCase):
    def test_a_loop_at_another_rate(self):
        """It keeps its tone and its length, and nobody hears where it starts again."""
        clip = Clip(np.concatenate((np.zeros(700), tone(210, 2100))), RATE, (700, 2800))  # Twenty turns.
        slow = soundbank.resampled(clip, 15000)
        start, end = slow.loop
        self.assertAlmostEqual((end-start)/slow.rate, 2100/RATE, delta=1e-9)
        self.assertLess(abs(slow.rate/15000-1), .001)
        turns = np.concatenate((slow.pcm[start:end], slow.pcm[start:end]))[100:]
        wanted = 9000*np.sin(2*np.pi*210*((np.arange(len(turns))+100+start)/slow.rate-700/RATE))
        self.assertGreater(noise(wanted, turns), 45)

    def test_a_sound_that_plays_once(self):
        slow = soundbank.resampled(Clip(tone(300, 4000), RATE), 12000)
        self.assertEqual((slow.loop, slow.rate), (None, 12000))
        middle = np.arange(200, len(slow.pcm)-200)
        self.assertGreater(noise(tone(300, len(slow.pcm), rate=12000)[middle], slow.pcm[middle]), 45)

    def test_a_loop_that_is_too_long_for_the_chip(self):
        """It is cut, and its end runs into its start without a step."""
        random = np.random.default_rng(1)
        rough = np.convolve(random.normal(0, 4000, 90000), np.ones(12)/12, "same")
        cut = soundbank.shortened(Clip(rough, RATE, (0, 90000)), soundbank.LONGEST)
        self.assertEqual((cut.loop, len(cut.pcm)), ((0, 65535), 65535))
        steps = abs(np.diff(rough))
        self.assertLess(abs(cut.pcm[0]-cut.pcm[-1]), np.percentile(steps, 99.9))
        np.testing.assert_array_equal(cut.pcm[9000:], rough[9000:65535])
        # Without enough samples behind the cut it takes fewer of them.
        slow = soundbank.shortened(Clip(rough[:65700], RATE, (0, 65700)), soundbank.LONGEST)
        self.assertTrue(slow.loop[1] == len(slow.pcm) <= 65535 and slow.rate < RATE)
        self.assertEqual(soundbank.shortened(Clip(rough[:70000], RATE), 65535).loop, None)

    def test_four_bits_for_a_sample(self):
        """Every list comes back as the chip plays it, also beside a longer one."""
        lists = [np.rint(tone(440, 5001)).astype(int), np.rint(tone(1300, 3000, 20000)).astype(int)]
        both = soundbank.adpcm(lists)
        for pcm, raw in zip(lists, both):
            self.assertEqual(len(raw), (len(pcm)+1)//2)
            self.assertEqual(raw, soundbank.adpcm([pcm])[0])
            self.assertGreater(noise(pcm, soundbank.played(raw, len(pcm))), 25)

    def test_loudness(self):
        """A quiet sound grows until its highest sample reaches the limit. A loud one stays as it is and has a lower level."""
        quiet, loud = Clip(tone(500, 4410, 1000), RATE), Clip(tone(500, 4410, 20000), RATE)
        grown = soundbank.leveled([quiet, Clip(tone(500, 4410, 500), RATE)], 7000)
        self.assertAlmostEqual(soundbank.loudness(grown[0]), 7000, delta=20)
        self.assertAlmostEqual(soundbank.loudness(grown[1]), 3500, delta=10)
        # What should be quieter than the others stays so.
        first, second = soundbank.leveled([loud, replace(loud, level=.5)], 7000)
        self.assertAlmostEqual(second.level/first.level, .5)
        lower, = soundbank.leveled([loud], 7000)
        self.assertIs(lower.pcm, loud.pcm)
        self.assertAlmostEqual(lower.level*soundbank.loudness(lower), 7000, delta=20)
        spike = Clip(np.concatenate((tone(500, 4410, 1000), [16000])), RATE)
        self.assertAlmostEqual(abs(soundbank.leveled([spike], 7000)[0].pcm).max(), 32000, delta=1)


class Groups(unittest.TestCase):
    clips = [Clip(tone(200, 3000), RATE, (0, 2900), speed=3000), None, Clip(tone(600, 4000), RATE, level=.5), Clip(tone(900, 1000), RATE, (100, 1000))]

    def test_what_fits_stays_as_it_is(self):
        raw, notes = soundbank.pack(self.clips, 1 << 16)
        rows = soundbank.about(raw)
        self.assertEqual([note and note["bits"] for note in notes], [16, None, 16, 16])
        self.assertEqual([(row["start"], row["end"], row["level"], row["speed"]) for row in rows],
                         [(0, 2900, 255, 12000), (0, 0, 0, 0), (4000, 4000, 128, 0), (100, 1000, 255, 0)])
        for clip, row in zip(self.clips, rows):
            if clip:
                heard = soundbank.heard(raw, row)
                np.testing.assert_array_equal(heard.pcm, np.rint(clip.pcm[:row["end"]]))
                self.assertEqual((heard.rate, heard.loop, heard.speed), (RATE, clip.loop, clip.speed))

    def test_less_room(self):
        """First the longest sound takes four bits for each sample, and the engine last. After that they lose samples."""
        for budget, bits in ((15879, [16, None, 4, 16]), (9883, [16, None, 4, 4]), (8387, [4, None, 4, 4])):
            raw, notes = soundbank.pack(self.clips, budget)
            soundbank.about(raw)
            self.assertLessEqual(len(raw), budget)
            self.assertEqual([note and note["bits"] for note in notes], bits)
        raw, notes = soundbank.pack(self.clips, 2900)
        self.assertLessEqual(len(raw), 2900)
        self.assertTrue(min(note["rate"] for note in notes if note) < RATE)
        self.assertAlmostEqual(notes[0]["seconds"], 2900/RATE, delta=.01)
        with self.assertRaisesRegex(ValueError, "too many sounds"):
            soundbank.pack(self.clips, 900)

    def test_a_damaged_group(self):
        raw, _ = soundbank.pack(self.clips, 1 << 16)
        for at, value in ((0, b"X"), (4, b"\xff"), (16, struct.pack("<I", 17)), (16, struct.pack("<I", len(raw))), (22, b"\xff\xff"), (26, b"\1")):
            with self.subTest(at=at, value=value), self.assertRaises(ValueError):
                soundbank.about(raw[:at]+value+raw[at+len(value):])


class Package(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.banks = demo_sounds.banks()
        cls.notes = soundbank.keep(cls.root, "a base", cls.banks, demo_sounds.FAMILY)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_the_made_up_sounds(self):
        """All groups are there and fit. The loops of the engines keep 16 bits."""
        index = soundbank.load(self.root, "a base")
        self.assertEqual(index["families"], demo_sounds.FAMILY)
        for name, group in soundbank.BANKS.items():
            raw = (self.root/soundbank.FOLDER/f"{index['banks'][name]}.bin").read_bytes()
            self.assertEqual(len(soundbank.about(raw)), soundbank.SOUNDS[group])
            self.assertLessEqual(len(raw), soundbank.BUDGET[group])
            if group == "engine":
                self.assertTrue(all(note["bits"] == 16 for note in self.notes[name]))
        self.assertEqual(soundbank.load(self.root/"nothing", "a base"), {})
        with self.assertRaisesRegex(ValueError, "another package"):
            soundbank.load(self.root, "another base")

    def test_what_a_package_refuses(self):
        engine = self.banks["engine 0 0"]
        lost, late = (soundbank.Engine([*(replace(clip, speed=0.) if i == 7 and still else clip for i, clip in enumerate(engine))],
                                       replace(engine.curves, speed=engine.curves.speed[::1 if still else -1])) for still in (True, False))
        for name, clips, message in (("engine 0 0", list(engine), "needs its curves"), ("engine 0 0", lost, "the speed of each loop"),
                                     ("engine 0 0", late, "out of range"), ("tyres", [None], "another number")):
            with self.subTest(name=name), TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, message):
                soundbank.keep(tmp, "", dict(self.banks, **{name: clips}), {})
        with TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, "missing"):
            soundbank.keep(tmp, "", self.banks, {"COUPE": 4})

    def test_places_in_memory(self):
        """Every group has room for the largest one of its kind, in whole sectors."""
        sizes = dict.fromkeys(soundbank.BANKS, 5000)
        first, *others = places = soundbank.places(dict(sizes, common=2048, rivals=2049))
        self.assertEqual((first, others[0]-first, others[1]-others[0], others[2]-others[1]), (soundbank.AT["FIRST"], 2048, 4096, 6144))
        with self.assertRaisesRegex(ValueError, "do not fit"):
            soundbank.places(dict(sizes, common=2 << 20))
        self.assertEqual(sum(map(lambda size: -(-size//2048)*2048, soundbank.BUDGET.values()))+soundbank.AT["FIRST"] <= soundbank.AT["END"], True)
        rows = {name: (100+i, 3) for i, name in enumerate(soundbank.BANKS)}
        magic, target, *words = soundbank.LISTED.unpack(soundbank.listed(dict(families={"COUPE": 2}), rows, dict(sizes, common=2048, rivals=2049), ["HATCH", "COUPE"], 4))
        self.assertEqual((magic, target, words[:5]), (b"NHA1", 4, places))
        self.assertEqual((words[5:9], words[53:]), ([100, 3, 101, 3], [0, 2, *[0]*22]))


@unittest.skipUnless(shutil.which("clang") or shutil.which("cc"), "requires a C compiler")
class Blend(unittest.TestCase):
    """What the sound chip does with the eight loops of an engine. The word has its speed, the throttle and the level."""
    @classmethod
    def setUpClass(cls):
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.folder = Path(folder.name)
        cls.curves = soundbank.usual(7600, .2)
        cls.loops = [Clip(tone(200, 3000), RATE, (0, 3000), speed=speed) for speed in (1900, 3800, 1900, 3800, 1900, 3800, 950, 3700)]
        (cls.folder/"curves").write_bytes(soundbank.blended(cls.curves, cls.loops))
        cc = shutil.which("clang", path=os.environ.get("BOOTHUSH_ARM_LLVM_BIN")) or shutil.which("cc")
        subprocess.run([cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", ROOT/"tests/voices.c", "-o", cls.folder/"voices"], check=True, timeout=60)

    def blend(self, words):
        """The level and the pitch of each loop, both 1 as recorded."""
        run = subprocess.run([self.folder/"voices", self.folder/"curves"], input="\n".join(map(str, words)), capture_output=True, text=True, check=True, timeout=20)
        found = np.array(run.stdout.split(), float).reshape(len(words), 8, 2)
        return found[..., 0]/65535, found[..., 1]/16384

    def test_the_curves(self):
        """Every loop has the level that the curves and the pedal give it, and the pitch at which it turns as fast as the engine."""
        speeds, pedals = np.arange(0, 65536, 257), (0, 40, 128, 255)
        level, pitch = self.blend([speed | gas << 16 | 255 << 24 for gas in pedals for speed in speeds])
        level, pitch = level.reshape(len(pedals), -1, 2, 2, 2), pitch.reshape(len(pedals), -1, 2, 2, 2)
        at = np.linspace(0, 1, soundbank.POINTS)
        turns = np.interp(speeds/65536, at, self.curves.speed)
        for i, gas in enumerate(pedals):
            for side in (0, 1):
                for pair in (0, 1):
                    loud, slow = (np.interp(speeds/65536, at, part[side, pair]) for part in (self.curves.loud, self.curves.slow))
                    share = np.sin(np.pi/2*(gas if pair else 255-gas)/255)
                    for fast, part in enumerate((np.sin(np.pi/2*slow), np.cos(np.pi/2*slow))):
                        with self.subTest(gas=gas, side=side, pair=pair, fast=fast):
                            np.testing.assert_allclose(level[i, :, side, pair, fast], loud*share*part, atol=.008)
                            heard = level[i, :, side, pair, fast] > .02
                            wanted = turns/self.loops[4*side+2*pair+fast].speed
                            np.testing.assert_allclose(pitch[i, heard, side, pair, fast], wanted[heard], rtol=.006)

    def test_the_whole_is_as_loud_as_its_parts(self):
        """The pedal and the speed only move the sound from loop to loop. So the power of all of them is that of the curves."""
        words = [speed | gas << 16 | 255 << 24 for gas in range(0, 256, 15) for speed in range(20000, 40000, 499)]
        level, _ = self.blend(words)
        speed, gas = np.array(words) & 0xffff, (np.array(words) >> 16 & 255)/255
        for side in (0, 1):
            first, second = (np.interp(speed/65536, np.linspace(0, 1, soundbank.POINTS), curve) for curve in self.curves.loud[side])
            wanted = np.hypot(first*np.cos(np.pi/2*gas), second*np.sin(np.pi/2*gas))
            np.testing.assert_allclose(np.sqrt(np.square(level[:, 4*side:4*side+4]).sum(1)), wanted, atol=.008)

    def test_silence(self):
        level, pitch = self.blend([30000 | 255 << 16, 30000 | 255 << 16 | 128 << 24, 30000 | 255 << 16 | 255 << 24])
        self.assertFalse(level[0].any() or pitch[0].any())
        np.testing.assert_allclose(level[1], level[2]*128/255, atol=.002)
        np.testing.assert_array_equal(pitch[1], pitch[2])


@unittest.skipUnless(ARM, "needs the ARM compiler")
class Program(unittest.TestCase):
    def test_the_bass_of_the_tune(self):
        """The registers for the chip give the pitches and the volumes of the table that music.py wrote for the older boards."""
        table, notes = bytearray(0x3000), {3: ((55, 255), (110, 120)), 255: ((1760, 30), (82, 0))}
        for tick, voices in notes.items():
            for voice, (pitch, volume) in enumerate(voices):
                struct.pack_into("<2H", table, 0x1000+16*tick+4*voice, pitch, 0x8000 | volume)
        raw = soundbank.program(bytes(table), 2.)
        self.assertEqual(len(raw), soundbank.AT["WAVES"]+4*soundbank.WAVE)
        for tick in (0, 3, 255):
            for voice, (pitch, volume) in enumerate(notes.get(tick, ((0, 0), (0, 0)))):
                step, level = struct.unpack_from("<2H", raw, soundbank.AT["BASS"]+8*tick+4*voice)
                octave = (step >> 11 ^ 8)-8
                if not volume:
                    self.assertEqual(level >> 8, 255)
                    continue
                self.assertAlmostEqual(soundbank.CHIP*2**octave*(1+(step & 1023)/1024)/soundbank.WAVE/pitch, 1, delta=.001)
                self.assertAlmostEqual(2**(-(level >> 8)/16)/(2*volume*6.5/32768), 1, delta=.035)


if __name__ == "__main__":
    unittest.main()
