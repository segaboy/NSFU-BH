# SPDX-License-Identifier: Apache-2.0
"""The converter for the movies of the PC game, with made-up ones in files like the game's."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"scripts"), str(ROOT/"tests")]
import moviebank
import movies
import pcgame
import songbank


class Names(unittest.TestCase):
    def test_the_languages(self):
        """The same movie has the same plain name in every language."""
        for name, *others in (("logo", "logo_eng", "logo_ger", "LOGO_SWE"), ("thxlogo", "THX_logo", "thx_logo"), ("e3title", "e3_title"),
                              ("02fans", "02_FAN_S", "GR02FANs", "FR02FANS"), ("02fane", "02_FAN_E", "GR02FANe"), ("05eng", "05_ENG", "SP05_ENG", "GR05_ENG"),
                              ("drag", "drag", "ger_drag", "GRdrag"), ("drift", "drift", "GR_DRIFT"), ("naboot", "na_boot"), ("psa", "psa")):
            for other in others:
                with self.subTest(other):
                    self.assertEqual(movies.plain(other), name)

    def test_the_order(self):
        """What plays at the start comes first, then the story with the shop behind its beginning, the lessons, and what nobody asks for."""
        scenes = {"06sam": [(7, "lost"), (9, "lost")], "05eng": [(7, "before")], "02fans": [(0, "won")], "01day": [(0, "before")], "03no": [(8, "won")]}
        names = "02fane 02fans 01day 04gums 05eng 06sam drag drift e3title logo thxlogo".split()
        rows = movies.plan(names, scenes, {0: "The First One", 7: "Noodles"})
        self.assertEqual([row[0] for row in rows], "logo thxlogo e3title 01day 02fans 04gums 05eng 06sam drag drift 02fane".split())
        self.assertEqual([row[2] for row in rows], ["start"]*3+["", "", "shop", "", "", "drag", "drift", ""])
        self.assertEqual([row[1] for row in rows], ["EA logo", "THX logo", "Title movie", "The First One", "The First One", "The garage",
                                                    "Noodles", "Noodles", "Drag racing", "Drifting", None])
        self.assertEqual(rows[7][3], ((7, "lost"), (9, "lost")))
        # The North American game starts with others.
        rows = movies.plan(["psa", "na", "naboot", "e3title", "logo"], {}, {})
        self.assertEqual([(row[0], row[2]) for row in rows], [("naboot", "start"), ("psa", "start"), ("e3title", "start"), ("logo", ""), ("na", "")])


@unittest.skipUnless(shutil.which("ffmpeg"), "requires FFmpeg")
class Package(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        _, cls.data, cls.root = pcgame.package(tmp.name)
        cls.films = pcgame.write_movies(cls.data, cls.root)
        cls.notes, cls.missing = movies.write(cls.root, cls.data)
        cls.index = moviebank.load(cls.root, sha256((cls.root/"nsfu.images.json").read_bytes()).hexdigest())
        cls.rows = {note["file"].split(".")[0]: row for note, row in zip(cls.notes, cls.index["movies"])}

    def file(self, name):
        return (self.root/moviebank.FOLDER/f"{name}.bin").read_bytes()

    def test_the_list(self):
        self.assertEqual([note["file"] for note in self.notes], [f"{name}.mad" for name in (
            "logo_ger THX_logo e3_title GR01_DAY GR02FANs GR04GUMs GR05_ENG GR06_SAM GR07_GOD ger_drag GR_DRIFT GR02FANe").split()])
        self.assertEqual((self.index["intro"], self.index["first"]), (3, [6, 10, 11]))
        self.assertEqual(self.index["scenes"], [[0, 4, 5, 0], [7, 7, 0, 8], [9, 0, 9, 8]])
        self.assertEqual([row["title"] for row in self.index["movies"]][3:9],
                         ["THE FIRST ONE", "THE FIRST ONE", "THE GARAGE", "GR05 ENG", "GR06 SAM", "NOODLES NEON"])
        self.assertEqual(self.missing, ["02fan"])  # The one for a defeat in the first event.

    def test_every_picture(self):
        """None is lost, except for those behind the end of the sound, and all have their colors. The black bars are gone."""
        for name, film in self.films.items():
            row = self.rows[name]
            with self.subTest(name):
                self.assertEqual((row["columns"], row["rows"]), (20, 12 if name in ("GR01_DAY", "GR04GUMs") else 14))
                parts = list(moviebank.parts(self.file(row["sha256"])))
                self.assertEqual((len(parts), row["pictures"]), (len(film)-2*(name == "GR07_GOD"),)*2)
                for i, part in list(enumerate(parts))[::4]:
                    bright, blue, red = film[i]
                    # The middle of the left side, of the right side, and of the stripe.
                    lines, line = len(bright)//2, moviebank.shown(part, row["columns"], row["rows"])[row["rows"]*8].astype(int)
                    for x, block in ((151, 30), (301, 60), (5*(4+i)+2, 4+i)):
                        y, cb, cr = 1.164*(bright[lines, block]+112), blue[lines//2, block//2], red[lines//2, block//2]
                        wanted = np.clip([y+1.596*cr, y-.392*cb-.813*cr, y+2.017*cb], 0, 255)
                        self.assertLess(abs(line[x]-wanted).max(), 9, f"picture {i} at {x}")

    def test_the_sound(self):
        """It is as much faster as the pictures are, on both sides."""
        for i, (name, seconds) in enumerate((("logo_ger", .4), ("THX_logo", 8/30+1.001), ("e3_title", .7))):
            pcm = songbank.unpacked(self.file(self.rows[name]["sound"]))
            with self.subTest(name):
                self.assertAlmostEqual(len(pcm)/songbank.SAMPLES, seconds*songbank.RATE/songbank.SAMPLES, delta=1.01)
                self.assertTrue(.5 < self.rows[name]["level"] <= 1)
                many = int(seconds*songbank.RATE)-200
                for side in (0, 1):
                    waves = abs(np.fft.rfft(pcm[100:100+many, side]*np.hanning(many), 1 << 20))
                    self.assertAlmostEqual(waves.argmax()*songbank.RATE/(1 << 20), 1.001*(400+40*i+300*side), delta=.2)

    def test_what_it_refuses(self):
        with self.assertRaisesRegex(ValueError, "already"):
            movies.write(self.root, self.data)
        with TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, "built from"):
            movies.write(pcgame.another(self.root, tmp), self.data)
        raw = (self.data/"Movies/e3_title.mad").read_bytes()
        self.assertEqual(movies.inside(raw), (21, 21, True))
        self.assertEqual(movies.inside((self.data/"Movies/GR07_GOD.mad").read_bytes()), (9, 7, True))
        with self.assertRaisesRegex(ValueError, "damaged"):
            movies.inside(raw[:-30])
        with TemporaryDirectory() as tmp:
            # A picture whose bits end too early.
            data, root = Path(tmp)/"data", Path(tmp)/"package"
            shutil.copytree(self.data, data)
            shutil.copytree(self.root, root, ignore=shutil.ignore_patterns(moviebank.FOLDER))
            at = raw.index(b"MADk", 1000)
            size = int.from_bytes(raw[at+4:at+8], "little")
            (data/"Movies/logo_ger.mad").write_bytes(raw[:at+4]+(200).to_bytes(4, "little")+raw[at+8:at+200]+raw[at+size:])
            with self.assertRaisesRegex(ValueError, "FFmpeg finds 20 of 21 pictures in logo_ger.mad"):
                movies.write(root, data)

    def test_a_look_at_them(self):
        strip = movies.sheet(self.root, self.rows["GR01_DAY"], 3)
        self.assertEqual(strip.shape, (240, 976, 3))
        self.assertFalse(strip[:24].any() or strip[:, 320:328].any())
        self.assertTrue(strip[40:200, ::100].any())


if __name__ == "__main__":
    unittest.main()
