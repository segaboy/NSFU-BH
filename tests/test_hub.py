# SPDX-License-Identifier: Apache-2.0
"""The disc behind the in-game menu, and the menu itself on made-up streets."""
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import bodywork
import career
import cast
import check_courses
import check_hub
import covers
import demo
import demo_papers
import hub
import line
import looks
import movie
import moviebank
import papers
import replay
import skins
import songbank
import soundbank
import stickers
import style
import visuals

LLVM = os.environ.get("BOOTHUSH_ARM_LLVM_BIN")
ARM = shutil.which("clang", path=LLVM or os.environ.get("PATH"))
LAYOUT = r'''
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#define PORT(at) (*(volatile uint32_t *)(uintptr_t)(at))
#define FENCE()
#define IDLE()
#include "hub.h"
#include "papers.h"
#include "movie.h"
int main(void) {
    printf("{\"course\":[%zu,%zu,%zu,%zu,%zu],", sizeof(HubCourse), offsetof(HubCourse, title),
           offsetof(HubCourse, event), offsetof(HubCourse, part), offsetof(HubCourse, map));
    printf("\"car\":[%zu,%zu,%zu,%zu,%zu,%zu,%zu],", sizeof(HubCar), offsetof(HubCar, tunes), offsetof(HubCar, mesh),
           offsetof(HubCar, kit), offsetof(HubCar, mixes), offsetof(HubCar, shapes), offsetof(HubCar, vinyls));
    printf("\"vinyls\":[%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%d,%d],", sizeof(HubVinyls), offsetof(HubVinyls, target),
           offsetof(HubVinyls, lines), offsetof(HubVinyls, count), offsetof(HubVinyls, vinyl), offsetof(HubVinyls, vinyl[1]),
           offsetof(HubVinyls, vinyl[0].lba), offsetof(HubVinyls, vinyl[0].unlock), HUB_VINYLS_MOST, HUB_VINYL_GROUPS);
    printf("\"stickers\":[%zu,%zu,%zu,%zu,%zu,%zu,%zu,%d,%d],", offsetof(HubVinyls, pane), offsetof(HubVinyls, stickers),
           offsetof(HubVinyls, first), offsetof(HubVinyls, place), offsetof(HubVinyls, piece), offsetof(HubVinyls, piece[0].wide),
           offsetof(HubVinyls, piece[1]), HUB_PLACES, HUB_PIECES);
    printf("\"makers\":[%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%d],", sizeof(HubMakers), offsetof(HubMakers, target), offsetof(HubMakers, count),
           offsetof(HubMakers, maker), offsetof(HubMakers, maker[0].row), offsetof(HubMakers, maker[0].cars),
           offsetof(HubMakers, maker[0].color), offsetof(HubMakers, maker[1]), HUB_MAKERS_MOST);
    printf("\"disc\":[%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu],", sizeof(HubCatalogue), offsetof(HubCatalogue, course), offsetof(HubCatalogue, car),
           offsetof(HubCatalogue, career), offsetof(HubCatalogue, looks), offsetof(HubCatalogue, room), offsetof(HubCatalogue, cast),
           offsetof(HubCatalogue, style), offsetof(HubCatalogue, makers), offsetof(HubCatalogue, sounds),
           offsetof(HubCatalogue, songs), offsetof(HubCatalogue, movies), offsetof(HubCatalogue, papers));
    printf("\"papers\":[%zu,%d,%d,%d,%d],", sizeof(PaperTable), PAPER_ROLL, ISSUES, PAPER_COURSES, HUB_COURSES);
    printf("\"cast\":[%zu,%zu,%zu,%zu,%zu,%zu],", sizeof(HubCast), offsetof(HubCast, target), offsetof(HubCast, rivals),
           offsetof(HubCast, weight), offsetof(HubCast, ride), sizeof(HubRide));
    printf("\"shapes\":[%zu,%zu,%zu,%zu],", sizeof(HubShapes), offsetof(HubShapes, first), offsetof(HubShapes, brand),
           offsetof(HubShapes, shape));
    printf("\"sounds\":[%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu],", sizeof(HubSounds), offsetof(HubSounds, target),
           offsetof(HubSounds, at), offsetof(HubSounds, bank), offsetof(HubSounds, bank[0].sectors), offsetof(HubSounds, bank[1]),
           offsetof(HubSounds, family), offsetof(SoundGroup, sound), sizeof(Sound), offsetof(Sound, start), offsetof(Sound, rate),
           offsetof(Sound, format), offsetof(Sound, speed));
    printf("\"songs\":[%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu],", sizeof(HubSongs), offsetof(HubSongs, target), offsetof(HubSongs, count),
           offsetof(HubSongs, menu), offsetof(HubSongs, song), offsetof(HubSongs, song[0].sectors), offsetof(HubSongs, song[0].level),
           offsetof(HubSongs, song[0].title), offsetof(HubSongs, song[0].artist), offsetof(HubSongs, song[1]));
    printf("\"movies\":[%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%d,%d,%d],", sizeof(HubMovies), offsetof(HubMovies, target),
           offsetof(HubMovies, sound), offsetof(HubMovies, count), offsetof(HubMovies, intro), offsetof(HubMovies, first),
           offsetof(HubMovies, scene), offsetof(HubMovies, movie), offsetof(HubMovies, movie[0].sound), offsetof(HubMovies, movie[0].sounds),
           offsetof(HubMovies, movie[0].columns), offsetof(HubMovies, movie[0].title), offsetof(HubMovies, movie[1]),
           HUB_MOVIES_MOST, HUB_SCENES, HUB_FIRSTS);
    printf("\"desk\":[%zu,%zu,%zu,%zu,%zu,%d,%d],", offsetof(MovieDesk, fed), offsetof(MovieDesk, works), offsetof(MovieDesk, late), sizeof(MovieDesk),
           sizeof(MoviePicture), MOVIE_RING_BYTES, MOVIE_RUNS_BYTES);
    printf("\"session\":[%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu],", sizeof(HubSession), offsetof(HubSession, mesh),
           offsetof(HubSession, kit_car), offsetof(HubSession, error), offsetof(HubSession, have),
           offsetof(HubSession, shapes_car), offsetof(HubSession, block), offsetof(HubSession, next), offsetof(HubSession, ride),
           offsetof(HubSession, skin), offsetof(HubSession, pane), offsetof(HubSession, sound), offsetof(HubSession, song),
           offsetof(HubSession, intro), offsetof(HubSession, bare), offsetof(HubSession, rims), offsetof(HubSession, track));
    printf("\"program\":[%zu,%zu]}", sizeof(HubProgram), offsetof(HubProgram, event));
}
'''


def program(name, event, nodes, load=0):
    """A stand-in for a race program: its description and its radar points."""
    head = 64
    return (bytes(16)+b"NFBH-PRG"+struct.pack("<8s3I", name, event, len(nodes), head)).ljust(head, b"\0") + \
        b"".join(struct.pack("<BBxx", *node) for node in nodes)+bytes(load)


