# SPDX-License-Identifier: Apache-2.0
"""The packer for movies, its code tables, and the player for the R3000A with the assembler that it is written for."""
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"scripts"), str(ROOT/"src")]
import moviebank
from moviebank import Movie, Picture
import moviecode
import movie as player
import r3000
from r3000 import Program
import songbank


def scene(seed=1, high=moviebank.HIGH, wide=moviebank.WIDE):
    """A picture with a smooth sky, boxes with hard edges and some noise."""
    random = np.random.default_rng(seed)
    y, x = np.mgrid[:high, :wide]
    rgb = np.stack((60+y/4, 90+x/5, 160-y/3), 2)
    for _ in range(40):
        top, left = random.integers(0, high-16), random.integers(0, wide-16)
        rgb[top:top+random.integers(4, 60), left:left+random.integers(4, 60)] = random.integers(0, 256, 3)
    return (rgb+random.normal(0, 6, rgb.shape)).clip(0, 255).astype(np.uint8)


def noise(one, other):
    """Decibels between two pictures."""
    return 10*np.log10(255**2/max(1e-6, np.mean(np.square(one.astype(float)-other))))


class Codes(unittest.TestCase):
    def test_no_code_begins_with_another(self):
        codes = [*moviecode.CODES.values(), moviecode.END, moviecode.ESCAPE]
        self.assertEqual(len(set(codes)), len(codes))
        self.assertFalse([(one, other) for one in codes for other in codes if one != other and other.startswith(one)])
        # Some rows of the table in the standard.
        self.assertEqual([moviecode.CODES[row] for row in ((0, 1), (0, 2), (1, 1), (3, 2), (10, 1), (21, 1))],
                         ["11", "0100", "011", "00100100", "00100111", "000000010110"])

    def test_the_lookup_table(self):
        """For any 13 bits it has the one or two codes that they begin with."""
        plain, table = {code+sign: moviecode.word(run, -level if sign == "1" else level)
                        for (run, level), code in moviecode.CODES.items() for sign in "01"}, moviecode.table()
        self.assertEqual(len(table), 1 << moviecode.LOOK)
        pairs = 0
        for index in range(0, len(table), 3):
            bits, (both, about) = format(index, f"0{moviecode.LOOK}b"), table[index]
            length, count, one = about & 255, about >> 9 & 3, both & 0xffff
            if about >> 30 == 3:
                self.assertTrue(bits.startswith(moviecode.ESCAPE) and length == 6 and not count)
            elif about >> 31 and one == moviecode.END_CODE:
                self.assertTrue(length == 2 and count == 1 and not any(bits[:n] in plain for n in range(3, 14)), bits)
            else:
                first = next(n for n in range(3, 14) if bits[:n] in plain)
                self.assertEqual(plain[bits[:first]], one)
                rest, two = bits[first:length], both >> 16
                self.assertEqual(count, 1+bool(rest))
                self.assertEqual(plain.get(rest, moviecode.END_CODE if rest == moviecode.END else 0), two)
                pairs += bool(rest)
        self.assertGreater(pairs, 1500)

    def test_the_tables_of_the_decoder(self):
        raw = moviecode.decoder_tables()
        self.assertEqual((len(raw), raw[:8], raw[64:128]), (256, bytes([2, 16, 16, 19, 16, 19, 22, 22]), raw[:64]))
        waves = np.array(struct.unpack("<64h", raw[128:])).reshape(8, 8)
        np.testing.assert_allclose(waves @ waves.T/2**30, 4*np.eye(8), atol=.001)  # They stand at right angles to each other.