CIRCLE = [(100, 100+i) for i in range(40)]+[(101+i, 139) for i in range(40)]+[(140, 138-i) for i in range(39)]


class Fake:
    """What hub.fill() needs of a v19 package: two circuits, a drift track, a drag strip, a sprint, a reversed
    circuit and two cars."""
    def __init__(self, root, tracks=(1001, 1002)):
        self.root, self.images, self.blocks, self.vinyls, self.rides = root, {}, {}, {}, dict(rivals=[], traffic=[])
        self.prizes, self.stickers, self.sounds, self.songs, self.movies, self.papers, self.colors = [], {}, {}, [], {}, None, {}
        self.index = dict(cars=["COUPE", "HATCH"], tracks=list(tracks), tunes=[0, 1], titles={"1001": "SOUTH LOOP"},
                          parts={})
        for car in self.index["cars"]:
            for i, track in enumerate(tracks):
                for tune in (0, 1):
                    self.add(f"garage/{car}-{track}-{tune}.json", b"%d" % track, 0, bytes([i]), car, tune)
        for number, folder in hub.SIDES.items():
            self.add(f"{folder}.images.json", b"%d" % number, hub.event_of(number), folder.encode(), "COUPE", 0)
            (root/f"{folder}.images.json").write_text("{}")
            (root/folder).mkdir()
            (root/folder/"course.json").write_text(json.dumps(dict(title=f"{folder[:5].upper()} PLACE")))
        self.more = dict(titles={"1102": "RIVER RUN", "2001": "SOUTH LOOP"})
        for name, event in (("1102", hub.SPRINT), ("2001", hub.CIRCUIT)):
            self.add(f"{hub.COURSES}/{name}.json", name.encode(), event, name.encode(), "COUPE", 0)

    def add(self, name, course, event, look, car, tune):
        images = {"race.arm": program(course, event, CIRCLE), "night.rgb565": b"sky", "surface.vram": b"road"+look,
                  "city.bin": b"city"+look*3000, "sky.vdp2": b"clouds", "body.bin": car.encode()*9,
                  "tune.bin": b"%s %d" % (car.encode(), tune), "mesh.pvr": b"mesh of "+car.encode(),
                  "pictures.bin": b"walls"+look*2000}
        rows = {}
        for part, raw in images.items():
            path = self.root/hub.digest(raw)
            path.write_bytes(raw)
            target = {"mesh.pvr": "dreamcast.powervr2_vram_8m", "pictures.bin": visuals.DEST["pictures.bin"]}.get(part, hub.g.DRAM)
            rows[part] = dict(path=path, sha256=hub.digest(raw), target_id=target, raw=raw, offset=visuals.OFFSET.get(part, 0))
        self.images[name] = rows

    def profile(self, name):
        return self.images[name]

    def mixes(self, car):
        return car[:1].encode()*hub.parts.BYTES