class Pictures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rgb = scene()
        cls.planes = moviebank.split(cls.rgb)
        cls.picture = moviebank.picture(cls.planes, moviebank.BYTES)

    def test_a_picture_comes_back(self):
        columns, rows = moviebank.WIDE//16, moviebank.HIGH//16
        shown = moviebank.shown(self.picture.raw, columns, rows)
        self.assertGreater(noise(shown, self.rgb), 22)
        self.assertLessEqual(len(self.picture.raw), moviebank.BYTES)
        # With all the bytes that it wants, only the colors are blurred, because two by two pixels share one.
        gray = np.repeat(self.planes[0][:, :, None], 3, 2)
        fine = moviebank.picture(moviebank.split(gray), 1 << 20)
        self.assertLessEqual((fine.scale, fine.codes), (2, moviebank.CODES))
        self.assertGreater(noise(moviebank.shown(fine.raw, columns, rows), gray), 40)

    def test_the_finest_quantizer_that_fits(self):
        for most in (moviebank.BYTES, 9000):
            picture = moviebank.picture(self.planes, most)
            self.assertTrue(all(moviebank.picture(self.planes, most, near).scale == picture.scale for near in (1, 30, 63)))
            waves, finer = moviebank.spectra(self.planes), picture.scale-1
            self.assertGreater(len(moviebank._packed(waves, finer, *moviebank._levels(waves, finer))), most)
        with self.assertRaisesRegex(ValueError, "does not fit"):
            moviebank.picture(self.planes, 2000)

    def test_the_header(self):
        size, words, kind, scale, version = struct.unpack_from("<I4H", self.picture.raw)
        self.assertEqual((size, kind, scale, version, words % 32), (len(self.picture.raw), 0x3800, self.picture.scale, 2, 0))
        halves = moviebank.codes(self.picture.raw, 20*14)
        self.assertEqual(len(halves), 2*words)
        blocks = 20*14*moviebank.BLOCKS
        self.assertEqual(np.count_nonzero(halves == moviecode.END_CODE)-blocks, 2*words-2*blocks-self.picture.codes)

    def test_large_levels(self):
        """A black and white checkerboard needs levels that have no code of their own."""
        rgb = np.kron(np.indices((14, 20)).sum(0) % 2*255, np.ones((16, 16)))[:, :, None].repeat(3, 2).astype(np.uint8)
        rgb[::2] = 255-rgb[::2]
        picture = moviebank.picture(moviebank.split(rgb), 1 << 20)
        self.assertGreater(noise(moviebank.shown(picture.raw, 20, 14), rgb), 30)
        self.assertTrue(any(abs((int(half) & 1023 ^ 512)-512) > 40 for half in moviebank.codes(picture.raw, 280) if half != moviecode.END_CODE))

    def test_no_picture_goes_over_the_end_of_the_ring(self):
        made = [Picture(1, 0, struct.pack("<I", size)+bytes([i])*(size-4)) for i, size in enumerate((400_000, 400_000, 300_000, 700_000, 48, 500_000))]
        raw = moviebank.joined(made)
        self.assertEqual(list(moviebank.parts(raw)), [one.raw for one in made])
        self.assertEqual([raw.index(one.raw) for one in made], [0, 400_000, 1 << 20, (1 << 20)+300_000, (1 << 20)+1_000_000, 2 << 20])
        with self.assertRaisesRegex(ValueError, "damaged"):
            list(moviebank.parts(raw[:-4]))

    @unittest.skipUnless(shutil.which("ffmpeg"), "requires FFmpeg")
    def test_another_decoder(self):
        """FFmpeg reads the movies of the PlayStation's own games. Pictures of this packer look the same there."""
        made, disc = [moviebank.picture(moviebank.split(np.roll(self.rgb, 5*i, 1)), 14000) for i in range(3)], b""
        sector = 150
        for number, picture in enumerate(made, 1):
            raw = picture.raw[4:]
            chunks = [raw[at:at+2016].ljust(2016, b"\0") for at in range(0, len(raw), 2016)]
            for i, chunk in enumerate(chunks):
                head = bytes([0, *[255]*10, 0, sector//4500, sector//75 % 60, sector % 75, 2, *[1, 0, 0x48, 0]*2])
                head += struct.pack("<4H2I2H", 0x160, 0x8001, i, len(chunks), number, len(raw), moviebank.WIDE, moviebank.HIGH)+raw[:8]+bytes(4)
                disc, sector = disc+(head+chunk).ljust(2352, b"\0"), sector+1
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"three.str"
            path.write_bytes(disc)
            raw = subprocess.run(["ffmpeg", "-v", "error", "-f", "psxstr", "-i", path, "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
        size = moviebank.HIGH*moviebank.WIDE
        self.assertEqual(len(raw), 3*size*3//2)
        for i, picture in enumerate(made):
            planes = np.frombuffer(raw, np.uint8, size*3//2, i*size*3//2).astype(float)
            bright, colors = planes[:size].reshape(moviebank.HIGH, -1), planes[size:].reshape(2, moviebank.HIGH//2, -1)-128
            blue, red = (np.kron(plane, np.ones((2, 2))) for plane in colors)
            theirs = np.stack((bright+1.402*red, bright-.3437*blue-.7143*red, bright+1.772*blue), 2).clip(0, 255)
            apart = abs(theirs-moviebank.shown(picture.raw, 20, 14))
            self.assertLess(apart.mean(), .8)
            self.assertLess(apart.max(), 8)


class Package(unittest.TestCase):
    def test_the_list(self):
        sound = songbank.RATE//3
        pcm = 4000*np.sin(np.arange(2*sound).reshape(-1, 2)/20)
        small = [moviebank.split(scene(i, 64, 96)) for i in range(4)]
        made = [Movie("Logo", small, pcm, "start"), Movie("One, two", small[:2], None, "", ((0, "before"), (9, "lost"))),
                Movie("Shop", small[1:], pcm, "shop"), Movie("End", small[3:], pcm*8, "", ((9, "won"),))]
        with TemporaryDirectory() as tmp:
            notes = moviebank.keep(tmp, "base", made)
            index = moviebank.load(tmp, "base")
            with self.assertRaisesRegex(ValueError, "another package"):
                moviebank.load(tmp, "another")
            files = {path.stem: path.read_bytes() for path in (Path(tmp)/moviebank.FOLDER).glob("*.bin")}
            self.assertEqual(moviebank.load(ROOT, "base"), {})
        self.assertEqual([(row["title"], row["pictures"], row["columns"], row["rows"]) for row in index["movies"]],
                         [("LOGO", 4, 6, 4), ("ONE, TWO", 2, 6, 4), ("SHOP", 3, 6, 4), ("END", 1, 6, 4)])
        self.assertEqual((index["intro"], index["first"], index["scenes"]), (1, [3, 0, 0], [[0, 2, 0, 0], [9, 0, 4, 2]]))
        self.assertEqual([bool(row["sound"]) for row in index["movies"]], [True, False, True, True])
        self.assertEqual(index["movies"][0]["sound"], index["movies"][2]["sound"])
        self.assertTrue(index["movies"][3]["level"] < index["movies"][0]["level"] == 1)
        self.assertEqual([note["seconds"] for note in notes], [.1, .1, .1, 0])
        places = {name: (100+10*i, -(-len(raw)//2048)) for i, (name, raw) in enumerate(files.items())}
        raw = moviebank.listed(index, places, 5, 4)
        self.assertEqual(len(raw), moviebank.LISTED.size+4*moviebank.MOVIE.size)
        magic, target, drive, count, intro, first, scenes = moviebank.LISTED.unpack_from(raw)
        self.assertEqual((magic, target, drive, count, intro, first), (b"NHK1", 5, 4, 4, 1, bytes([3, 0, 0])))
        self.assertEqual([tuple(scenes[i:i+4]) for i in (0, 4, 8, 60)], [(0, 2, 0, 0), (9, 0, 4, 2), (255, 0, 0, 0), (255, 0, 0, 0)])
        for i, row in enumerate(index["movies"]):
            lba, sectors, sounds, lasts, pictures, columns, rows, level, title = moviebank.MOVIE.unpack_from(raw, moviebank.LISTED.size+i*moviebank.MOVIE.size)
            self.assertEqual((lba, sectors), places[row["sha256"]])
            self.assertEqual((sounds, lasts), places[row["sound"]] if row["sound"] else (0, 0))
            self.assertEqual((pictures, columns, rows, title.rstrip(b"\0").decode()), (row["pictures"], 6, 4, row["title"]))
            self.assertEqual(level, max(1, round(255*row["level"])))

    def test_what_it_refuses(self):
        small, large = [moviebank.split(scene(1, 32, 32))], [moviebank.split(scene(1, 240, 320))]
        for message, made in {"several sizes": [Movie("A", [*small, moviebank.split(scene(1, 48, 32))])], "do not fit": [Movie("A", large)],
                              "come first": [Movie("A", small), Movie("B", small, place="start")], "no movies": [],
                              "no room": [Movie("A", small, scenes=tuple((i, "won") for i in range(17)))]}.items():
            with self.subTest(message), TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, message):
                moviebank.keep(tmp, "base", made)


class Assembler(unittest.TestCase):
    def test_words(self):
        """What the manual of the processor says about some instructions, and the names for one or two of them."""
        rows = {"addu v0, v1, a0": 0x00641021, "sll t0, t1, 4": 0x00094100, "sllv t0, t1, t2": 0x01494004, "lui a0, 0x1f80": 0x3c041f80,
                "ori a0, a0, 0xffff": 0x3484ffff, "addiu sp, sp, -16": 0x27bdfff0, "lw t0, 4(sp)": 0x8fa80004, "sh a1, -2(t3)": 0xa565fffe,
                "nor a2, a2, zero": 0x00c03027, "nop": 0, "move s0, s1": 0x02208021, "li v0, -1": 0x2402ffff, "syscall": 0x0000000c}
        for text, word in rows.items():
            with self.subTest(text):
                self.assertEqual(Program(text, 0, {}).words, [word])
        self.assertEqual(Program("li t0, 0x12345678", 0, {}).words, [0x3c081234, 0x35085678])
        self.assertEqual(Program("jr ra\nnop", 0, {}).words, [0x03e00008, 0])
        # Back by two words from the one behind the branch, and far away.
        self.assertEqual(Program("loop: addiu t0, t0, 1\nbnez t0, loop\nnop\nj THERE\nnop", 0x200, dict(THERE=0x1234)).words[1:4:2], [0x1500fffe, 0x0800048d])

    def test_what_the_chip_does_not_do(self):
        for message, text in {"still being loaded": "lw t0, 0(zero)\naddu t1, t0, t0", "needs another instruction": "b away\naway: j away",
                              "there is no div": "div t0, t1", "outside of": "addiu t0, t0, 40000", "is there twice": "a: nop\na: nop",
                              "too far away": "b AWAY\nnop"}.items():
            with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                Program(text, 0, dict(AWAY=1 << 20))
        Program("lw t0, 0(zero)\nnop\naddu t1, t0, t0", 0, {})
        # A load behind a branch: the first instruction on both ways may not need it.
        with self.assertRaisesRegex(ValueError, "still being loaded"):
            Program("bnez t1, there\nlw t0, 0(zero)\nnop\nthere: addu t1, t0, t0", 0, {})

    def test_the_player_against_another_assembler(self):
        tool, copy = (next(filter(None, map(shutil.which, (name, name+"-18", name+"-23"))), None) for name in ("llvm-mc", "llvm-objcopy"))
        if not (tool and copy) or "mipsel" not in subprocess.run([tool, "--version"], capture_output=True, text=True).stdout:
            self.skipTest("requires llvm-mc for MIPS")
        made, real = [], player.Program

        def spy(*args):
            made.append(real(*args))
            return made[-1]
        player.Program = spy
        try:
            player.program(bytes(12)+struct.pack("<I", 12)*8+bytes(100))
        finally:
            player.Program = real
        self.assertEqual(len(made), 2)
        for program in made:
            lines = [".set noreorder", ".set nomacro", ".set noat", "base:"]
            for _, op, args in program.lines:
                words = []
                for arg in args:
                    place = re.fullmatch(r"(.*)\((\w+)\)", arg)
                    if arg in program.registers:
                        words.append(f"${program.registers[arg]}")
                    elif place and place[2] in program.registers:
                        words.append(f"{program.value(place[1] or '0')}(${program.registers[place[2]]})")
                    else:
                        words.append(f"base+{program.value(arg)-program.origin}" if op in r3000.BRANCHES else str(program.value(arg)))
                lines.append(f"{op} {', '.join(words)}")
            with TemporaryDirectory() as tmp:
                source, thing, raw = (Path(tmp)/f"a.{end}" for end in ("s", "o", "bin"))
                source.write_text("\n".join(lines)+"\n")
                subprocess.run([tool, "-arch=mipsel", "-mcpu=mips1", "-filetype=obj", source, "-o", thing], check=True)
                subprocess.run([copy, "-O", "binary", "-j", ".text", thing, raw], check=True)
                self.assertEqual(raw.read_bytes()[:len(program.bytes())], program.bytes())


class Player(unittest.TestCase):
    def test_the_image(self):
        turn = bytes(range(12))+struct.pack("<I", 12)*8+bytes(range(100, 200))
        image = player.program(turn)
        at = player.AT
        self.assertEqual(len(image), at["CODES"]+8*len(moviecode.table()))
        self.assertLess(len(image), at["RUNS"])
        # The worker for the race is the same, but it looks whether there is a movie while it waits.
        self.assertEqual((image[:12], image[44:144], image[at["DESK"]:at["PLAYER"]]), (turn[:12], turn[44:], bytes(at["PLAYER"]-at["DESK"])))
        look = struct.unpack("<8I", image[12:44])
        self.assertEqual((look[0] & 0xffff, look[1:].count(12)), (player.DESK["want"], 6))
        self.assertEqual(image[at["TABLES"]:at["TABLES"]+256], moviecode.decoder_tables())
        self.assertEqual(struct.unpack_from("<2I", image, at["CODES"]+8*0x1234), moviecode.table()[0x1234])
        for other in (bytes(300), turn+bytes(200)):
            with self.assertRaisesRegex(ValueError, "another layout"):
                player.program(other)


if __name__ == "__main__":
    unittest.main()