class Layout(unittest.TestCase):
    targets = [hub.g.DRAM, "dreamcast.powervr2_vram_8m", visuals.DEST["pictures.bin"]]

    @unittest.skipUnless(shutil.which("clang", path=LLVM) or shutil.which("cc"), "requires a C compiler")
    def test_the_builder_and_the_guest_agree(self):
        cc = shutil.which("clang", path=LLVM) or shutil.which("cc")
        with TemporaryDirectory() as tmp:
            source, exe = Path(tmp)/"layout.c", Path(tmp)/"layout.exe"
            source.write_text(LAYOUT)
            subprocess.run([cc, "-std=c11", "-I", ROOT/"src", source, "-o", exe], check=True, capture_output=True)
            seen = json.loads(subprocess.run([exe], check=True, capture_output=True).stdout)
        most, session, end = hub.MOST, 4*len(check_hub.SESSION), 16+hub.MOST["COURSES"]*hub.COURSE.size+hub.MOST["CARS"]*hub.CAR.size
        behind = session+4*most["PARTS"]
        riders = behind+4*check_hub.BLOCKS
        skin, tail = riders+4*check_hub.RIDERS, skins.LIST.size+skins.MOST*skins.VINYL.size
        sound, choices = skin+4*check_hub.SKIN, 8+4*check_hub.SOUNDS
        song = sound+4*check_hub.SOUNDS
        intro, listed, desk = song+4*len(check_hub.SONG), moviebank.LISTED.size, {name: at-movie.AT["DESK"] for name, at in movie.DESK.items()}
        self.assertEqual((hub.PARTS[most["SURFACE"]], hub.PARTS[most["PICTURES"]]), ("surface.vram", "pictures.bin"))
        at = {name: 4*i for i, name in enumerate(check_hub.SESSION)}
        self.assertEqual(seen, dict(
            course=[hub.COURSE.size, 8, 32, 44, 44+16*most["PARTS"]],
            car=[hub.CAR.size, 12, 16, 32, 48, 64, 80],
            vinyls=[tail+stickers.TAIL.size+stickers.PIECE.size*stickers.PIECES, 4, 8, 16, skins.LIST.size, skins.LIST.size+skins.VINYL.size,
                    skins.LIST.size+16, skins.LIST.size+skins.VINYL.size-1, skins.MOST, len(skins.GROUPS)],
            stickers=[tail, tail+8, tail+12, tail+12+2*(stickers.PLACES+2), tail+stickers.TAIL.size, tail+stickers.TAIL.size+4,
                      tail+stickers.TAIL.size+stickers.PIECE.size, stickers.PLACES, stickers.PIECES],
            makers=[stickers.MAKERS.size+stickers.MOST*stickers.MAKER.size, 4, 8, stickers.MAKERS.size, stickers.MAKERS.size+14,
                    stickers.MAKERS.size+16, stickers.MAKERS.size+20, stickers.MAKERS.size+stickers.MAKER.size, stickers.MOST],
            disc=[hub.INDEX, 16, 16+most["COURSES"]*hub.COURSE.size, end, *map(hub.behind, ("looks", "room", "cast", "style", "makers", "sounds", "songs", "movies", "papers"))],
            papers=[len(papers.pack(demo_papers.read(), [], (0, 0))), papers.MOST, papers.ISSUES, papers.COURSES, papers.COURSES],
            sounds=[soundbank.LISTED.size, 4, 8, choices, choices+4, choices+8, choices+8*len(soundbank.BANKS), soundbank.GROUP.size,
                    soundbank.SOUND.size, 4, 8, 10, 12],
            songs=[songbank.LISTED.size+songbank.MOST*songbank.SONG.size, 4, 8, 10, songbank.LISTED.size, songbank.LISTED.size+4,
                   songbank.LISTED.size+6, songbank.LISTED.size+8, songbank.LISTED.size+8+songbank.TITLE, songbank.LISTED.size+songbank.SONG.size],
            movies=[listed+moviebank.MOST*moviebank.MOVIE.size, 4, 8, 12, 13, 14, listed-4*moviebank.SCENES, listed, listed+8, listed+12, listed+16,
                    listed+20, listed+moviebank.MOVIE.size, moviebank.MOST, moviebank.SCENES, len(moviebank.FIRST)],
            desk=[desk["fed"], desk["works"], desk["late"], 4*len(desk), 12, moviebank.RING, 1 << 16],
            cast=[cast.HEAD.size+cast.MOST*cast.RIDE.size, 4, 8, 12, cast.HEAD.size, cast.RIDE.size],
            shapes=[4096, 8, 8+2*(most["KINDS"]+1), bodywork.HEAD.size],
            session=[intro+28, at["mesh"], at["kit_car"], at["error"], session, behind+8, behind+12, riders, riders+4*most["RIDERS"], skin, skin+8,
                     sound, song, intro, intro+4, intro+8, intro+16],
            program=[28, 16]))
        self.assertEqual([hub.session(range(len(hub.PARTS)), wanted)[intro:] for wanted in (False, True)], [bytes(28), b"\1"+bytes(27)])
        self.assertEqual((cast.MOST, cast.SECTORS), (most["RIDES"], most["RIDE_SECTORS"]))
        self.assertEqual(end, hub.behind("career"))

    def test_every_image_lies_where_the_catalogue_says(self):
        with TemporaryDirectory() as tmp:
            package, disc = Fake(Path(tmp)), hub.Disc(self.targets)
            first, have = hub.fill(disc, package)
        raw = bytes(disc.data)
        magic, sectors, courses, cars = struct.unpack_from("<4s3I", raw)
        self.assertEqual((magic, sectors*2048, courses, cars), (b"NHB1", len(raw), 6, 2))

        def sector(load):
            lba, count, target, offset = struct.unpack("<4I", load)
            self.assertTrue(hub.INDEX <= lba*2048 and count and (lba+count)*2048 <= len(raw))
            return raw[lba*2048:(lba+count)*2048], self.targets[target], offset

        # In the order of their numbers.
        names = ["garage/COUPE-1001-0.json", "garage/COUPE-1002-0.json", "courses/1102.json",
                 "DragCourse.images.json", "DriftCourse.images.json", "courses/2001.json"]
        titles = [b"SOUTH LOOP", b"CIRCUIT 1002", b"RIVER RUN", b"DRAGC PLACE", b"DRIFT PLACE", b"SOUTH LOOP"]
        for i, (name, title) in enumerate(zip(names, titles)):
            row = hub.COURSE.unpack_from(raw, 16+i*hub.COURSE.size)
            self.assertEqual((row[1].rstrip(b"\0"), row[2], row[3], row[4]),
                             (title, (0, 0, 5, 4, 3, 0)[i], 8*len(CIRCLE), hub.MOST["POINTS"]))
            for k, part in enumerate(hub.PARTS):
                image = package.images[name][part]
                blob, target, offset = sector(row[5][16*k:16*k+16])
                self.assertEqual((blob.rstrip(b"\0"), target, offset),
                                 (image["raw"].rstrip(b"\0"), image["target_id"], image["offset"]))
        for i, name in enumerate(("COUPE", "HATCH")):
            car, tunes, mesh, kit, mixes, blocks, vinyls = hub.CAR.unpack_from(raw, 16+hub.MOST["COURSES"]*hub.COURSE.size+i*hub.CAR.size)
            self.assertEqual((car.rstrip(b"\0").decode(), tunes, blocks, vinyls), (name, 2, bytes(16), bytes(16)))
            blob, target, offset = sector(mesh)
            self.assertEqual((blob.rstrip(b"\0"), target, offset), (b"mesh of "+name.encode(), self.targets[1], 0x100000))
            blob, target, offset = sector(kit)
            self.assertEqual((target, offset), (hub.g.DRAM, hub.AT["KIT"]))
            self.assertEqual(blob[:hub.MOST["BODY_BYTES"]].rstrip(b"\0"), name.encode()*9)
            for tune in range(2):
                part = blob[hub.MOST["BODY_BYTES"]+tune*hub.MOST["TUNE_BYTES"]:][:hub.MOST["TUNE_BYTES"]]
                self.assertEqual(part.rstrip(b"\0"), b"%s %d" % (name.encode(), tune))
            blob, target, offset = sector(mixes)
            self.assertEqual((blob, target, offset), (package.mixes(name), hub.g.DRAM, hub.AT["ROWS"]))
        # The session names the sectors of the first course. Equal images share theirs.
        self.assertEqual(have, [struct.unpack_from("<I", raw, 16+44+16*k)[0] for k in range(len(hub.PARTS))])
        self.assertEqual(have[1], struct.unpack_from("<I", raw, 16+hub.COURSE.size+44+16)[0])
        self.assertIs(first, package.images[names[0]])

    def test_a_car_of_blocks_has_no_mesh(self):
        """Every block lies on the disc once, and the car has a list of them. Three pictures of the showroom come along."""
        targets = [*self.targets, hub.VIDEO]
        with TemporaryDirectory() as tmp:
            package, disc = Fake(Path(tmp)), hub.Disc(targets)
            (Path(tmp)/bodywork.FOLDER).mkdir()
            for car in package.index["cars"]:
                kinds = [[dict(sha256=None, level=0, brand="")] for _ in range(bodywork.KINDS)]
                for kind, words in {0: [b"body of "+car.encode()], 2: [b"rear"], 9: [b"rim", b"another rim"]}.items():
                    kinds[kind] = [dict(sha256=hub.digest(word), level=i, brand="KITE"*i) for i, word in enumerate(words)]
                    for word in words:
                        (Path(tmp)/bodywork.FOLDER/f"{hub.digest(word)}.bin").write_bytes(word)
                package.blocks[car] = kinds, ["", "KITE"]
            hub.fill(disc, package)
        raw, found = bytes(disc.data), {}

        def sectors(load):
            lba, count, target, offset = struct.unpack("<4I", load)
            return raw[lba*2048:(lba+count)*2048], targets[target], offset

        for i, name in enumerate(package.index["cars"]):
            *_, mesh, _, _, load, _ = hub.CAR.unpack_from(raw, 16+hub.MOST["COURSES"]*hub.COURSE.size+i*hub.CAR.size)
            self.assertEqual(mesh, bytes(16))
            table, target, offset = sectors(load)
            self.assertEqual((len(table), target, offset), (4096, hub.g.DRAM, hub.AT["SHAPES"]))
            magic, drive, *first = struct.unpack_from(f"<4sI{bodywork.KINDS+1}H", table)
            self.assertEqual((magic, targets[drive], first[9:12]), (b"NHS1", hub.VIDEO, [9, 11, 12]))
            found[name] = [bodywork.SHAPE.unpack_from(table, bodywork.HEAD.size+8*k) for k in range(first[-1])]
            words = [raw[lba*2048:][:count*2048].rstrip(b"\0") for lba, count, _, _ in found[name] if lba]
            self.assertEqual(words, [b"body of "+name.encode(), b"rear", b"rim", b"another rim"])
            self.assertEqual([row[2:] for row in found[name] if row[2]], [(1, 1)])
        self.assertNotEqual(found["COUPE"][0], found["HATCH"][0])
        self.assertEqual(found["COUPE"][1:], found["HATCH"][1:])
        for i in range(3):
            picture, target, offset = sectors(raw[hub.behind("room")+16*i:][:16])
            self.assertEqual((len(picture), target, offset), (640*480*2, hub.VIDEO, 0))

    def test_the_vinyls_lie_on_the_disc_once(self):
        """A vinyl that two cars share is one file, and it has the same number on both. Each car has a list of its own. The doors
        of a wide body can have other lines."""
        targets = [*self.targets, hub.VIDEO]
        squares = [np.zeros((512, 512, 3)) for _ in range(4)]
        for i, square in enumerate(squares):
            square[40*i:40*i+30, 100:200] = 60*i+60
        layers = [skins.pack(square, square.any(2), inks) for square, inks in zip(squares, (0, 1, 3, 0))]

        def row(name, group, layer):
            return dict(name=name, group=group, level=1, raw=layers[layer])

        with TemporaryDirectory() as tmp:
            package, disc = Fake(Path(tmp)), hub.Disc(targets)
            skins.keep(tmp, "base", dict(COUPE=(layers[0], None, [row("TEAR 1", 0, 1), row("BLAZE 1", 7, 2), row("COMET 1", 15, 3), row("BODY 1", 17, 3)]),
                                         HATCH=(layers[0], layers[3], [row("TEAR 1", 0, 1), row("TEAR 2", 0, 2), row("BODY 1", 17, 2)])))
            package.vinyls = skins.load(tmp, "base")
            hub.fill(disc, package)
        raw, found = bytes(disc.data), {}
        for i, car in enumerate(package.index["cars"]):
            lba, count, target, offset = struct.unpack("<4I", hub.CAR.unpack_from(raw, 16+hub.MOST["COURSES"]*hub.COURSE.size+i*hub.CAR.size)[-1])
            self.assertEqual((count, targets[target], offset), (9, hub.g.DRAM, hub.AT["VINYLS"]))
            self.assertFalse(any(raw[lba*2048+skins.LIST.size+skins.MOST*skins.VINYL.size:][:stickers.TAIL.size]))
            table = raw[lba*2048:][:count*2048]
            magic, drive, *lines, most = skins.LIST.unpack_from(table)
            self.assertEqual((magic, targets[drive], most), (b"NHV1", hub.VIDEO, 4 if car == "COUPE" else 3))
            self.assertEqual([skins.trimmed(raw[(place >> 8)*2048:][:(place & 255)*2048]) if place else None for place in lines],
                             [layers[0], layers[3] if car == "HATCH" else None])
            found[car] = [skins.VINYL.unpack_from(table, skins.LIST.size+k*skins.VINYL.size) for k in range(most)]
        self.assertEqual([(name.rstrip(b"\0"), number, *divmod(inks, 16), group) for name, number, _, _, inks, group, _ in found["COUPE"]],
                         [(b"TEAR 1", 1, 1, 1, 0), (b"BLAZE 1", 3, 1, 3, 7), (b"COMET 1", 4, 4, 0, 15), (b"BODY 1", 5, 1, 0, 17)])
        self.assertEqual([row[1] for row in found["HATCH"]], [1, 2, 5])
        for car, wanted in dict(COUPE=(1, 2, 3, 3), HATCH=(1, 2, 2)).items():
            self.assertEqual([skins.trimmed(raw[lba*2048:][:sectors*2048]) for _, _, lba, sectors, *_ in found[car]], [layers[i] for i in wanted])
        self.assertEqual((found["COUPE"][0], found["COUPE"][1][2]), (found["HATCH"][0], found["HATCH"][1][2]))

    def test_the_stickers_lie_on_the_disc_once(self):
        """The makers and the pictures for the windows are the same for all cars. Each car has its own pictures for its paint."""
        targets, square = [*self.targets, hub.VIDEO], np.zeros((512, 512, 3))
        square[40:70, 100:200] = 90
        layer = skins.pack(square, square.any(2), 0)
        picture = np.zeros((16, 32, 4))
        picture[4:12, 4:28] = 250, 250, 250, 255
        makers = [stickers.Maker("NOVA", (dict(WIDE=picture), dict(WIDE=picture//2)), ("HATCH",)), stickers.Maker("KITE", (dict(WIDE=picture), dict(WIDE=picture)))]
        texels = np.arange(64)*512+300
        places = {number: (stickers.Place(texels+number, np.column_stack((np.arange(64)/64, np.arange(64)/64)), np.ones(64)), "WIDE") for number in (0, 13)}
        with TemporaryDirectory() as tmp:
            package, disc = Fake(Path(tmp)), hub.Disc(targets)
            skins.keep(tmp, "base", {car: (layer, None, [dict(name="TEAR 1", group=0, level=1, raw=layer)]) for car in package.index["cars"]})
            stickers.keep(tmp, "base", makers, dict(COUPE=(*stickers.fitted(places, makers), ("WIDE", None)), HATCH=(*stickers.fitted({}, makers), ("WIDE", "WIDE"))))
            package.vinyls, package.stickers = skins.load(tmp, "base"), stickers.load(tmp, "base")
            files = {path.stem: path.read_bytes() for path in (Path(tmp)/stickers.FOLDER).glob("*.bin")}
            hub.fill(disc, package)
        raw, found = bytes(disc.data), []
        for i, car in enumerate(package.index["cars"]):
            lba, count, _, _ = struct.unpack("<4I", hub.CAR.unpack_from(raw, 16+hub.MOST["COURSES"]*hub.COURSE.size+i*hub.CAR.size)[-1])
            found.append(stickers.places_of(raw[lba*2048:][:count*2048][skins.LIST.size+skins.MOST*skins.VINYL.size:]))
        (panes, sector, rows), (others, none, empty) = found
        self.assertEqual((panes[1], none, others[0] == others[1] == panes[0]), (0, 0, True))
        windows, own = files[package.stickers["windows"]], files[package.stickers["cars"]["COUPE"]["sha256"]]
        self.assertEqual((raw[panes[0]*2048:][:len(windows)], raw[sector*2048:][:len(own)]), (windows, own))
        self.assertEqual([i for i, row in enumerate(rows) if row["pieces"]], [0, 13])
        self.assertFalse(any(row["pieces"] or row["bytes"] for row in empty))
        lba, count, target, offset = struct.unpack_from("<4I", raw, hub.behind("makers"))
        self.assertEqual((count, targets[target], offset), (7, hub.g.DRAM, hub.AT["MAKERS"]))
        self.assertEqual([(maker["name"], maker["cars"], maker["offered"]) for maker in stickers.makers_of(raw[lba*2048:][:count*2048])],
                         [("NOVA", 2, False), ("KITE", 0, False)])

    def test_the_other_cars_lie_on_the_disc_once(self):
        targets = [*self.targets, hub.VIDEO]
        with TemporaryDirectory() as tmp:
            package, disc = Fake(Path(tmp)), hub.Disc(targets)
            blocks = [bytes([i])*cast.BYTES for i in range(1, 6)]
            cast.keep(tmp, "base", [dict(car=car, key=i, mark=[i, 0, 0], raw=blocks[i]) for i, car in enumerate(("HATCH", "COUPE", "BARGE"))],
                      [dict(car="VAN", weight=1., mark=[0, 0, i], raw=blocks[i]) for i in (2, 3, 4)])
            package.rides = cast.load(tmp, "base")
            hub.fill(disc, package)
        raw = bytes(disc.data)
        lba, count, target, offset = struct.unpack_from("<4I", raw, hub.behind("cast"))
        self.assertEqual((count, targets[target], offset), (1, hub.g.DRAM, hub.AT["CAST"]))
        table = raw[lba*2048:][:count*2048]
        magic, drive, rivals, traffic, weight = cast.HEAD.unpack_from(table)
        self.assertEqual((magic, targets[drive], rivals, traffic, weight), (b"NHF1", hub.VIDEO, 3, 3, 600))
        rows = [cast.RIDE.unpack_from(table, cast.HEAD.size+i*cast.RIDE.size) for i in range(6)]
        self.assertEqual([where >> 24 for where, _ in rows], [1, 0, 128, 129, 129, 129])  # Models of the garage, then others.
        self.assertEqual([raw[(where & 0xffffff)*2048:][:cast.BYTES] for where, _ in rows], [*blocks[:3], *blocks[2:]])
        self.assertEqual(len({where & 0xffffff for where, _ in rows}), 5)

    def test_the_sounds_lie_on_the_disc_once(self):
        """Groups that are equal share their sectors. Every car knows its engine."""
        targets = [*self.targets, hub.AUDIO]

        def group(name):
            """An engine here sounds the same on all levels, and both kinds of nitrous and all tyres are alike."""
            count, family = soundbank.SOUNDS[soundbank.BANKS[name]], int(name.split()[1]) if name.startswith("engine") else 0
            size = 300+2000*family
            clips = [soundbank.Clip(np.arange(size), 22050, (0, size), 1, 1000*(i % soundbank.LOOPS+1)) for i in range(count)]
            return soundbank.Engine(clips, soundbank.usual(8000)) if name.startswith("engine") else clips

        with TemporaryDirectory() as tmp:
            package, disc = Fake(Path(tmp)), hub.Disc(targets)
            soundbank.keep(tmp, "base", {name: group(name) for name in soundbank.BANKS}, dict(COUPE=2, HATCH=1))
            package.sounds = soundbank.load(tmp, "base")
            files = {name: (Path(tmp)/soundbank.FOLDER/f"{key}.bin").read_bytes() for name, key in package.sounds["banks"].items()}
            hub.fill(disc, package)
        raw = bytes(disc.data)
        lba, count, target, offset = struct.unpack_from("<4I", raw, hub.behind("sounds"))
        self.assertEqual((count, targets[target], offset), (1, hub.g.DRAM, hub.AT["SOUNDS"]))
        magic, drive, *words = soundbank.LISTED.unpack_from(raw, lba*2048)
        places, rows, families = words[:check_hub.SOUNDS], words[check_hub.SOUNDS:-24], words[-24:]
        self.assertEqual((magic, targets[drive], families), (b"NHA1", hub.AUDIO, [2, 1]+[0]*22))
        self.assertEqual(places, soundbank.places({name: len(blob) for name, blob in files.items()}))
        for name, first, sectors in zip(soundbank.BANKS, rows[::2], rows[1::2]):
            self.assertEqual(raw[first*2048:(first+sectors)*2048].rstrip(b"\0"), files[name].rstrip(b"\0"))
        self.assertEqual(len(set(rows[::2])), len(set(files.values())))
        self.assertEqual(len(set(files.values())), soundbank.FAMILIES+4)

    def test_the_songs_lie_on_the_disc_once(self):
        """The list names the sectors of every song. Two with the same samples share them."""
        random = np.random.default_rng(4)
        pcm = [random.normal(0, 900*(i+1), (4000*(i+1), 2)) for i in range(3)]
        made = [songbank.Song(samples, title, "Nobody & Friends", menu) for samples, title, menu in
                ((pcm[0], "One", False), (pcm[1], "Two (Again)", False), (pcm[0], "Three", True), (pcm[2], "Four", True))]
        with TemporaryDirectory() as tmp:
            package, disc = Fake(Path(tmp)), hub.Disc([*self.targets, hub.AUDIO])
            songbank.keep(tmp, "base", made)
            package.songs = songbank.load(tmp, "base")
            hub.fill(disc, package)
        raw = bytes(disc.data)
        lba, count, target, offset = struct.unpack_from("<4I", raw, hub.behind("songs"))
        self.assertEqual((count, disc.targets[target], offset), (1, hub.g.DRAM, hub.AT["SONGS"]))
        magic, drive, count, menu = songbank.LISTED.unpack_from(raw, lba*2048)
        self.assertEqual((magic, disc.targets[drive], count, menu), (b"NHM2", hub.AUDIO, 4, 2))
        rows = [songbank.SONG.unpack_from(raw, lba*2048+songbank.LISTED.size+i*songbank.SONG.size) for i in range(4)]
        self.assertEqual([(title.rstrip(b"\0"), artist.rstrip(b"\0")) for *_, title, artist in rows],
                         [(name, b"NOBODY AND FRIENDS") for name in (b"ONE", b"TWO (AGAIN)", b"THREE", b"FOUR")])
        for (first, sectors, level, _, _), song in zip(rows, made):
            self.assertEqual(raw[first*2048:(first+sectors)*2048], songbank.packed(song.pcm))
            self.assertAlmostEqual(level/255*songbank.loudness(song.pcm), min(songbank.LOUD, songbank.loudness(song.pcm)), delta=30)
        self.assertTrue(rows[0][0] == rows[2][0] != rows[1][0])

    def test_the_papers_lie_on_the_disc(self):
        """The table names the sectors of the credits. These begin with the lines of the port, and both have a place in memory."""
        with TemporaryDirectory() as tmp:
            package, disc = Fake(Path(tmp)), hub.Disc(self.targets)
            papers.keep(tmp, "", demo_papers.read())
            package.papers = papers.load(tmp, "")
            hub.fill(disc, package)
        raw = bytes(disc.data)
        lba, count, target, offset = struct.unpack_from("<4I", raw, hub.behind("papers"))
        self.assertEqual((disc.targets[target], offset), (hub.g.DRAM, hub.AT["PAPERS"]))
        table = papers.table_of(raw[lba*2048:][:count*2048])
        first, sectors = table["credits"]
        self.assertEqual(raw[first*2048:][:sectors*2048], papers.rolled([*papers.OWN, *package.papers["credits"]]))
        # The courses are in the order of the disc.
        self.assertEqual(table["records"][:6], [package.papers["records"].get(name, 0) for name in ("1001", "1002", "1102", "1201", "1302", "2001")])
        self.assertLessEqual(hub.AT["PAPERS"]+count*2048, hub.AT["CREDITS"])
        self.assertLessEqual(hub.AT["CREDITS"]+papers.MOST*2048, 0x1f0000)

    def test_the_covers_lie_on_the_disc(self):
        """Each magazine has the first sector of its cover, and equal ones share it. A car without blocks cannot stand on one."""
        raws = [bytes([n])*covers.BYTES for n in (7, 9)]
        rows = [dict(raw=raws[n % 2], turn=[n]*12, light=n) if n in (0, 5, 8) else None for n in range(papers.ISSUES)]
        with TemporaryDirectory() as tmp:
            papers.keep(tmp, "", demo_papers.read(), rows)
            package = SimpleNamespace(root=Path(tmp), papers=papers.load(tmp, ""), blocks=True)
            for blocks in True, False:
                package.blocks, disc = blocks, hub.Disc([*self.targets, hub.VIDEO])
                lba, count, _, _ = struct.unpack("<4I", hub.papers(disc, package, ["1001"]))
                raw = bytes(disc.data)
                found = papers.table_of(raw[lba*2048:][:count*2048])["covers"]
                self.assertEqual([n for n, cover in enumerate(found) if cover], [0, 5, 8]*blocks)
                for n in [0, 5, 8]*blocks:
                    self.assertEqual((found[n]["turn"], found[n]["light"]), ([n]*12, n))
                    self.assertEqual(raw[found[n]["sector"]*2048:][:covers.BYTES], raws[n % 2])

    def test_the_movies_lie_on_the_disc_once(self):
        """The list names the sectors of the pictures and of the sound. Two movies with the same sound share it."""
        random = np.random.default_rng(5)
        pictures = [[random.integers(0, 256, (32, 48), np.uint8), *random.integers(0, 256, (2, 16, 24), np.uint8)] for _ in range(3)]
        pcm = random.normal(0, 900, (6000, 2))
        made = [moviebank.Movie("One", pictures, pcm, "start"), moviebank.Movie("Two", pictures[:1], pcm, "drift"),
                moviebank.Movie("Three", pictures[1:], None, "", ((0, "won"), (7, "lost")))]
        with TemporaryDirectory() as tmp:
            package, disc = Fake(Path(tmp)), hub.Disc([*self.targets, hub.AUDIO, hub.FILM])
            moviebank.keep(tmp, "base", made)
            package.movies = moviebank.load(tmp, "base")
            files = {path.stem: path.read_bytes() for path in (Path(tmp)/moviebank.FOLDER).glob("*.bin")}
            hub.fill(disc, package)
        raw = bytes(disc.data)
        lba, count, target, offset = struct.unpack_from("<4I", raw, hub.behind("movies"))
        self.assertEqual((count, disc.targets[target], offset), (1, hub.g.DRAM, hub.AT["MOVIES"]))
        magic, drive, other, count, intro, first, scenes = moviebank.LISTED.unpack_from(raw, lba*2048)
        self.assertEqual((magic, disc.targets[drive], disc.targets[other], count, intro, first), (b"NHK1", hub.FILM, hub.AUDIO, 3, 1, bytes([0, 0, 2])))
        self.assertEqual(scenes[:12], bytes([0, 0, 3, 0, 7, 0, 0, 3, 255, 0, 0, 0]))
        rows = [moviebank.MOVIE.unpack_from(raw, lba*2048+moviebank.LISTED.size+i*moviebank.MOVIE.size) for i in range(3)]
        for (first, sectors, sound, sounds, *shape, _, title), row in zip(rows, package.movies["movies"]):
            self.assertEqual((title.rstrip(b"\0").decode(), shape), (row["title"], [row["pictures"], 3, 2]))
            blob = files[row["sha256"]]
            self.assertEqual(raw[first*2048:(first+sectors)*2048], blob.ljust(sectors*2048, b"\0"))
            self.assertEqual(raw[sound*2048:(sound+sounds)*2048], files[row["sound"]] if row["sound"] else b"")
        self.assertTrue(rows[0][2] == rows[1][2] and not rows[2][3])

    def test_the_style_points_know_what_every_car_can_wear(self):
        targets, made = [*self.targets, hub.VIDEO], demo.style()
        with TemporaryDirectory() as tmp:
            package, disc = Fake(Path(tmp)), hub.Disc(targets)
            self.assertEqual((hub.style(disc, package), hub.levels(package)), (bytes(16), [set()]*len(style.LOOKS)))
            for name, table in ((style.FILE, made), (career.FILE, demo.career())):
                (Path(tmp)/name).write_text(json.dumps(table))
            package.colors = demo.looks()
            for car, rims in (("COUPE", (0, 1, 3)), ("HATCH", (0, 1, 2))):
                kinds = [[dict(sha256=None, level=0, brand="")] for _ in range(bodywork.KINDS)]
                kinds[9] = [dict(sha256=None, level=level, brand="") for level in rims]
                package.blocks[car] = kinds, [""]
            package.prizes = [(900, "TEAR 1")]
            load, levels = hub.style(disc, package), hub.levels(package)
        self.assertEqual(levels, [{0}]*8+[{0, 1}, {0}]+[{1, 2, 3}]*3)
        lba, count, target, offset = struct.unpack("<4I", load)
        self.assertEqual((count, targets[target], offset), (2, hub.g.DRAM, hub.AT["STYLE"]))
        found, asked = style.unpack(bytes(disc.data[lba*2048:])), style.asked(demo.career(), made, levels)
        self.assertEqual((found["prizes"], found["stars"], found["worth"]), (package.prizes, style.stars(made["worth"]), made["worth"]))
        self.assertEqual(found["asked"], {number: stars for number, stars in asked.items() if stars})

    def test_a_garage_without_parts_has_only_tunes(self):
        with TemporaryDirectory() as tmp:
            package, disc = Fake(Path(tmp)), hub.Disc(self.targets)
            del package.index["parts"]
            hub.fill(disc, package)
        mixes = hub.CAR.unpack_from(disc.data, 16+hub.MOST["COURSES"]*hub.COURSE.size)[4]
        self.assertEqual(mixes, bytes(16))

    def test_unsuitable_packages_are_refused(self):
        def refused(message, change, **settings):
            with self.subTest(message), TemporaryDirectory() as tmp:
                package = Fake(Path(tmp), **settings)
                change(package)
                with self.assertRaisesRegex(ValueError, message):
                    hub.fill(hub.Disc(self.targets), package)

        def other_event(package):
            package.images["DragCourse.images.json"]["race.arm"] = package.images["DriftCourse.images.json"]["race.arm"]

        def other_sprint(package):
            package.images["courses/1102.json"]["race.arm"] = package.images["courses/2001.json"]["race.arm"]

        refused("another event", other_event)
        refused("another event", other_sprint)
        refused("too many courses", lambda package: None, tracks=range(1001, 1001+hub.MOST["COURSES"]-3))
        refused("cannot hold", lambda package: package.index.update(tunes=[0, 2]))
        refused("unsupported name", lambda package: package.index.update(titles={"1001": "lower case"}))

    def test_programs_without_a_menu_are_refused(self):
        self.assertEqual(hub.about(program(b"1001", 0, CIRCLE)), ("1001", 0, CIRCLE))
        good = program(b"1001", 0, CIRCLE)
        for raw in (b"nothing", good*2, good[:-4], program(b"1001", 0, CIRCLE[:9])):
            with self.assertRaises(ValueError):
                hub.about(raw)

    def test_routes_fill_the_map(self):
        points = hub.route(CIRCLE, True)
        self.assertEqual(len(points), hub.MOST["POINTS"])
        self.assertEqual((min(map(min, points)), max(map(max, points))), (0, 255))
        strip = hub.route([(120, 20+i) for i in range(200)], False)
        self.assertEqual(len(strip), hub.MOST["POINTS"])
        self.assertEqual({x for x, _ in strip}, {128})
        self.assertEqual((strip[0][1], strip[-1][1]), (0, 255))


class Drives(unittest.TestCase):
    def test_a_drive_keeps_its_line_at_another_time(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"race.json"
            replay.dump(path, line.replay([(89, 1), (2955.5, 129), (9000, 0)]))
            # A program that starts at 0 shows its first frame after 100 ms at boot.
            self.assertEqual(check_hub.recorded(path, check_hub.FIRST, 5), [(89000, 1), (2955500, 129)])
            moved = check_hub.recorded(path, 7_250_000, 5)
        self.assertEqual(moved, [(7_239_000, 1), (10_105_500, 129)])

    def test_steps_follow_each_other(self):
        first, frame = check_hub.schedule([(1, 3), (0, 2)])
        self.assertEqual((first, frame), ([(85000, 1), (185000, 0)], 5))
        self.assertEqual(check_hub.schedule([(2, 1)], frame), ([(check_hub.moment(5)-15000, 2)], 6))

    def test_a_long_run_does_not_end_in_the_middle_of_a_frame(self):
        """The board notes the times of its first 1,024 frames only. The end of a longer run once went unchecked."""
        for frame in (900, 1334):
            stamps = [round(check_hub.moment(i)) for i in range(min(frame+1, check_hub.STAMPS))]
            for after, busy in ((2000, False), (3600, True), (15000, True), (25000, False)):
                run = SimpleNamespace(stamps=stamps, costs=[17000], until=check_hub.moment(frame)+after)
                self.assertEqual(check_hub.busy(run), busy, (frame, after))
                self.assertAlmostEqual(check_hub.latest(run), check_hub.moment(frame), delta=1)

    def test_a_page_without_a_place(self):
        """A career may have a place on all four pages before two events bring one on the same page."""
        for pages, before in (((0, 1, 2, 3, 2), 3), ((1, 0, 1), 3), ((0, 1, 2, 3), 3)):
            me = SimpleNamespace(won=set())
            me.opened = lambda me=me, pages=pages: {*range(len(pages))}-me.won
            early, late, often = check_hub.climbed(me, {str(i): (page, 9) for i, page in enumerate(pages)}, lambda: me.won.add(len(me.won)))
            self.assertEqual((len(early.won), len(late.won), often), (before, len(pages), max(pages, key=pages.count)))
            self.assertLess(len({pages[i] for i in early.won}), 4)

    def test_neighbours_share_a_view_of_the_memory(self):
        places = [("ram", 9000, 100), ("ram", 100, 8), ("vram", 104, 8), ("ram", 4192, 4), ("ram", 4192, 8), ("ram", 104, 4)]
        shown, found = check_hub.views(places)
        # The place that ends 4,100 bytes behind the first one needs another view.
        self.assertEqual(shown, [["ram", 100, 4096], ["ram", 4192, 8], ["ram", 9000, 100], ["vram", 104, 8]])
        self.assertEqual(found, [(2, 0), (0, 0), (3, 0), (0, 4092), (1, 0), (0, 4)])


class Letters(unittest.TestCase):
    """check_hub.py reads the screen. It once took an O for a C, because the letter beside it stood on the dark edge of the O."""
    WIDE = 14

    def letter(self, *boxes, ink):
        light = np.zeros((12, self.WIDE))
        for top, bottom, left, right in boxes:
            light[top:bottom, left:right] = 1
        own = np.zeros(light.shape, bool)
        own[:, ink] = True
        return light, own | (np.arange(self.WIDE) > 2) & (np.arange(self.WIDE) < 10), own

    def setUp(self):
        letter = self.letter
        bars = (0, 2, 2, 10), (10, 12, 2, 10), (2, 10, 2, 4)
        self.letters = {"C": letter(*bars, ink=slice(2, 10)), "O": letter(*bars, (2, 10, 9, 10), ink=slice(2, 12)),
                        "Q": letter(*bars, (2, 10, 9, 10), (8, 12, 10, 12), ink=slice(2, 12)),
                        "M": letter((0, 12, 0, 3), (0, 3, 3, 9), (0, 12, 9, 11), ink=slice(0, 11))}

    def shown(self, text):
        rows = np.zeros((12, 10*len(text)+40))
        for i, c in enumerate(text):
            light, _, ink = self.letters[c]
            rows[:, 4+10*i:][:, :self.WIDE][ink] = light[ink]
        return rows

    def read(self, shown, text):
        return check_hub.Writing.read(self.letters, self.shown(shown), 4, text)

    def test_letters_that_touch(self):
        del self.letters["Q"]
        for text in ("OM", "CM", "MOM", "MCM", "COMMOC", "OCCO"):
            self.assertEqual(self.read(text, text), text)
        for shown, text in (("CM", "OM"), ("OM", "CM"), ("MCMO", "MOMO")):
            self.assertEqual(self.read(shown, text), shown)

    def test_a_letter_that_only_has_more_ink(self):
        """Most of an arm is where nobody asked an I for anything."""
        stem = 0, 12, 5, 7
        self.letters = {"I": self.letter(stem, ink=slice(4, 8)), "T": self.letter(stem, (0, 1, 8, 12), ink=slice(4, 12))}
        for shown, text in (("T", "T"), ("I", "T"), ("I", "I")):
            self.assertEqual(self.read(shown, text), shown)

    def test_no_guess(self):
        """Beside an M nothing is left of what makes a Q out of an O."""
        for shown, text in (("MQ", "MQ"), ("Q", "O"), ("O", "Q")):
            self.assertEqual(self.read(shown, text), shown)
        for shown, text in (("QM", "QM"), ("OM", "QM")):
            with self.assertRaisesRegex(ValueError, "nobody can tell 'Q' from 'O'"):
                self.read(shown, text)


@unittest.skipUnless(os.environ.get("BOOTHUSH_ROOT") and os.environ.get("NSFU_EXE") and ARM,
                     "set BOOTHUSH_ROOT and NSFU_EXE and install Clang for ARM for the live menu")
class Menu(unittest.TestCase):
    """The made-up garage on the board. check_hub.py runs every case on a real package."""
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        engine = ["--boothush", os.environ["BOOTHUSH_ROOT"], "--exe", os.environ["NSFU_EXE"]]
        for args in (["build.py", "--demo", "--skip-drives", "--v19", "--crew", "--ensemble", "--records", *engine,
                      "--out", cls.root/"v19"],
                     ["garage.py", "--package", cls.root/"v19", "--demo", *engine[:2]],
                     ["hub.py", "--package", cls.root/"v19", "--out", cls.root/"menu", *engine]):
            done = subprocess.run([sys.executable, "-B", ROOT/"scripts"/args[0], *args[1:]], capture_output=True,
                                  text=True, timeout=300)  # The garage alone takes two minutes on some PCs.
            if done.returncode:
                raise RuntimeError(f"{args[0]}: {done.stderr[-800:]}")
        cls.game = check_hub.Game(cls.root/"menu", cls.root/"v19")

    def test_the_programs_know_their_board(self):
        """The programs of a course also run on v19, so src names what only the board of the menu has."""
        abi = json.loads((self.game.root/(hub.BOARD+".lock.json")).read_bytes())["guest_abi"]
        named = {name: int(value, 16) for file in ("race.c", "sounds.h", "mixer.c") for name, value in re.findall(
            r"#define (\w+) (?:WORD\()?0x([0-9a-f]+)u", (ROOT/"src"/file).read_text(encoding="utf-8"))}
        arm60, arm7 = (abi["aica_bases"][cpu] for cpu in ("3do.cpu_arm60", "dreamcast.aica_arm7"))
        self.assertEqual((named["PLAY_AXES"], named["SOUND_RAM"], named["VOLUME"]),
                         (abi["arm60_play_axes"], arm60["memory"], arm7["registers"]+abi["aica_common_offset"]))
        # Of the chip: which channel the program asks for, and its place in the samples.
        self.assertEqual((named["LISTEN"]-named["VOLUME"], named["PLACE"]-named["VOLUME"]), (12, 20))

    def test_menu(self):
        names = ["back again", "another car", "own parts", "drag", "sprint", "reverse", "race options", "pause", "save file", "options",
                 "instruments", "damaged disc", "camera", "hand brake", "look back", "other cars", "car on loan", "first event", "lost event",
                 "locked vinyl", "sounds", "stick", "music", "sound page", "movies", "story movies", "part paints", "locked paint", "wide body",
                 "unique parts", "rankings", "magazines", "covers", "players", "sparks", "jump"]
        folder = self.root/"runs"
        folder.mkdir()
        results = dict(check_hub.check(self.game, names, 4, folder, jobs=3))
        self.assertEqual({name: result for name, result in results.items() if isinstance(result, Exception)}, {})
        self.assertEqual(results["back again"]["title"], "SOUTH LOOP")
        self.assertEqual(results["drag"]["title"], "TEST MILE")
        self.assertEqual(results["sprint"]["title"], "RIVER RUN")
        self.assertEqual(results["reverse"]["title"], "SOUTH LOOP")
        self.assertEqual(len(results["race options"]["rival_metres"]), 3)
        self.assertLess(results["pause"]["lever"], results["pause"]["gear"])
        # The mirror has no place in the picture. The check looks into its memory instead.
        self.assertEqual(set(results["instruments"]["percent_of_their_places"]), set(check_hub.SHOWN)-{"mirror"})
        self.assertEqual(results["save file"], dict(car="HATCH", tune=1))
        self.assertEqual((results["car on loan"]["title"], results["car on loan"]["car"]), ("RIVER RUN", "COUPE"))
        self.assertEqual((results["first event"]["event"], results["first event"]["cash"]), (1, 500))
        self.assertEqual(results["locked vinyl"], dict(vinyl="TEAR 1", points=900, unique="COMET 1"))
        self.assertEqual(results["unique parts"]["prizes"], [("part", 6, 0), ("body", 9, 5)])  # The second choice of both events.
        self.assertEqual((results["rankings"]["places"], results["covers"]["magazines"]), ([5, 6, 0, 9], [1, 3]))
        self.assertEqual((results["magazines"]["parts"], results["magazines"]["looks"]), (1, 1))
        self.assertGreater(results["sparks"]["sparks"], results["sparks"]["dots"])
        self.assertEqual((results["jump"]["title"], results["jump"]["metres"], results["jump"]["jumps"]), ("RIVER RUN", 616, 1))
        self.assertEqual(results["sounds"]["car"], "HATCH")
        self.assertEqual((results["music"]["songs"], results["sound page"]["song"]), (5, "SLOW LANE"))
        self.assertEqual(results["movies"]["movies"], 8)
        self.assertEqual(results["story movies"]["movies"], ["THE ONLY CAR IN TOWN", "NOODLES AGAIN", "OPEN ALL NIGHT", "SHIFT IN THE GREEN",
                                                             "HOLD IT SIDEWAYS", "NOODLES AGAIN"])

    def test_the_menu_leads_to_the_same_race(self):
        (_, facts), = check_courses.check(self.root/"v19", [1201], disc=self.root/"menu")
        if isinstance(facts, Exception):
            raise facts
        self.assertEqual((facts["place"], facts["perfect"], facts["cleared"], facts["late"]), (1, 5, 2, 0))
        self.assertLess(facts["menu"]["p95_ms"], facts["menu"]["slowest_ms"])

    def test_replay_counts_the_frames_of_every_program(self):
        keys, _ = check_hub.schedule(check_hub.BOOT+check_hub.OPEN_RACE+check_hub.start(tracks=1)+[(check_hub.GAS, 1)])
        result = replay.run(self.game.root, self.root/"replay", 5, [(us/1000, value) for us, value in keys], "off")
        self.assertEqual((result["loads"], result["late"], result["state"]["phase"]), (1, 0, 1))
        self.assertGreater(result["frames"], result["state"]["frame"])


if __name__ == "__main__":
    unittest.main()
