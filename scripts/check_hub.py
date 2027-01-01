# SPDX-License-Identifier: Apache-2.0
"""Drive the menu of a v22 package and compare what it switches with its disc and the v19 package.

Each case boots the board, replays keys and stops in the middle of a race or a
menu page. The board's memories then show whether the claim holds. The player's
Circuit.sav is never touched.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from functools import partial
from hashlib import sha256
from itertools import islice
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np

import bodywork
import cast
import career as story
import city
import covers
import garage as g
import hub
import instruments
import line
import looks
import movie
import moviebank
import nsfu_machine as machine
import papers
import parts
import polygons
import saves
import shapes
import skins
import songbank
import soundbank
import stickers
import style as points
from chassis import Levels
from replay import FIELD_NAMES, FIELDS, METRO_FIELDS, METRO_NAMES, NO_WINDOW, dump, require
import visuals

GAS, BRAKE, LEFT, RIGHT, SHIFT_UP, PAUSE, NITRO, RESTART, SPACE = 1, 2, 4, 8, 32, 64, 128, 256, 512
HAND, BEHIND, CAMERA, DISPLAY = 1024, 2048, 4096, 8192  # Only the board of the menu has these keys.
OLD_KEYS = 1023  # And v19 has all others.
UP, DOWN = GAS, BRAKE
KEY_BITS = 16
CIRCUIT, ATTACK, KNOCKOUT, DRIFT, DRAG, SPRINT, FREE = range(7)  # The last one is a way to drive the circuits and the sprints.
STATE = FIELDS+METRO_FIELDS
SESSION = """magic boots frames late racing course wanted event pro car tune mesh mesh_car kit_car fitted
error""".split()
BLOCKS = 3+2*hub.MOST["KINDS"]  # Words behind the parts of the course: which blocks are on display, and all in memory.
RIDERS = 2*hub.MOST["RIDERS"]+1  # Words behind those: the other cars of the next race, those in memory, and a count.
SKIN = 4  # Words behind those: where the picture on the paint lies, the blocks that have their places on it, and the windows of two bodies.
SOUNDS = len(soundbank.GROUPS)  # Words behind those: which groups of sounds are in memory.
SONG = "song place fed busy shown".split()  # And the song that plays, as in src/songs.h.
RECORDS = 256
CAREER = 130  # The first word of the career on the save page. The order is that of Career in src/career.h.
CAREER_WORDS = 13
CHOICE = 27  # The car of the quick races, counted from one.
OPTIONS = CAREER+CAREER_WORDS  # What the options page has set, and after it the first eight keys, as in src/options.h.
LOOK = OPTIONS+2  # The look of every car, as in src/looks.h.
DRESS = LOOK+24  # The look in the career, and the paints, tints and lights that the player has paid for.
COAT = DRESS+4  # The parts of the body of every car, as in src/bodywork.h.
SHELL = COAT+48  # The same for the career, with the level of each part and all that the player owns.
STYLE = 1+skins.LAYERS*25  # Words behind these records in the save of the menu: a mark, the vinyls of 24 cars and of the career, style points,
STUCK = STYLE+1  # and the stickers of 24 cars and of the career.
TUNED = STUCK+stickers.WORDS*25  # Then what the player has changed in the list of songs, the volumes, and whose turn it is.
FILMED = TUNED+4  # And the movies: a bit for each one that is turned off, and for each that the career has shown. Then the last four keys.
RULES = FILMED+3  # What the player has changed about each kind of quick race, as in src/quick.h.
TOLD = RULES+FREE+1  # And the statistics of src/stats.h: starts, wins and style points of four kinds of races, then two sums.
ACCENTS = TOLD+14  # Behind them, the colours of single parts of the 24 cars and of the one in the career, as in src/looks.h.
PRIZES = ACCENTS+25  # And the unique parts that the player has won in the career, as in src/career.h: the events that gave one, and what it was.
NAME = PRIZES+2  # Then the player's name, a bit for each magazine of the career, and another one for each that is new. See src/papers.h.
ISSUED = NAME+3
PLACE = ISSUED+2  # And the player's place among all of src/players.h.
EXTRAS = PLACE+1
MIXED = 3*len(Levels._fields)  # Bits of a mix of parts, as in src/parts.h.
WINDOWS, NEON = 3, 4  # Groups on the page of looks, behind the finishes of the paint.
RUN_NEXT, RUN_WON, RUN_LOST = 1, 2, 3  # States of the event that is on its way.
# What a dedicated build may show otherwise: times in microseconds, and the
# wind streaks, whose generator runs freely from power on.
CLOCKS = {"render_us", "max_us", "sim_us", "wind"}
# These also hold the last picture of a menu.
TOTALS = {"four_frames", "intersections", "wet_lights", "sidewalks", "returns", *(f"{name}_frames" for name in METRO_NAMES)}
# These depend on the other cars. A long one is no longer drawn when it is a little farther from the camera.
SIGHTS = {"visible", "four_frames", *(f"{name}_{count}" for name in METRO_NAMES for count in ("tri", "frames"))}
# These depend on the camera. The nose of the car is measured against the picture, which tips with the road.
EYES = SIGHTS | {"view", "camera_x", "camera_y", "camera_z", "pitch", "horizon", "intersections", "wet_lights", "sidewalks", "returns"}
FAR, CLOSE, BUMPER = (0, 0), (1, 32), (3, 256)  # The number of a view, and its bit among the options.
JUMP = 4  # The view from the roadside has no such bit.
# The rows of the page INSTRUMENTS: the bit that hides one, and where it is on the screen. The mirror is on another layer, and the
# leader board has names that differ from race to race, but not its distances.
SHOWN = dict(gauges=(1024, (478, 622, range(344, 464, 8)), (190, 450, (426, 430, 464))), map=(4, (20, 120, range(368, 456, 8))),
             mirror=(16,), position=(2048, (18, 94, range(18, 40, 4))), places=(8, (120, 168, range(48, 108, 6))),
             laps=(4096, (484, 620, range(18, 40, 4))), splits=(8192, (508, 612, range(48, 60, 4))),
             style=(16384, (486, 614, range(93, 108, 4))))
HIDDEN = sum(bit for bit, *_ in SHOWN.values())
SHARP = 32768  # The row behind them, which turns off the blur.
WATCHING = {2: 131072, 1: 65536}  # And the last one: how many steps to the right lead to no camera for jumps, or to one for more of them.
UNWATCHED = WATCHING[2]
# These count from the start of a program.
STEPS = {"request", "reply", "frame", "tick"}
FIRST = 100000  # The first frame of a program that boots the board, in microseconds.
LEAD = 30000  # From the start of a program to its first frame.
STAMPS = 1024  # So many frames of a program have their times in its memory.
COUNTDOWN = 81  # Frames from a restart to GO.
RACING, PAUSED, RESULTS = 2, 3, (4, 5)  # Phases.
LOOKING = g.DRAM, 0x180000+4*(len(STATE)+3), 4  # Whether the player looks back, one of the words behind those of STATE.
FUMES = g.DRAM, LOOKING[1]+8, 12  # The clouds of smoke since the start, the bangs in the exhaust, and the pictures with a purge.
BLUR = g.DRAM, LOOKING[1]+20, 4  # What the PS1 GPU gets in front of the street: a mark for the blur, or nothing. As in src/blur.h.
JUMPED = g.DRAM, LOOKING[1]+72, 20  # The lens in pixels, the jumps of the player's car, the pictures of them from the roadside, where the last
# of these began, and how many pictures the slow motion has added. As in src/jumps.h.
CARS = [("dreamcast.vram_8m", 0x500000+1280*y, 1280) for y in range(60, 440, 8)]  # Some lines of the layer with the cars.
ROOM = g.DRAM, 0x180000+4*len(STATE), 4  # And what is behind the car in the menu: a street, one of the rooms, or a cover.
BARE = g.DRAM, hub.AT["SESSION"]+len(hub.session([0]*len(hub.PARTS)))-24, 4  # Near the end of the session: the race has no instruments.
RIMS = g.DRAM, BARE[1]+4, 8  # Behind it: what paint the rims in both rows of blocks have, as in src/rims.h.
TRACK = g.DRAM, RIMS[1]+8, 8  # Then how much further out than usual those wheels stand, for a wide body.
IRON = 118, 122, 130  # The colour of better brakes without a paint, from that file.
MIRROR = [(f"sega32x.fb_dram_{i}_128k", 0, 8192) for i in range(2)]  # The mirror has both pictures of the 32X to itself.
DARK = 510 << 22 | 18 << 16 | 12  # What a wall shows while its picture is missing, as in src/pictures.h.
GEARBOX = "nes.mmc5_exram_1k", 0xf0  # The five shift points that front_gears of src/front.h writes.
PRO_RUN = 26  # The word of the records with the best run on strip 1201 against the fastest rivals.
KEYBOARD = "ABCDEFGHIJKLMNOPQRSTUVWXYZ- <>0123456789"  # The page of the name, as in src/name.h. The third row ends with erase and OK.
DRIVES = hub.COURSES+"/drives.json"  # Which courses the drives of courses.py belong to, and how long they are.
VIEW, VIEWS = 4096, 128  # After a run BootHush gives at most 128 views of its memory, each of up to 4 KiB.
# The notes of the street program, and one line of each of the sixteen rows of tiles that they are about.
WALLS = [(visuals.DEST["pictures.bin"], visuals.OFFSET["pictures.bin"], city.CELL**2),
         *(("ps1.vram_1m", 2048*(city.CELL*row+9)+2*768, 16*city.CELL) for row in range(16))]


def tap(key, times=1):
    """Press and release a key. Every number in a list of steps is a 30 Hz frame."""
    return [(key, 2), (0, 2)]*times


def step(count):
    return tap(RIGHT if count > 0 else LEFT, abs(count))


def pad(right=0, gas=0, brake=0):
    """A gamepad: how far its stick leans to the right, up to 127, and how far its triggers are pulled, up to 255.
    Their keys are down as well. Above the keys lies the word that the board has for the guest."""
    keys = GAS*(gas > 0) | BRAKE*(brake > 0) | RIGHT*(right > 0) | LEFT*(right < 0)
    return keys | (right & 255 | brake << 16 | gas << 24) << KEY_BITS


ROWS = 0x100000, 0x5a0000  # Of the blocks in the memory of the PowerVR2, as in src/blocks.h.
RIM = shapes.BLOCKS.index("rims")
SKINS = 0x2de000, 0x77e000  # Of the picture on the paint of a car with vinyls, as in src/livery.h.
FIELD = [0x380000+i*cast.BYTES for i in range(5)]+[0x480000]  # The other cars in the same memory, as in src/field.h.
BOOT = [(0, 15)]
# From below, for the career comes first on a disc that has one.
OPEN_RACE = tap(UP, 4)+tap(SPACE)
OPEN_GARAGE = tap(UP, 3)+tap(SPACE)
OPEN_BODY = OPEN_GARAGE+tap(DOWN, 3)+tap(SPACE)
QUIT = tap(PAUSE)+tap(UP)+tap(SPACE, 2)  # The last row of a pause leaves the race, and asks before it does.
LEAVE = QUIT+[(0, 4)]  # From a race to its menu page.
OPEN_SOUND, OPEN_MOVIES, OPEN_PLAYERS = (tap(UP)+tap(SPACE)+move+tap(SPACE) for move in (tap(DOWN, 5), tap(DOWN, 6), tap(UP, 2)))  # From the options.
OPEN_EVENTS = tap(SPACE)+[(0, 10)]  # The career with its map. Without a car, it opens where it goes on.
START_FIRST = OPEN_EVENTS+tap(SPACE)+[(0, 10)]  # A new career. It opens with the briefing of its first event.
BUY_CAR = OPEN_EVENTS+[(0, 30)]+tap(DOWN)+tap(SPACE)+[(0, 10)]  # Behind that event, the first car on offer.
START_EVENT = (tap(SPACE)+[(0, 10)])*2  # From the row of an event to its briefing and to its race.
TO_SPRINT, TO_FREE = -2, -1  # Steps along the events of the race page. To the left of the first one are the last ones.


def choose(events=0, tracks=0, turn=0, *more):
    """From START on the race page and back to it: move its choices by some places. More of them are the laps, the rivals, their
    skill, the traffic, and whether anybody catches up."""
    moves = events, tracks, turn, *more
    # The way down from the last row leads to the first one.
    return [press for count in moves for press in tap(DOWN)+step(count)]+tap(UP, len(moves))


def start(*moves, **named):
    """The same, and then the race."""
    return choose(*moves, **named)+tap(SPACE)


def fit(cars, tunes):
    """From the garage page to the race page with another car, which takes a moment to load."""
    # The way there is the last row, right before the first one.
    return step(cars)+[(0, 30)]+tap(DOWN)+step(tunes)+tap(UP, 2)+tap(SPACE)


def mixture(levels, unique=()):
    """A mix of parts, as in src/parts.h: two bits for the level of each part, and then one for each unique part."""
    return sum(level << 2*i for i, level in enumerate(levels)) | sum(1 << 2*len(Levels._fields)+Levels._fields.index(part) for part in unique)


def assemble(levels):
    """From the garage page to the race page with a mix of parts for a car that had stock ones. Behind level 3 come the unique ones."""
    # The smallest bottle of nitrous is always on board.
    counts = levels._replace(nitrous=max(0, levels.nitrous-1))
    return (tap(DOWN, 2)+tap(SPACE)+[press for count in counts for press in tap(RIGHT, count)+tap(DOWN)] +
            [(0, 10)]+tap(PAUSE)+tap(UP, 3)+tap(SPACE))


class Palette:
    """The page with the paints, tints and neon lights, and where its cursor is. Above them one can pick a single part."""
    COLUMNS = 10
    PARTS, WIDE = ("spoiler", "rims", "exhaust", "brakes"), 22  # The colours of a part are in longer rows.

    def __init__(self, table):
        self.counts = looks.HEAD.unpack_from(table)[1:]
        self.row = self.column = self.part = 0
        self.kept = [0]*(1+len(self.PARTS))  # What each part has. The first one is the whole car.

    def cells(self, group):
        """The paints, or the tints or lights behind the cell that stands for none."""
        return self.counts[group]+(group >= WINDOWS and self.counts[group] > 0)

    def lines(self, group):
        return -(-self.cells(group)//self.COLUMNS)

    def number(self, group, cell):
        """What the save page calls a cell. The paints count through all finishes."""
        return cell if group >= WINDOWS else sum(self.counts[:group])+cell+1

    def look(self, *picks):
        """The word for a paint, a tint and a light, each a group and a cell."""
        return sum(self.number(group, cell) << {WINDOWS: 8, NEON: 13}.get(group, 0) for group, cell in picks)

    def go(self, group, cell, press=tap):
        """The keys that move the cursor to a cell. First to its row, then along it."""
        line, column = divmod(cell, self.COLUMNS)
        return self.move(sum(map(self.lines, range(group)))+line, column, min(self.COLUMNS, self.cells(group)-line*self.COLUMNS)-1, press)

    def move(self, row, column, last, press):
        """To a cell of a row that ends with the cell last."""
        down, right = row-self.row, column-min(self.column, last)
        self.row, self.column = row, column if right else self.column  # It comes back out of a short row.
        return press(DOWN if down > 0 else UP, abs(down))+press(RIGHT if right > 0 else LEFT, abs(right))

    def open(self):
        """The page begins with the colours of the whole car. Its paint is still the first one."""
        self.row = self.column = self.part = 0
        return tap(SPACE)

    def colours(self, part):
        """How many there are for one of PARTS, counted from one. A spoiler takes the paints."""
        return sum(self.counts[:WINDOWS]) if part == 1 else self.counts[4+part]

    def dye(self, part, number, press=tap):
        """The keys that give a part a colour. Zero is the way it comes. On the way to another part the cursor leaves the colours, and
        behind it, it lies on the one that this part has."""
        keys = []
        if part != self.part:
            on_offer = [0, *(i for i in range(1, 1+len(self.PARTS)) if self.colours(i))]
            keys = press(UP, self.row+1)+along(on_offer.index(part)-on_offer.index(self.part), len(on_offer), press)+press(DOWN)
            self.part, (self.row, self.column) = part, divmod(self.kept[part], self.WIDE)
        row, column = divmod(number, self.WIDE)
        self.kept[part] = number
        return keys+self.move(row, column, min(self.WIDE, 1+self.colours(part)-row*self.WIDE)-1, press)+press(SPACE)

    def word(self):
        """What the save page has for the parts."""
        return sum(number << 8*i for i, number in enumerate(self.kept[1:]))


def along(steps, count, press=tap):
    """The shorter way along a row whose ends meet."""
    steps %= count
    return press(RIGHT, steps) if 2*steps <= count else press(LEFT, count-steps)


def typed(text, leave=True, press=tap):
    """The keys for a text on the page of the player's name, from its first letter to the one that ends it."""
    keys, row, column = [], 0, 0
    for c in text+">"*leave:
        new, there = divmod(KEYBOARD.index(c), 10)
        keys += press(DOWN if new > row else UP, abs(new-row))+along(there-column, 10, press)+press(SPACE)
        row, column = new, there
    return keys


def broad(text, size=1):
    """The width of a text in pixels, as h_advance() in src/instruments.h has it, and front_title() in src/front.h for size 2."""
    return sum({" ": 10, "I": 14}.get(c, 20) if size == 2 else story.advance(c) for c in text)


class Writing:
    """Texts that belong on the screen, each with its left edge, its upper edge and maybe its size. A space at the end of one
    makes sure that nothing follows. peek is for the run."""
    ROWS = 2, 14  # Of a letter. Hardly anything is above or below.
    APART = 3  # Two letters with less than this between them look the same.

    def __init__(self, game, *texts):
        self.texts = [(*text, 1)[:4] for text in texts]
        self.lines = sorted({y+size*row for _, y, _, size in self.texts for row in range(*self.ROWS)})
        self.peek = [("ps1.vram_1m", 2048*y, 2*640) for y in self.lines]
        load = dict(zip(hub.PARTS, game.courses[0]["parts"]))["surface.vram"]
        raw = game.read(load["lba"], load["sectors"])
        sheet = np.stack([np.frombuffer(raw, np.uint8, 256, 2048*(256+v)+2*896) for v in range(208, 256)])
        cells = {c: sheet[16*(i//18):, 14*(i % 18):][slice(*self.ROWS), :14] for i, c in enumerate(instruments.LETTERS)}
        # How bright each colour is, and which pixels count. Those from 160 on let the picture behind them through, and a letter
        # beside this one may be anywhere but in its middle.
        light = np.max([np.frombuffer(raw, "<u2", 256, 2048*511) >> shift & 31 for shift in (0, 5, 10)], 0)*(np.arange(256) > 0)/31
        middle = (np.arange(14) > 2) & (np.arange(14) < 10)
        ink = {c: (0 < cell) & (cell < 160) for c, cell in cells.items()}
        self.letters = {c: (self.clear(light[cell]), ink[c] | (cell == 0) & middle, ink[c]) for c, cell in cells.items()}

    @staticmethod
    def clear(light):
        """What is behind the letters may have some light of its own. This leaves it out."""
        return np.clip((light-.4)/.6, 0, 1)

    @classmethod
    def read(cls, letters, rows, at, text, size=1):
        """The letters in these rows, from this column on. Each one in letters has its light, the pixels that count, and its ink.

        A letter is wider than the step to the next one, so some of its pixels have the ink of the letters beside it. These do not
        count, for any letter. If the rest cannot tell the right one from another, that is an error and not a guess. Where the right
        one has ink, every other letter has to answer for it too."""
        places, found = [], ""
        for c in text:
            places.append(at-4*(c == "." and size == 1))
            at += broad(c, size)//size
        for i, (x, c) in enumerate(zip(places, text)):
            if c not in letters:
                found += "?" if c == " " and rows[:, x+3:x+5].max() > .5 else c
                continue
            free = np.ones_like(letters[c][2])
            for step, other in ((place-x, other) for j, (place, other) in enumerate(zip(places, text)) if j != i and other in letters):
                if abs(step) < 14:
                    free[:, max(step, 0):14+min(step, 0)] &= ~letters[other][2][:, max(-step, 0):14-max(step, 0)]
            here, (usual, _, ink) = rows[:, x:][:, :14], letters[c]
            wrong, apart = ({letter: float((abs(shade-seen)*((known | ink) & free)).sum()) for letter, (shade, known, _) in letters.items()}
                            for seen in (here, usual))
            same = [letter for letter in letters if letter != c and apart[letter] < cls.APART]
            require(not same, f"nobody can tell {c!r} from {''.join(same)!r} in {text!r}, letter {i+1}")
            found += min(wrong, key=wrong.get)
        return found

    def check(self, run, first=0):
        """Read them again, with the widths of the letters that belong there."""
        picture = np.stack([np.frombuffer(raw, "<u2") for raw in run.peeked[first:first+len(self.lines)]])
        light = np.pad(np.max([picture >> shift & 31 for shift in (0, 5, 10)], 0), ((0, 0), (4, 40)))
        for x, y, text, size in self.texts:
            rows = light[[self.lines.index(y+size*row) for row in range(*self.ROWS)], x % size::size]
            at = (x+4)//size
            rows = self.clear(rows/max(rows[:, at:at+broad(text, size)//size+4].max(), 12))
            found = self.read(self.letters, rows, at, text, size)
            require(found == text, f"the screen says {found!r} in place of {text!r} at {x}, {y}")


def clock(x, y, ticks):
    """The texts of h_clock() in src/instruments.h."""
    return (x-2, y, f"{ticks//3600:02}"), (x+24, y, f"{ticks//60 % 60:02}"), (x+50, y, f"{ticks % 60*5//3:02}")


class Sheet:
    """The page with the vinyls of a car: its layers, and where its cursor is. No layer is locked."""
    LAYER, KIND, VINYL, INK = range(4)  # Its rows. The last one is the first of the colours.
    COLUMNS = 16

    def __init__(self, offers):
        self.offers = offers
        self.layers = [[None, [1, 0, 2]] for _ in range(skins.LAYERS)]  # A vinyl, and its colours. These are the first ones.
        self.row, self.layer = self.KIND, 0

    def on_offer(self, group=None):
        """The page leaves out what another layer has."""
        taken = [row["number"] for i, (row, _) in enumerate(self.layers) if row and i != self.layer]
        return [row for row in self.offers if row["number"] not in taken and group in (None, row["group"])]

    def go(self, row, press=tap):
        keys = press(DOWN if row > self.row else UP, abs(row-self.row))
        self.row = row
        return keys

    def turn(self, layer, press=tap):
        """To another layer."""
        keys = self.go(self.LAYER, press)+along(layer-self.layer, skins.LAYERS, press)
        self.layer = layer
        return keys

    def lower(self, press=tap):
        """Exchange the layer with the one below. The cursor stays with it."""
        there = (self.layer+1) % skins.LAYERS
        self.layers[self.layer], self.layers[there] = self.layers[there], self.layers[self.layer]
        self.layer = there
        return self.go(self.LAYER, press)+press(SPACE)

    def pick(self, vinyl, press=tap):
        """First to its kind, which begins behind the choice of none, and there to the vinyl."""
        kinds = [None, *dict.fromkeys(row["group"] for row in self.on_offer())]
        now = self.layers[self.layer][0]
        steps = kinds.index(vinyl["group"])-kinds.index(now and now["group"])
        kind = self.on_offer(vinyl["group"])
        keys = self.go(self.KIND, press)+along(steps, len(kinds), press)
        if steps:
            now = kind[0]
        keys += self.go(self.VINYL, press)+along(kind.index(vinyl)-kind.index(now), len(kind), press)
        self.layers[self.layer][0] = vinyl
        return keys

    def dye(self, i, ink, press=tap):
        """Another colour, in the table that Space opens."""
        inks = self.layers[self.layer][1]
        (row, column), (new, there) = divmod(inks[i], self.COLUMNS), divmod(ink, self.COLUMNS)
        # The last line can be short, so go along the upper one of both.
        line, inks[i] = min(row, new), ink
        return (self.go(self.INK+i, press)+press(SPACE)+press(UP, row-line)+press(RIGHT if there > column else LEFT, abs(there-column)) +
                press(DOWN, new-line)+press(SPACE))

    def words(self):
        """What the save page has for the layers."""
        return tuple(row["number"] | inks[0] << 10 | inks[1] << 17 | inks[2] << 24 if row else 0 for row, inks in self.layers)


class Labels:
    """The page with the stickers of a car, and where its cursor is. No zone is locked. offered are the makers of a career, and body
    is the wide one that the car wears, counted from one."""
    ZONE, LAYOUT, PLACE, MAKER, COLOUR, ROWS = range(6)

    def __init__(self, game, car, offered=None, body=0):
        windows, _, places = game.places(car)
        self.offered = range(len(game.makers())) if offered is None else offered
        # The layouts of each zone that the car has, as the number of places in each. A window has one.
        self.zones = {zone: [1] for zone, sector in zip(stickers.ZONES, windows) if sector}
        self.zones.update((zone, [count if any(places[stickers.numbered(first+i, body)]["pieces"] for i in range(count)) else 0
                                  for count, first in layouts])
                          for zone, layouts in stickers.LAYOUTS.items())
        self.zones = {zone: layouts for zone, layouts in self.zones.items() if any(layouts)}
        self.worn, self.small = {}, set()
        self.row, self.zone, self.spot, self.black = self.ZONE, next(iter(self.zones)), 0, 0

    def go(self, row, press=tap):
        steps, self.row = (row-self.row) % self.ROWS, row
        return press(DOWN, steps) if 2*steps <= self.ROWS else press(UP, self.ROWS-steps)

    def layout(self, zone):
        """Whether a zone has its smaller places. Some cars lack one or the other."""
        return (zone in self.small) == bool(self.zones[zone][zone in self.small])

    def look(self, spot):
        """The page takes the colour of the sticker in a place."""
        self.spot = spot
        self.black = self.worn.get((self.zone, spot), self.black) & stickers.BLACK

    def turn(self, zone, press=tap):
        """To another zone of the car."""
        zones = list(self.zones)
        if zone == self.zone:
            return []
        keys = self.go(self.ZONE, press)+along(zones.index(zone)-zones.index(self.zone), len(zones), press)
        self.zone = zone
        self.look(0)
        return keys

    def arrange(self, small, press=tap):
        """To the larger or the smaller places of a zone that has both."""
        if small == self.layout(self.zone) or not all(self.zones[self.zone]):
            return []
        self.small ^= {self.zone}
        self.look(0)
        return self.go(self.LAYOUT, press)+press(RIGHT)

    def place(self, spot, press=tap):
        steps = spot-self.spot
        self.look(spot)
        return self.go(self.PLACE, press)+along(steps, self.zones[self.zone][self.layout(self.zone)], press) if steps else []

    def pick(self, maker, black, press=tap):
        """The sticker of a maker for this place."""
        rear = [0] if self.zone == "rear window" else []  # What the car comes with. Every other place is empty at first.
        choices = [stickers.BARE if rear else 0, *rear, *(1+i for i in self.offered)]
        now = self.worn.get((self.zone, self.spot), 0) & ~stickers.BLACK
        keys = self.go(self.MAKER, press)+along(choices.index(1+maker)-choices.index(now), len(choices), press)
        if black != bool(self.black):
            keys += self.go(self.COLOUR, press)+press(RIGHT)
        self.black = stickers.BLACK*black
        self.worn[self.zone, self.spot] = 1+maker | self.black
        self.small = self.small | {self.zone} if self.layout(self.zone) else self.small-{self.zone}
        return keys

    def words(self):
        """What the save page has for them."""
        return stickers.words(self.worn, self.small)


class Game:
    """A v22 package, its disc catalogue and the v19 package that it came from."""
    def __init__(self, package, original=None):
        self.root = Path(package).resolve(strict=True)
        self.manifest = machine.read(self.root/"nsfu.images.json")
        require(self.manifest["board_id"] == hub.BOARD, "expected a v22 package")
        lock = machine.lock_data(self.root/(hub.BOARD+".lock.json"), hub.BOARD)
        self.targets = lock["guest_abi"]["media_targets"]
        self.disc = self.root/self.manifest["media"]["path"]
        self.original = original and Path(original).resolve(strict=True)
        raw = self.read(0, -(-hub.INDEX//hub.SECTOR))
        magic, self.sectors, courses, cars = struct.unpack_from("<4s3I", raw)
        require(magic == b"NHB1" and self.sectors*hub.SECTOR == self.disc.stat().st_size, "invalid disc")

        def loads(blob):
            return [dict(zip(("lba", "sectors", "target", "offset"), row)) for row in struct.iter_unpack("<4I", blob)]

        self.courses, self.cars = [], []
        for i in range(courses):
            name, title, event, metres, _, parts, _ = hub.COURSE.unpack_from(raw, 16+i*hub.COURSE.size)
            self.courses.append(dict(name=name.rstrip(b"\0").decode(), title=title.rstrip(b"\0").decode(),
                                     event=event, metres=metres, parts=loads(parts)))
        for i in range(cars):
            at = 16+hub.MOST["COURSES"]*hub.COURSE.size+i*hub.CAR.size
            name, tunes, *blobs = hub.CAR.unpack_from(raw, at)
            self.cars.append(dict(name=name.rstrip(b"\0").decode(), tunes=tunes,
                                  **{key: loads(blob)[0] for key, blob in zip(("mesh", "kit", "mixes", "shapes", "vinyls"), blobs)}))
        self.career, self.briefings, self.looks, *self.rooms, self.cast, self.style, self.brands, self.sounds, self.songs, self.movies, self.papers = loads(
            raw[hub.behind("career"):hub.INDEX])

    def read(self, lba, sectors):
        with self.disc.open("rb") as file:
            file.seek(lba*hub.SECTOR)
            return file.read(sectors*hub.SECTOR)

    def windows(self, load, part=""):
        """Places in memory that hold a loaded image, with the bytes that belong there."""
        raw = self.read(load["lba"], load["sectors"])
        if part == "surface.vram":
            # The first 640 columns are the picture, with the palettes of the walls below. To the right are the pages
            # of the road and the lights, and below also the one of the instruments. A race loads the walls between them.
            spans = [(2048*y+x, 256) for y in range(20, 512, 60) for x in ((1280, 1792) if y >= 256 else (1280,))]
            # The palettes leave a gap for the mask of the spray.
            spans += [(2048*(city.TOP+row)+x, size) for row in (0, city.ROWS//2, city.ROWS-1) for x, size in ((0, 1024), (1056, 224))]
        else:
            # A race program changes the variables at its end.
            size = len(raw)*3//4 if part == "race.arm" else len(raw)
            # The street program keeps notes in the first cell of the pictures.
            start = 1024 if part == "pictures.bin" else 0
            spans = [(max(start, size*i//8 & ~255), 1024) for i in range(8)]
        return [(self.targets[load["target"]], load["offset"]+at, raw[at:at+size]) for at, size in spans]

    def wardrobe(self, car):
        """The parts of the body that a car can wear: rows of a sector, its number of sectors, a level and a brand for each kind."""
        load = self.cars[car]["shapes"]
        raw = self.read(load["lba"], load["sectors"])
        _, _, *first, _ = bodywork.HEAD.unpack_from(raw)
        rows = [bodywork.SHAPE.unpack_from(raw, bodywork.HEAD.size+i*bodywork.SHAPE.size) for i in range(first[-1])]
        return [rows[a:b] for a, b in zip(first, first[1:])]

    def shown(self, car, numbers):
        """The first sector of each block of a car with these parts, or zero. Nobody sees what a wide body has in its own block."""
        return [0 if numbers[0] and kind in shapes.OWN else row[number][0] for kind, row, number in zip(shapes.BLOCKS, self.wardrobe(car), numbers)]

    def block(self, kind, row, lba, sectors):
        """Windows like the ones above for a block in one of its two places. The guest writes to its list of triangles."""
        raw = self.read(lba, sectors)
        triangles, texture = shapes.HEAD.unpack_from(raw)[6:8]
        at = ROWS[row]+sum(list(shapes.ROOM.values())[:kind])
        return [(hub.VIDEO, at+first, raw[first:min(first+512, end)])
                for first, end in ((0, triangles), (texture, len(raw)), ((texture+len(raw))//2 & ~3, len(raw)))]

    def rims(self, car, number, colour=None, calipers=None):
        """Windows on the whole picture of some rims, once for each of its places. colour and calipers are what the player painted
        them and the brakes behind them with. None is as the disc has them."""
        lba, sectors, *_ = self.wardrobe(car)[RIM][number]
        raw = self.read(lba, sectors)
        texture, surface = shapes.HEAD.unpack_from(raw)[7:9]
        size = 8 << (surface & 7), 8 << (surface >> 3 & 7)
        texels = np.frombuffer(raw, "<u2", size[0]*size[1], texture).reshape(size)
        shares = np.frombuffer(raw, np.uint8, texels.size, texture+texels.nbytes).reshape(size)
        raw, at = shapes.tinted(texels, shares, colour, calipers).astype("<u2").tobytes(), sum(list(shapes.ROOM.values())[:RIM])+texture
        return [[(hub.VIDEO, row+at+i, raw[i:i+VIEW]) for i in range(0, len(raw), VIEW)] for row in ROWS]

    def wheels(self, car, number, body=0):
        """Windows on the places of some points of the rims, once for each of the places of that block. On a wide body they are further out."""
        rows = self.wardrobe(car)
        rims, wide = (self.read(*rows[kind][at][:2]) for kind, at in ((RIM, number), (0, body)))
        front, rear = struct.unpack_from("<2i", wide, shapes.HEAD.size) if body else (0, 0)
        (_, near, points, records, _, mounts, *_), found = shapes.HEAD.unpack_from(rims), []
        behind = shapes.HEAD.size+12*mounts
        # The points of the race with their uses, and then those of the showroom.
        for first, count in ((behind, near), (behind+12*near+4*records, points)):
            points = np.frombuffer(rims, "<i4", 3*count, first).reshape(-1, 3).copy()
            points[:, 1] += np.sign(points[:, 1])*np.where(points[:, 0] > 0, front, rear)
            found += [(first+at, points.tobytes()[at:at+VIEW]) for at in range(0, 12*count, VIEW)]
        at = sum(list(shapes.ROOM.values())[:RIM])
        return [[(hub.VIDEO, row+at+first, raw) for first, raw in found] for row in ROWS]

    def light(self, course):
        """Where the race program of a course has its table of light. It is born with the first paint."""
        load = dict(zip(hub.PARTS, self.courses[course]["parts"]))["race.arm"]
        at = self.read(load["lba"], load["sectors"]).find(np.array(list(polygons.colours())).astype("<u4").tobytes())
        require(at >= 0, "the race program has no table of light")
        return load["offset"]+at

    def below(self, car=0):
        """The rows of the garage and of the shop that follow the one with the body parts."""
        list_of_car = self.cars[car]["vinyls"]
        found = ("paint", self.looks["sectors"]), ("vinyls", list_of_car["sectors"]), ("decals", list_of_car["sectors"] and self.brands["sectors"])
        return [name for name, there in found if there]

    def onward(self, name, car=0):
        """How far one of these rows is from the last one, which leads to the race."""
        return len(self.below(car))-self.below(car).index(name)

    def vinyls(self, car, body=0):
        """The vinyls of a car, and the lines of its doors, which are a layer as well. A wide body can have others. It counts from one."""
        load = self.cars[car]["vinyls"]
        raw = self.read(load["lba"], load["sectors"])
        _, _, *lines, count = skins.LIST.unpack_from(raw)
        lba, sectors = divmod(lines[1] if body and lines[1] else lines[0], 256)
        names = "name", "number", "lba", "sectors", "inks", "group", "unlock"
        rows = [dict(zip(names, skins.VINYL.unpack_from(raw, skins.LIST.size+i*skins.VINYL.size))) for i in range(count)]
        for row in rows:  # Both share a byte.
            row["level"], row["inks"] = divmod(row["inks"], 16)
        return rows, dict(lba=lba, sectors=sectors)

    def makers(self):
        """The makers of the stickers."""
        return stickers.makers_of(self.read(self.brands["lba"], self.brands["sectors"]))

    def places(self, car):
        """Where a car has room for stickers. See stickers.places_of()."""
        load = self.cars[car]["vinyls"]
        return stickers.places_of(self.read(load["lba"], load["sectors"])[skins.LIST.size+skins.VINYL.size*skins.MOST:])

    def picture(self, car, paint, inks, layers, labels=None, body=0):
        """Windows on the picture on the paint of a car, once for each of its places. They have four lines of each row of tiles.
        layers are those of Sheet. The first one lies on top, the lines of the doors on all of them, and on those the stickers."""
        _, lines = self.vinyls(car, body)
        layers = [(row, [inks[ink]["color"] for ink in own]) for row, own in layers[::-1] if row]+[(lines, [[0]*3]*3)]
        files = [(skins.trimmed(self.read(row["lba"], row["sectors"])), own) for row, own in layers]
        texels = skins.mixed(paint["facing"], files, paint["strength"])
        if labels:
            makers, (_, sector, places) = self.makers(), self.places(car)
            for (zone, spot), value in sorted(labels.worn.items(), key=lambda row: stickers.SLOTS[row[0][0]]+row[0][1]):
                many, first = stickers.LAYOUTS.get(zone, ((0, 0), (0, 0)))[labels.layout(zone)]
                if spot >= many:
                    continue
                place, black = places[stickers.numbered(first+spot, body)], value >> 7
                maker = makers[(value & 127)-1]
                at, start = divmod(place["at"]+maker["rows"][black]*place["bytes"], hub.SECTOR)
                raw = self.read(sector+at, -(-(start+place["bytes"])//hub.SECTOR))[start:]
                texels = stickers.stuck(texels, place["pieces"], raw, maker["colours"][black], paint["strength"])
        raw, line = texels.astype("<u2").tobytes(), 2*skins.SIDE
        spans = [line*(skins.TILE*i+4*(i % 4)) for i in range(skins.ROW)]
        return [[(hub.VIDEO, place+at, raw[at:at+4*line]) for at in spans] for place in SKINS]

    def panes(self, car, labels, body=0):
        """Windows on the stickers of both windows of the car, once for each place of its body. They have some lines of each."""
        (sectors, _, _), makers, (lba, size, *_) = self.places(car), self.makers(), self.wardrobe(car)[0][body]
        (texture, surface), found = shapes.HEAD.unpack_from(self.read(lba, size))[7:9], [[], []]
        width, height = (8 << (surface >> shift & 7) for shift in (3, 0))
        for window, zone in enumerate(stickers.ZONES[:2]):
            value = labels.worn.get((zone, 0), 0)
            if value & 127 in (0, stickers.BARE):
                continue
            maker, black = makers[(value & 127)-1], value >> 7
            at, start = divmod(maker["rows"][black]*stickers.PANE, hub.SECTOR)
            raw = self.read(sectors[window]+at, stickers.PANE//hub.SECTOR+1)[start:]
            texels = stickers.pane(raw, maker["colours"][black]).astype("<u2")
            for row, line in ((row, line) for row in (0, 1) for line in (12, 17)):
                place = texture+2*((height-stickers.HIGH+line)*width+stickers.WIDE*window)
                found[row].append((hub.VIDEO, ROWS[row]+place, texels[line].tobytes()))
        return found

    def offers(self, car):
        """The level of every part of the body and of every paint, tint and light, for career.Career.groom()."""
        table = looks.unpack(self.read(self.looks["lba"], self.looks["sectors"])) if self.looks["sectors"] else {}
        rows = self.wardrobe(car)[1:] if self.cars[car]["shapes"]["sectors"] else []
        return ([[level for _, _, level, _ in row] for row in rows] or [[0]]*len(story.COATS))+[
            [0, *(row["level"] for row in table.get(kind+"s", []))] for kind in looks.KINDS]

    def points(self):
        """What the disc says about style points, see style.unpack(). It is empty without them."""
        return points.unpack(self.read(self.style["lba"], self.style["sectors"])) if self.style["sectors"] else {}

    def player(self):
        """A career.Career by the tables of this package. Without style points, no event asks for stars."""
        table = self.points()
        return story.Career(machine.read(self.original/story.FILE), *(table[name] for name in ("asked", "worth", "stars") if table))

    def printed(self):
        """The papers of the career, as papers.table_of() returns them, with the lines of the credits and their sizes."""
        table = papers.table_of(self.read(self.papers["lba"], self.papers["sectors"]))
        rows = [row for row in self.read(*table["credits"]).split(b"\0") if row]
        return dict(table, credits=[(row[0]-1, row[1:].decode("ascii")) for row in rows])

    def riders(self):
        """The other cars of the disc: the first sector of each rival, and of each car of the traffic."""
        raw = self.read(self.cast["lba"], self.cast["sectors"])
        _, _, rivals, traffic, _ = cast.HEAD.unpack_from(raw)
        rows = [cast.RIDE.unpack_from(raw, cast.HEAD.size+i*cast.RIDE.size)[0] & 0xffffff for i in range(rivals+traffic)]
        return rows[:rivals], rows[rivals:]

    def groups(self):
        """The sounds: where each group goes in their memory, the load of each one of soundbank.BANKS, and the engine of each car."""
        _, target, *words = soundbank.LISTED.unpack(self.read(self.sounds["lba"], self.sounds["sectors"])[:soundbank.LISTED.size])
        places, rows = words[:SOUNDS], iter(words[SOUNDS:])
        return places, {name: dict(lba=next(rows), sectors=next(rows), target=target) for name in soundbank.BANKS}, tuple(rows)[:len(self.cars)]

    def tracks(self):
        """The songs of the disc in the order of the list."""
        raw = self.read(self.songs["lba"], self.songs["sectors"])
        _, _, count, menu = songbank.LISTED.unpack_from(raw)
        rows = [songbank.SONG.unpack_from(raw, songbank.LISTED.size+i*songbank.SONG.size) for i in range(count)]
        return [dict(lba=lba, sectors=sectors, level=level, title=title.rstrip(b"\0").decode("ascii"), menu=i >= menu)
                for i, (lba, sectors, level, title, _) in enumerate(rows)]

    def films(self):
        """The movies of the disc in the order of the list, how many of them play at the start, the ones that a career shows
        only once, and the ones for each event. All of these are counted from one."""
        raw = self.read(self.movies["lba"], self.movies["sectors"])
        _, _, _, count, intro, first, scenes = moviebank.LISTED.unpack_from(raw)
        names = "lba sectors sound sounds pictures columns rows level title".split()
        rows = [dict(zip(names, moviebank.MOVIE.unpack_from(raw, moviebank.LISTED.size+i*moviebank.MOVIE.size))) for i in range(count)]
        return [dict(row, title=row["title"].rstrip(b"\0").decode("ascii")) for row in rows], intro, tuple(first), {
            event: numbers for event, *numbers in struct.iter_unpack("<4B", scenes) if event != 255}

    def rider(self, place, lba):
        """Windows for another car in its place. The guest writes a number and an address to its list, and all corners."""
        raw = self.read(lba, cast.SECTORS)
        points, = struct.unpack_from("<I", raw, cast.PAGE_BYTES)
        spans = (0, 1024), (cast.PAGE_BYTES//2, 1024), (cast.PAGE_BYTES-1024, 1024), (cast.PAGE_BYTES, 12), (cast.PAGE_BYTES+16, 16*points)
        return [(hub.VIDEO, FIELD[place]+at, raw[at:at+size]) for at, size in spans]

    def scenery(self, course):
        return [w for part, load in zip(hub.PARTS, self.courses[course]["parts"]) for w in self.windows(load, part)]

    def forward(self, event):
        """The courses of a kind of event in the direction that the menu shows first."""
        return [i for i, row in enumerate(self.courses) if row["event"] == event and row["name"][0] == "1"]

    def dedicated(self, course, car=0, tune=0):
        """The manifest of the same race in the v19 package."""
        row = self.courses[course]
        side = hub.SIDES.get(int(row["name"]))
        if side:
            return side+".images.json"
        name = f"{hub.COURSES}/{row['name']}.json"
        return name if (self.original/name).is_file() else f"garage/{self.cars[car]['name']}-{row['name']}-{tune}.json"


def views(places):
    """Views of the memory that show all of these places, and for each place its view and where it lies in it."""
    shown, found = [], {}
    for i, (bank, at, size) in sorted(enumerate(places), key=lambda row: row[1]):
        if not shown or shown[-1][0] != bank or at+size > shown[-1][1]+VIEW:
            shown.append([bank, at, 0])
        shown[-1][2] = max(shown[-1][2], at+size-shown[-1][1])
        found[i] = len(shown)-1, at-shown[-1][1]
    return shown, [found[i] for i in range(len(places))]


class Run:
    """One boot of the board, stopped after its keys. With log, it also reads what the test driver pressed.

    expected has places in memory with the bytes that belong there. The ones in peek are only read. The walls
    of the street are in every run that has views left for them."""
    def __init__(self, package, manifest, events, until, folder, expected=(), save=None, log=False, peek=()):
        images = machine.read(package/manifest)
        board_id = images["board_id"]
        keep = ["--save-file"] if "save" in images else ["--battery", f"3do.dram_2m:0x1a0000:{4*RECORDS}", "--battery-file"]
        # The board of v19 does not know how far a stick leans.
        pins = [("buttons", 0, KEY_BITS), *[("axes", KEY_BITS, 32)]*any(value >> KEY_BITS for _, value in events)]
        dump(folder/"keys.json", dict(schema_version="boothush.input_replay.v1", events=[
            dict(device_id="board.play_controls", pin=pin, time_ns=round(1000*us), value=value >> shift & (1 << bits)-1)
            for us, value in events for pin, shift, bits in pins]))
        inspect = [("3do.dram_2m", 0x180000, 4*len(STATE)), ("3do.dram_2m", 0x18a000, 4096),
                   ("3do.dram_2m", 0x181000, 4096), ("3do.dram_2m", 0x187000, 160), ("3do.dram_2m", 0x1a0000, 4*(RECORDS+EXTRAS)),
                   ("3do.dram_2m", hub.AT["SESSION"], 4*(len(SESSION)+len(hub.PARTS)+BLOCKS+RIDERS+SKIN+SOUNDS+len(SONG))),
                   ("3do.dram_2m", hub.AT["RUN"], 52),
                   *((bank, at, len(raw)) for bank, at, raw in expected),
                   *((bank, at+i, min(4096, size-i)) for bank, at, size in peek for i in range(0, size, 4096)),
                   *(("3do.dram_2m", line.LOG+4096*i, 4096) for i in range(line.FRAMES//2048 if log else 0))]
        street = WALLS if len(views(inspect+WALLS)[0]) <= VIEWS else []
        shown, found = views(inspect+street)
        cmd = [package/machine.CLI, "--machine", "custom", "--board", machine.board_file(package, board_id+".lock.json"),
               *machine.strict_args(board_id), "--images", package/manifest, "--input", folder/"keys.json",
               "--ticks", str(round(80*until)+10**7), "--until-us", str(round(until)), "--timeout-ms", "900000",
               "--check-stream", *([*keep, save] if save else [])]
        for bank, at, size in shown:
            cmd += ["--inspect-bank", f"{bank}:0x{at:x}:{size}"]
        began = perf_counter()
        done = subprocess.run(list(map(str, cmd)), cwd=package, capture_output=True, timeout=930, creationflags=NO_WINDOW)
        self.wall = perf_counter()-began
        require(done.returncode == 0, f"BootHush exit {done.returncode}: {(done.stderr or done.stdout)[:400]}")
        self.report = json.loads(done.stdout)
        require(self.report["status"] == "guest_time_limit", f"unexpected end: {self.report['status']}")
        seen = [bytes.fromhex(row["bytes"]) for row in self.report["inspections"]]
        state, stamps, costs, event, records, session, career, *found = [
            seen[view][at:at+size] for (view, at), (_, _, size) in zip(found, inspect+street)]
        self.state = dict(zip(STATE, struct.unpack(f"<{len(STATE)}i", state)))
        self.stamps = [us for us, in struct.iter_unpack("<I", stamps) if us]
        self.costs = [us for us, in struct.iter_unpack("<I", costs) if us]
        self.event = struct.unpack("<40i", event)
        self.records, extras = (struct.unpack_from(f"<{count}I", records, at) for count, at in ((RECORDS, 0), (EXTRAS, 4*RECORDS)))
        self.layers = [extras[i:i+skins.LAYERS] for i in range(1, STYLE, skins.LAYERS)]  # Of each car, and last those in the career.
        self.points = extras[STYLE]
        self.stickers = [extras[i:i+stickers.WORDS] for i in range(STUCK, TUNED, stickers.WORDS)]  # The same for these.
        self.tuned, self.filmed, self.more_keys = extras[TUNED:FILMED], extras[FILMED:FILMED+2], extras[FILMED+2]
        self.rules, told, self.accents = extras[RULES:TOLD], extras[TOLD:ACCENTS], extras[ACCENTS:PRIZES]  # The last accent is that of the career.
        self.prizes, self.issues, self.place = extras[PRIZES:NAME], extras[ISSUED:PLACE], extras[PLACE]
        self.name = struct.pack("<3I", *extras[NAME:ISSUED]).rstrip(b"\0").decode("ascii")
        # Starts, wins and style points of circuits, sprints, drag and drift races, then blown engines and metres.
        self.told = *(told[i:i+3] for i in range(0, 12, 3)), *told[12:]
        words = iter(struct.unpack(f"<{len(session)//4}I", session))
        self.session = dict(zip(SESSION, islice(words, len(SESSION))))
        self.session["have"] = tuple(islice(words, len(hub.PARTS)))
        worn, self.rows, _, *known = islice(words, BLOCKS)
        self.next, self.rides = (tuple(islice(words, RIDERS//2)) for _ in range(2))
        _, self.skin, self.swapped, *panes = islice(words, 1+SKIN)
        self.sounds, self.song = tuple(islice(words, SOUNDS)), dict(zip(SONG, words))
        self.panes = panes[self.rows & 1]  # What the windows of the body on display show.
        # The first sector of each block on display, or zero.
        self.blocks = [(worn >> kind & 1)*known[(self.rows >> kind & 1)*len(known)//2+kind] for kind in range(len(known)//2)]
        live, number, stage, status, *rows = struct.unpack("<13I", career)
        self.career = dict(live=live, event=number, stage=stage, state=status, places=rows[:4], points=rows[4:8], paid=rows[8])
        found, self.walls = found[:len(found)-len(street)], found[len(found)-len(street):]
        self.missing = [(bank, hex(at)) for (bank, at, raw), seen in zip(expected, found) if raw != seen]
        rest = iter(found[len(expected):])
        self.peeked = [b"".join(islice(rest, -(-size//4096))) for _, _, size in peek]
        self.pressed = [keys for keys, in struct.iter_unpack("<H", b"".join(rest))][:self.state["frame"]]
        self.drive = self.report["devices"].get("board.media_drive")
        self.motors = {name: self.report["input_accounting"].get(name) for name in ("motors", "motor_writes")}
        self.events, self.until = events, until


def moment(frame):
    """When a program that boots the board shows a frame, in microseconds."""
    return FIRST+frame*1e5/3


def schedule(steps, frame=0):
    """Buttons with their times, each just before the frame that reads them, and the frame after the last step."""
    events = []
    for value, frames in steps:
        events.append((moment(frame)-15000, value))
        frame += frames
    return events, frame


def latest(run):
    """When the last frame came, in microseconds. The board only notes the first 1,024 of a program, and none of the others is late."""
    last = run.stamps[-1]
    return last if len(run.stamps) < STAMPS else last+(run.until-last)//(1e5/3)*1e5/3


def busy(run):
    """Whether the board was still at work on a frame when the run ended. Its memory then holds parts of two frames."""
    # A frame begins 33 ms after the one before, and that one waited LEAD for its place on the screen. What it costs is only known
    # when it is there, and it may be a little more than any frame before.
    return 0 < run.until-(latest(run)-LEAD+1e5/3) < max(run.costs)+1000


def walls(game, run):
    """The notes of the street program have to be right, or a wall shows the picture of another one."""
    if not run.walls:
        return
    load = game.courses[run.session["course"]]["parts"][hub.PARTS.index("pictures.bin")]
    store, (notes, *lines) = game.read(load["lba"], load["sectors"]), run.walls
    require(notes[:4] == store[:4], "the pictures of another course are in memory")
    size, (plan, _, *have) = city.CELL, city.HEADER.unpack_from(notes)
    wrong = [spot for spot, cell in enumerate(have) if plan and cell and
             lines[spot//16][size*(spot % 16):][:size] != store[size**2*cell+9*size:][:size]]
    require(not wrong, f"{len(wrong)} tiles hold another picture than the street program thinks")


def play(game, steps, folder, expected=(), save=None, package=None, peek=(), manifest="nsfu.images.json"):
    """Replay steps from power on and stop at the end of the last one, when the frame's work is done."""
    events, frame = schedule(steps)
    folder.mkdir()
    kept = save and save.is_file() and save.read_bytes()
    run = Run(package or game.root, manifest, events, moment(frame)+30000, folder, expected, save, peek=peek)
    if run.stamps and busy(run):
        # Behind a load the frames begin at other times. Go on until the next one is on the screen.
        if kept:
            save.write_bytes(kept)
        elif save:
            save.unlink(missing_ok=True)
        run = Run(package or game.root, manifest, events, latest(run)+1e5/3+1000, folder, expected, save, peek=peek)
    state, session = run.state, run.session
    require(not state["fault"], f"guest fault {state['fault']}")
    if session["magic"]:
        published = session["frames"]+state["frame"]
        require(run.report["video"]["published_frames"] == published, "a picture is missing")
        require(session["late"] == state["late"] == 0, "a frame came late")
        walls(game, run)
    return run


def recorded(path, began, seconds):
    """A recorded drive as it runs in a race that began at another time."""
    events = [(began+event["time_ns"]/1000-FIRST, event["value"]) for event in json.loads(path.read_bytes())["events"]]
    return [(us, value) for us, value in events if us < began+seconds*1e6]


def started(run):
    """How many frames into its program a running race began, and that moment in microseconds."""
    before = run.state["request"]-COUNTDOWN-run.state["elapsed"]//2
    return before, run.stamps[0]-LEAD+round(before*1e5/3)


def twin(game, run, manifest, folder, save=None, apart=()):
    """The same drive in a dedicated v19 build must give the same race, to the last bit. Only the values in apart may differ."""
    before, began = started(run)
    held = [value & OLD_KEYS & ~SPACE for us, value in run.events if us <= began]
    events = [(0, held[-1])]+[(us-began+FIRST, value & OLD_KEYS) for us, value in run.events if us > began]
    folder.mkdir()
    if save:
        # The battery of v19 is shorter. It has the records, but not the vinyls.
        save, page = folder/save.name, save.read_bytes()
        save.write_bytes(saves.fitted(page, saves.PLACE)[0])
    other = Run(game.original, manifest, events, run.until-began+FIRST, folder, save=save)
    free = CLOCKS | set(apart) | (TOTALS | STEPS if before else set()) | (SIGHTS if game.cast["sectors"] else set())
    # A hit shakes the camera up on even frames of the program and down on odd ones.
    if before % 2 and run.state["shake"]:
        free = free | {"horizon", "camera_y"}
    wrong = {k: (run.state[k], other.state[k]) for k in STATE if k not in free and run.state[k] != other.state[k]}
    require(not wrong, f"the race differs from {manifest}: {wrong}")
    require(run.event == other.event, f"the event differs from {manifest}")
    return other


def on_course(game, run, course, mode, car=0, tune=0, phases=(RACING,), mix=None, rivals=3):
    """The race belongs to the course, and all of its images are in memory. A mix of parts takes the place of a tune."""
    entry, state = game.courses[course], run.state
    metres = 8*state["count"]
    require(run.missing == [], f"{entry['title']} is not in memory: {run.missing[:4]}")
    # A street that does not come back goes on behind its finish line.
    require(metres > entry["metres"] if mode in (SPRINT, DRAG) else metres == entry["metres"],
            f"{metres} m of street for {entry['title']}")
    require(run.session["course"] == course and state["phase"] in phases and run.event[13] == mode,
            f"not racing on {entry['title']}: {run.session} mode {run.event[13]}")
    fitted = car*hub.MOST["TUNES"]+tune if mix is None else car+1 << MIXED | mix
    require(run.session["fitted"] == fitted and run.session["mesh_car"] == car and run.session["error"] == 0,
            f"wrong car: {run.session}")
    # The drift tracks have no rivals.
    seen = [bool(state[f"{name}_frames"]) for name in FIELD_NAMES[:3]]
    require(state["distance"] > 10*256 and (mode == DRIFT or seen == [i < rivals for i in range(3)]),
            f"on {entry['title']} race {seen}")
    result = dict(title=entry["title"], frames=state["frame"], metres=state["distance"]//256, place=state["place"],
                  checkpoint=state["checkpoint"], reads=run.drive["reads"], sectors=run.drive["sectors_read"],
                  worst_us=max(run.costs))
    if run.session["boots"] == 1:
        # From the last picture of the first program to the first one of the second.
        result["load_ms"] = round((run.stamps[0]-FIRST)/1000-(run.session["frames"]-1)*100/3)
    return result


def copy(game, folder, change):
    """A second package whose disc was altered by change(bytearray)."""
    out = folder/"copy"
    out.mkdir()
    images = [row["path"] for row in game.manifest["images"]]
    for name in (machine.CLI, machine.MACHINE, hub.BOARD+".lock.json", *images):
        try:
            os.link(game.root/name, out/name)
        except OSError:
            shutil.copy2(game.root/name, out/name)
    raw = bytearray(game.disc.read_bytes())
    change(raw)
    (out/game.disc.name).write_bytes(raw)
    dump(out/"nsfu.images.json", dict(game.manifest, media=dict(game.manifest["media"], sha256=sha256(raw).hexdigest())))
    return out


def chauffeur(game, folder, *numbers, more=lambda raw: None):
    """A copy of the package in which the test driver of src/line.h races these courses. In the menu it leaves the keys alone.
    more(bytearray) can alter the disc as well."""
    names = [row["name"] for row in game.courses]
    programs = {names.index(str(number)): (game.original/line.DRIVERS/f"{number}.arm").read_bytes() for number in numbers}

    def change(raw):
        for course, program in programs.items():
            # It is longer than the program in its place, so it goes to the end.
            struct.pack_into("<2I", raw, 16+course*hub.COURSE.size+44, len(raw)//hub.SECTOR, -(-len(program)//hub.SECTOR))
            raw += program+bytes(-len(program) % hub.SECTOR)
        struct.pack_into("<I", raw, 4, len(raw)//hub.SECTOR)
        more(raw)

    first = programs.pop(0, None)
    out = copy(game, folder, change)
    if first:
        # The first circuit starts with the board. The loader never reads it.
        manifest = machine.read(out/"nsfu.images.json")
        row = next(row for row in manifest["images"] if row["path"] == "race.arm")
        row["path"], row["sha256"] = "driver.arm", sha256(first).hexdigest()
        (out/"driver.arm").write_bytes(first)
        dump(out/"nsfu.images.json", manifest)
    return out


# ------------------------------------------------------------------------ cases

def there(game, folder, seconds, other, **moves):
    """Another course with the same car. The moves lead there from the first one."""
    run = play(game, BOOT+OPEN_RACE+start(**moves)+[(GAS, 30*seconds+120)], folder/"run", game.scenery(other))
    result = on_course(game, run, other, game.courses[other]["event"])
    if game.original:
        twin(game, run, game.dedicated(other), folder/"twin")
    return result


def back(game, folder, seconds, other):
    """The other circuit, its pause menu, and the first circuit again."""
    steps = BOOT+OPEN_RACE+start(tracks=other)+[(GAS, 30*seconds+120)]+LEAVE+start(tracks=-other)
    run = play(game, steps+[(GAS, 30*seconds+120)], folder/"run", game.scenery(0))
    require(run.session["boots"] == 2, "expected two loads")
    result = on_course(game, run, 0, CIRCUIT)
    if game.original:
        twin(game, run, game.dedicated(0), folder/"twin")
    return result


def fitted(game, folder, seconds, car=1, tune=2):
    """Another car with a tune, on the circuit that is in memory."""
    entry = game.cars[car]
    kit = game.read(entry["kit"]["lba"], entry["kit"]["sectors"])
    parts = kit[:hub.MOST["BODY_BYTES"]], kit[hub.MOST["BODY_BYTES"]+tune*hub.MOST["TUNE_BYTES"]:][:hub.MOST["TUNE_BYTES"]]
    expected = [(g.DRAM, at, raw[:1024]) for at, raw in zip((g.BODY, g.TUNE), parts)]
    if entry["mesh"]["sectors"]:
        # The new mesh goes behind the colour buffer. The first one stays where it was.
        expected += game.windows(dict(entry["mesh"], offset=ROWS[1]))
    expected += game.scenery(0)
    gears, = struct.unpack_from("<i", parts[1])
    shifts = struct.unpack_from(f"<{gears-1}i", parts[1], 4*len(g.PARAMS))
    points = *GEARBOX, bytes(1+(kmh*10923 >> 16) for kmh in (*shifts, *[1524]*(6-gears)))
    run = play(game, BOOT+OPEN_GARAGE+fit(car, tune)+start()+[(GAS, 30*seconds+120)], folder/"run",
               [*expected, points])
    require((GEARBOX[0], hex(GEARBOX[1])) not in run.missing, "the gearbox has the shift points of another car")
    result = on_course(game, run, 0, CIRCUIT, car, tune)
    require(run.session["boots"] == 0 and run.state["gear"] >= 2, "the car did not shift up")
    if entry["shapes"]["sectors"]:
        require(run.blocks == [row[0][0] for row in game.wardrobe(car)], f"the car consists of other blocks: {run.blocks}")
    if game.original:
        twin(game, run, game.dedicated(0, car, tune), folder/"twin")
    return dict(result, car=entry["name"], gear=run.state["gear"])


def sounding(game, folder, seconds, event=ATTACK):
    """The sounds for a car with another engine and the best parts, at a drift event. The groups in the sound memory are those of
    the disc, and the chip plays them. One that cannot be read is silent, and the race goes on."""
    places, groups, engines = game.groups()
    car = next((i for i, engine in enumerate(engines) if engine != engines[0]), len(engines)-1)
    tune = game.cars[car]["tunes"]-1
    wanted = [dict(groups[name], offset=at) for name, at in
              zip(("common", "rivals", f"engine {engines[car]} {tune}", "drift tyres 2", "nitrous 2"), places)]
    steps = BOOT+OPEN_GARAGE+fit(car, tune)+start(event)+[(GAS, 30*seconds+120)]
    run = play(game, steps, folder/"run", [*game.scenery(0), *(window for load in wanted for window in game.windows(load))])
    result, chip = on_course(game, run, 0, event, car, tune), run.report["devices"][hub.CHIP]
    require(run.sounds == tuple(load["lba"] for load in wanted), f"other sounds are ready: {run.sounds}")
    require(chip["key_ons"] > 20 and chip["samples_read"] > 0 and not chip["clipped_samples"], f"the chip has played {chip}")

    def spoil(raw):
        """The engine of this car lies behind the end of the disc."""
        at = game.sounds["lba"]*hub.SECTOR+8+4*SOUNDS+8*list(soundbank.BANKS).index(f"engine {engines[car]} {tune}")
        raw[at:at+4] = struct.pack("<I", game.sectors)

    broken = play(game, steps, folder/"broken", game.scenery(0), package=copy(game, folder, spoil))
    require(broken.state["phase"] == RACING and not broken.missing, f"no race without an engine: {broken.session}")
    require(broken.sounds == (*run.sounds[:2], game.sectors | 1 << 31, *run.sounds[3:]) and
            0 < broken.report["devices"][hub.CHIP]["key_ons"] < chip["key_ons"], f"a group that nobody can read: {broken.sounds}")
    return dict(result, car=game.cars[car]["name"], sounds=chip["key_ons"], channels=chip["peak_channels"])


# What says how the music plays: the words of the desk and of the report for it, its two rings, every fourth pair of the sectors
# that wait, and the clock of the port's own tune. The board shows at most 4 KB at once, and that 128 times.
MUSIC = [(hub.AUDIO, soundbank.AT["DESK"]+28, 4), (hub.AUDIO, soundbank.AT["DESK"]+132, 12), (hub.AUDIO, soundbank.AT["REPORT"]+16, 16),
         *((hub.AUDIO, soundbank.AT[name], 2*songbank.RING*songbank.FRAME) for name in ("LEFT", "RIGHT")),
         ("genesis.work_ram_64k", 0xa01, 1), *((hub.AUDIO, at, 2*hub.SECTOR) for at in range(soundbank.AT["SONG"], soundbank.AT["FIRST"], 8*hub.SECTOR))]


class Music:
    """The music of a run that has peeked at MUSIC, perhaps behind some other places."""
    def __init__(self, run, before=0):
        volumes, desk, report, left, right, clock, *waiting = run.peeked[before:]
        self.volumes = tuple(volumes)
        self.started, self.packed, self.level = struct.unpack("<3I", desk)
        self.song, self.taken, self.empty, self.gaps = struct.unpack("<4I", report)
        self.sides = [[side[i:i+2*songbank.FRAME] for i in range(0, len(side), 2*songbank.FRAME)] for side in (left, right)]
        self.tune = clock[0]  # What the 68000 has sent to the players of Grid Lights. Zero is a rest.
        self.waiting = {8*i+k: pair[k*hub.SECTOR:(k+1)*hub.SECTOR] for i, pair in enumerate(waiting) for k in range(2)}

    def plays(self, game, song):
        """Compare both rings with the song on the disc. The samples have to be those of songbank.py, to the last bit."""
        raw, sector = game.read(song["lba"], song["sectors"]), hub.SECTOR
        require(self.song == self.started and self.taken <= self.packed and not self.gaps, f"{song['title']} has gaps: {vars(self) | dict(sides=0, waiting=0)}")
        room = (soundbank.AT["FIRST"]-soundbank.AT["SONG"])//sector
        require(all(self.waiting.get(n % room, part) == part for n in range(self.taken, self.packed) for part in [raw[n*sector:(n+1)*sector]]),
                f"other sectors of {song['title']} wait")
        first = max(0, self.taken-songbank.RING//songbank.FRAMES-2)
        pcm = songbank.unpacked(raw[first*sector:(self.taken+1)*sector]).astype("<i2")
        frames = [[pcm[i:i+songbank.FRAME, side].tobytes() for i in range(0, len(pcm), songbank.FRAME)] for side in range(2)]
        ends = range(len(frames[0])-songbank.FRAMES, len(frames[0])+1)  # The ARM7 is somewhere in the last sector.
        require(ends[0] >= songbank.RING, f"{song['title']} has only just begun")

        def wrong(end, turn):
            """How many frames of the rings are not the latest ones up to this end."""
            return max(sum(seen[(i+turn) % songbank.RING] != frame for i, frame in enumerate(side[end-songbank.RING:end]))
                       for seen, side in zip(self.sides, frames))
        # The board may have stopped while the ARM7 was writing a frame.
        require(any(wrong(end, turn) <= 1 for end in ends for turn, frame in enumerate(self.sides[0]) if frame == frames[0][end-songbank.RING]),
                f"the rings hold something else than {song['title']}")


def musical(game, folder, seconds, other=1):
    """The songs of the disc. One goes on while a course loads, and short ones follow each other. One without sectors is left out."""
    tracks = game.tracks()
    races, menus = ([i for i, song in enumerate(tracks) if song["menu"] == menu] for menu in (False, True))
    run = play(game, BOOT+OPEN_RACE+[(0, 60)]+start(0, other)+[(GAS, 30*seconds+120)], folder/"run", game.scenery(other), peek=MUSIC)
    result, music, chip = on_course(game, run, other, CIRCUIT), Music(run), run.report["devices"][hub.CHIP]
    require(run.session["boots"] == 1 and music.started == 2 and (run.song["song"], run.song["place"]) == (1+races[0], 2), f"another song plays: {run.song}")
    music.plays(game, tracks[races[0]])
    require(not chip["clipped_samples"] and not music.tune, f"too loud, or the tune goes on: {chip}")
    if game.original:
        twin(game, run, game.dedicated(other), folder/"twin")

    def change(raw):
        """All songs for the menu are short, and nobody can read the first one for the races."""
        table = game.songs["lba"]*hub.SECTOR+songbank.LISTED.size
        for i in menus:
            struct.pack_into("<H", raw, table+i*songbank.SONG.size+4, 24+i)
        struct.pack_into("<I", raw, table+races[0]*songbank.SONG.size, game.sectors)

    package = copy(game, folder, change)
    listed = play(game, BOOT+[(0, 270)], folder/"list", package=package, peek=MUSIC)
    music = Music(listed)
    playing = menus[(music.started-1) % len(menus)]
    require(music.started > 2 and not music.gaps and listed.song["song"] == 1+playing, f"the list goes on with {listed.song}")
    spoilt = play(game, BOOT+OPEN_RACE+[(0, 60)]+start()+[(GAS, 30*seconds+120)], folder/"spoilt", game.scenery(0), package=package, peek=MUSIC)
    require(spoilt.state["phase"] == RACING and not spoilt.missing and spoilt.song["song"] == 1+races[1 % len(races)] and spoilt.drive["failures"] == 3,
            f"no other song for a bad one: {spoilt.song}")
    Music(spoilt).plays(game, tracks[races[1 % len(races)]])
    return dict(result, songs=len(tracks), menu_songs_heard=music.started)


def tuned(game, folder, seconds):
    """The page for the sound: Grid Lights in place of the songs, no music, the volumes and where a song plays. The save file keeps
    all of that, and the next boot goes on with the list."""
    save, tracks = folder/"Test.sav", game.tracks()
    menu = next(i for i, song in enumerate(tracks) if song["menu"])
    page = OPEN_SOUND
    volumes = tap(DOWN, 2)+step(-2)+tap(DOWN)+step(1)+tap(DOWN)+step(-9)+tap(UP, 3)
    run = play(game, BOOT+page+step(1)+volumes+tap(SPACE)+tap(RIGHT)+tap(PAUSE)*3+[(0, 45)], folder/"run", save=save, peek=MUSIC)
    music, words = Music(run), (1, 0, 1 | 7 << 4 | 14 << 12, 1+menu)  # The first song also plays in the menu now.
    require(music.tune and not run.song["song"], f"no Grid Lights: {run.song}")
    require(music.volumes == (183, 0, 165, 129) and run.tuned == words and run.records[OPTIONS] == 64, f"other choices: {music.volumes} {run.tuned}")
    require(run.drive["save_commits"] and struct.pack("<4I", *words) in save.read_bytes(), "the save file lacks them")
    again = play(game, BOOT+page+step(1)+[(0, 45)], folder/"again", save=save, peek=MUSIC)
    music = Music(again)
    require(not music.tune and not again.song["song"] and again.records[OPTIONS] == 128 and again.tuned == words,
            f"no silence: {again.song} {again.records[OPTIONS]} {again.tuned}, clock {music.tune}")
    # Space in the list plays a song at once.
    last = len(tracks)-1
    chosen = play(game, BOOT+page+tap(DOWN)+tap(SPACE)+tap(UP)+tap(SPACE)+[(0, 90)]+tap(PAUSE)+[(0, 30)], folder/"chosen", save=save, peek=MUSIC)
    music = Music(chosen)
    require(not music.tune and chosen.song["song"] == 1+last and chosen.records[OPTIONS] == 0, f"another song: {chosen.song}")
    music.plays(game, tracks[last])
    level = (tracks[last]["level"]*176 >> 8)*129
    require(music.level == level, f"a volume of {music.level} and not {level}")
    onward = play(game, BOOT+[(0, 30)], folder/"onward", save=save)
    require(onward.song["song"] == 1, f"the list goes on with {onward.song}")  # Behind the last one comes the first, for it plays everywhere.
    return dict(page=words, song=tracks[last]["title"])


# How a movie plays: the desk of src/movie.h, and a line of each square of its two places in the video memory.
LINES = [line+(5*line//16) % 16 for line in range(0, moviebank.HIGH, 16)]
CINEMA = [(hub.FILM, movie.AT["DESK"], 4*len(movie.DESK)),
          *(("ps1.vram_1m", 2048*(240*page+(240-moviebank.HIGH)//2+line), 3*moviebank.WIDE) for page in (0, 1) for line in LINES)]


class Film:
    """The movie of a run that has peeked at CINEMA, and behind that at MUSIC."""
    def __init__(self, run):
        self.__dict__.update(zip(movie.DESK, struct.unpack(f"<{len(movie.DESK)}I", run.peeked[0])))
        self.lines = np.frombuffer(b"".join(run.peeked[1:len(CINEMA)]), np.uint8).reshape(2, len(LINES), moviebank.WIDE, 3).astype(int)
        self.music = Music(run, len(CINEMA))

    def plays(self, game, film):
        """The picture on the screen is the one of the disc, up to the rounding of the motion decoder, and the sound has no gaps."""
        require(self.want and self.count == film["pictures"] and 0 < self.shown <= self.count and not self.late, f"no movie: {self}")
        raw = next(islice(moviebank.parts(game.read(film["lba"], film["sectors"])), self.shown-1, None))
        picture = np.zeros((moviebank.HIGH, moviebank.WIDE, 3), int)
        y, x = ((most-16*film[side])//2 for most, side in ((moviebank.HIGH, "rows"), (moviebank.WIDE, "columns")))
        picture[y:moviebank.HIGH-y, x:moviebank.WIDE-x] = moviebank.shown(raw, film["columns"], film["rows"])
        apart = abs(picture[LINES]-self.lines[self.shown-1 & 1])
        require(apart.max() <= 6 and apart.mean() < 1, f"another picture than number {self.shown} of {film['title']}: {apart.max()}, {apart.mean()}")
        if film["sounds"]:
            self.music.plays(game, dict(film, lba=film["sound"], sectors=film["sounds"]))

    def __str__(self):
        return str({name: getattr(self, name) for name in movie.DESK})


def watched(game, folder, seconds):
    """The movies. One plays from its page, with its pictures and its sound as they are on the disc. A key ends it and does nothing
    else, and behind the last picture the menu comes back with its music. The save file knows which ones are turned off, and the
    game of the player starts with some of the others. A movie that nobody can read is left out."""
    films, intro, first, scenes = game.films()
    page = BOOT+OPEN_MOVIES

    def watch(name, steps, **more):
        run = play(game, steps, folder/name, peek=CINEMA+MUSIC, **more)
        return run, Film(run)

    def to(n):
        return along(n, len(films), lambda key, times: tap({RIGHT: DOWN, LEFT: UP}[key], times))
    # The longest one is good for a look at its middle, and the shortest one for its end.
    long, short = (pick(range(len(films)), key=lambda n: films[n]["pictures"]) for pick in (max, min))
    away = min(100, films[long]["pictures"]-20)
    watch("page", page+to(long)+tap(SPACE)+[(0, away)])[1].plays(game, films[long])
    # Would the menu see the key that ends a movie, the next one could not start it again.
    watch("again", page+to(long)+tap(SPACE)+[(0, 50)]+tap(PAUSE)+[(0, 30)]+tap(SPACE)+[(0, away)])[1].plays(game, films[long])
    wait = max(films[short]["pictures"], films[short]["sounds"]*songbank.SAMPLES*30//songbank.RATE)
    run, film = watch("end", page+to(short)+tap(SPACE)+[(0, wait+75)])
    require((film.want, film.works, film.shown, film.late, film.music.gaps) == (0, 0, films[short]["pictures"], 0, 0) and
            (run.song["song"] or not game.songs["sectors"]), f"the movie does not end: {film}")
    result = dict(movies=len(films), worst_us=max(run.costs))

    # The one that plays at the start or in the career, and comes first in the list.
    off, save = min([1]*(intro > 0)+[number for numbers in (first, *scenes.values()) for number in numbers if number], default=0), folder/"Test.sav"
    if off:
        run = play(game, page+to(off-1)+tap(RIGHT)+tap(PAUSE)*2+[(0, 45)], folder/"off", save=save)
        require(run.filmed == (1 << off-1, 0), f"{films[off-1]['title']} is still on: {run.filmed}")
        start = [i for i in range(intro) if i != off-1]
        run, film = watch("start", [(0, 75)], manifest=hub.PLAY, save=save)
        require(run.filmed == (1 << off-1, 0) and (start or not film.want), f"the save file has not kept that: {run.filmed}")
        if start:
            film.plays(game, films[start[0]])

    def spoil(raw):
        """Nobody can read the pictures of one movie."""
        at = game.movies["lba"]*hub.SECTOR+moviebank.LISTED.size+long*moviebank.MOVIE.size
        raw[at:at+4] = struct.pack("<I", game.sectors)

    run, film = watch("broken", page+to(long)+tap(SPACE)+[(0, 90)], package=copy(game, folder, spoil))
    require((film.want, film.works, film.shown, run.session["error"], run.drive["failures"]) == (0, 0, 0, 2, 3), f"a bad movie: {film} {run.session}")
    return result


def staged(game, folder, seconds):
    """The movies of a career. An event may have one before its race and one for a defeat. The first visit to the shop has one,
    and so have the first drag race and the first drift race. No career shows these twice."""
    films, _, first, scenes = game.films()
    me, save, seen = new_career(game), folder/"Test.sav", []
    shop, offers = tap(DOWN, len(me.opened()))+tap(SPACE), game.offers([car["name"] for car in game.cars].index(me.car))
    give_up = [(0, 110)]+QUIT  # Behind the countdown.

    def watch(name, steps, number):
        """This movie has to be on the screen, or none."""
        run = play(game, steps, folder/name, peek=CINEMA+MUSIC, save=save)
        film = Film(run)
        require(number or not film.want, f"there is another movie: {film}")
        if number:
            film.plays(game, films[number-1])
            seen.append(films[number-1]["title"])
        return run

    before, _, lost = scenes.get(0, (0, 0, 0))
    if before:
        quiet(game, save, 0)
        watch("beginning", BOOT+START_FIRST+[(0, 60)], before)
    if lost:
        quiet(game, save, ~(1 << lost-1) & 0xffffffff)
        run = watch("first defeat", BOOT+START_FIRST+give_up+[(0, 60)], lost)
        require((run.career["event"], run.career["state"]) == (0, RUN_LOST), f"no defeat: {run.career}")
    if first[0]:
        save_career(game, save, beginner(game), races=1, off=0)
        run = watch("shop", BOOT+BUY_CAR+[(0, 20)]+shop+[(0, 60)], first[0])
        require(run.filmed == (0, 1 << first[0]-1), f"the career has shown {run.filmed[1]:#x}")
        run = watch("again", BOOT+OPEN_EVENTS+shop+[(0, 45)], 0)
        require(run.filmed == (0, 1 << first[0]-1) and run.career["live"], f"no visit to the shop: {run.career}")
    lessons = [(name, number, lambda event, mode=mode: story.EVENTS[event["mode"]] == mode)
               for name, number, mode in (("drag", first[1], DRAG), ("drift", first[2], DRIFT)) if number]
    for name, number, wanted in lessons:
        me = new_career(game)
        event = reach(me, offers, wanted)
        save_career(game, save, me, off=~(1 << number-1) & 0xffffffff)
        run = watch(name, BOOT+OPEN_EVENTS+tap(DOWN, me.opened().index(event))+START_EVENT+[(0, 60)], number)
        require(run.filmed[1] == 1 << number-1 and run.career["event"] == event, f"another event: {run.career}")
    if any(lost for event, (_, _, lost) in scenes.items() if event):
        me = new_career(game)
        event = reach(me, offers, lambda event: scenes.get(event["id"], (0, 0, 0))[2])
        number = scenes[event][2]
        save_career(game, save, me, off=~(1 << number-1) & 0xffffffff)
        run = watch("defeat", BOOT+OPEN_EVENTS+tap(DOWN, me.opened().index(event))+START_EVENT+give_up+[(0, 60)], number)
        require((run.career["event"], run.career["state"]) == (event, RUN_LOST), f"no defeat: {run.career}")
    return dict(movies=seen)


def leaning(game, folder, seconds):
    """A gamepad. All the way, its stick and triggers are the keys, to the last bit. A part of the way drives gently.
    The drive is short, for the walls of the first bend would make both alike."""
    def drive(right, gas, brake):
        return [(pad(gas=gas), COUNTDOWN+60), (pad(right, gas), 20), (pad(-right, gas), 20), (pad(gas=gas), 5*seconds), (pad(brake=brake), 10)]

    keys = [(value & (1 << KEY_BITS)-1, frames) for value, frames in drive(127, 255, 255)]
    runs = {name: play(game, BOOT+OPEN_RACE+start()+steps, folder/name)
            for name, steps in (("keys", keys), ("full", drive(127, 255, 255)), ("part", drive(48, 160, 128)))}
    result, held, full, part = on_course(game, runs["part"], 0, CIRCUIT), *(run.state for run in runs.values())
    wrong = {k: (held[k], full[k]) for k in STATE if k not in CLOCKS and held[k] != full[k]}
    require(not wrong and runs["keys"].event == runs["full"].event, f"the stick is not the key: {wrong}")
    require(part["keys"] == held["keys"] == BRAKE, f"other keys: {part['keys']}")
    require(held["distance"]//4 < part["distance"] < held["distance"]*7//8, f"{part['distance']} of {held['distance']} with less throttle")
    return dict(result, keys_metres=held["distance"]//256)


def own_parts(game, folder, seconds):
    """A mix of parts, one with unique parts on top of the third level, and one that equals a tune of the garage."""
    raw = game.read(game.cars[0]["mixes"]["lba"], game.cars[0]["mixes"]["sectors"])
    results = {}
    for name, picks in (("mix", Levels(1, 0, 3, 2, 3, 1, 2, 3, 0)), ("unique", Levels(4, 3, 1, 4, 4, 0, 4, 2, 4)), ("tune", Levels(*[2]*9))):
        levels, unique = Levels(*(min(pick, 3) for pick in picks)), [part for part, pick in picks._asdict().items() if pick > 3]
        expected = [(g.DRAM, g.TUNE, parts.fit(raw, levels, unique))]
        run = play(game, BOOT+OPEN_GARAGE+assemble(picks)+start()+[(GAS, 30*seconds+120)], folder/name, expected)
        results[name] = on_course(game, run, 0, CIRCUIT, mix=mixture(levels, unique))
    if game.original:
        twin(game, run, game.dedicated(0, 0, 2), folder/"twin")
    return results


def drive(mode, seconds):
    """Full throttle. On the drag strip it blows the engine from the start, so launch late and shift once."""
    return [(0, 110), (GAS, 55), (GAS | SPACE, 1), (GAS, 45)] if mode == DRAG else [(GAS, 30*seconds+120)]


def event(game, folder, seconds, mode, tracks=0, turn=0):
    """An event of its own course, or another event on the first circuit."""
    course = (game.forward(mode) or [0])[tracks]
    if turn:
        course = [row["name"] for row in game.courses].index("2"+game.courses[course]["name"][1:])
    run = play(game, BOOT+OPEN_RACE+start(mode, tracks, turn)+drive(mode, seconds), folder/"run", game.scenery(course))
    result = on_course(game, run, course, mode)
    if game.original and game.courses[course]["event"] == mode:
        twin(game, run, game.dedicated(course), folder/"twin")
    return result


def ruled(game, folder, seconds):
    """A circuit of five laps with one civilian car against one rival, who does not catch up. The save file has these options, and
    a sprint has its own ones. A rival with a better skill gets farther, but on the first straight one does not see that."""
    save, steps, races = folder/"Test.sav", [(GAS, 30*max(seconds, 12)+120)], []
    # As in src/quick.h: two rivals and two civilian cars less, nobody catches up, and two laps more than v19 has.
    rules, others = 2 | 2 << 2 | 1 << 4 | 2 << 5, (0,)*FREE
    run = play(game, BOOT+OPEN_RACE+choose(0, 0, 0, 4, -2, 0, -2, 1)+tap(PAUSE)+[(0, 30)], folder/"page", save=save)
    require(run.rules == (rules, *others) and struct.pack(f"<{FREE+1}I", *run.rules) in save.read_bytes(), f"other options: {run.rules}")
    for name, skill, own, turns in (("run", 0, 0, 0), ("semi", 2, 2, 1), ("pro", 1, 3, 1)):
        run = play(game, BOOT+OPEN_RACE+start(0, 0, 0, 0, 0, turns)+steps, folder/name, game.scenery(0), save)
        result, state = on_course(game, run, 0, CIRCUIT, rivals=1), run.state
        require((state["laps"], run.session["pro"], run.rules) == (5, skill, (rules | own << 9, *others)),
                f"{state['laps']} laps, skill {run.session['pro']}, options {run.rules}")
        require(not state["traffic2_frames"] and not state["traffic3_frames"], "there are more civilian cars")
        races.append(state["skyline_distance"]//256)
    require(races == sorted(set(races)), f"the rivals do not get better: {races} m")
    if game.forward(SPRINT):
        other = game.forward(SPRINT)[0]
        on_course(game, play(game, BOOT+OPEN_RACE+start(TO_SPRINT)+steps, folder/"sprint", game.scenery(other), save), other, SPRINT)
    return dict(result, rival_metres=races)


def alone(game, folder, seconds):
    """A free run. The test driver has the street to itself, and behind the lap the same street goes on. The lap has its record,
    and the statistics get the road and nothing else."""
    drives = game.original/DRIVES
    course, most = (driven(game, "lap"), machine.read(drives)["lap"]["seconds"]) if drives.is_file() else (0, 4*seconds)
    first = 1000+int(game.courses[course]["name"]) % 1000
    names = [row["name"] for row in game.courses]
    place = game.forward(CIRCUIT).index(names.index(str(first)))
    package, save = chauffeur(game, folder, names[course]), folder/"Test.sav"
    way = BOOT+OPEN_RACE+start(TO_FREE, place, int(names[course] != str(first)))
    run = play(game, way+[(0, round(30*most)+150)], folder/"run", package=package, save=save)
    state, best = run.state, one_time(run, names[course])
    require((run.session["course"], state["phase"], run.event[13], state["lap"], state["place"]) == (course, RACING, CIRCUIT, 0, 1),
            f"no free run on {names[course]}: {run.session}, {state['phase']}")
    require(not any(state[f"{name}_frames"] for name in FIELD_NAMES+["traffic2", "traffic3"]), "somebody else is on the street")
    require(0 < state["best"] < state["elapsed"] and 0 < state["distance"] < 256*game.courses[course]["metres"],
            f"no second lap: {state['distance']//256} m after {state['elapsed']} ticks")
    require(max(run.costs) < 33_000, "a frame took too long")
    left = play(game, way+[(0, round(30*most)+150)]+LEAVE+[(0, 30)], folder/"left", package=package, save=save)
    metres = game.courses[course]["metres"]+state["distance"]//256  # It stops a picture later than the race that the player leaves.
    require(left.told[:5] == (*[(0, 0, 0)]*4, 0) and abs(left.told[5]-metres) < 5 and not left.points,
            f"other statistics: {left.told}, not {metres} m")
    return dict(title=game.courses[course]["title"], best_s=best, metres=left.told[5], worst_us=max(run.costs))


def halted(game, folder, seconds):
    """A pause and its options. The race goes on behind them as if nothing had been. A gear lever from there works at once, and a
    lap starts again when the player is sure."""
    save, way, on = folder/"Test.sav", BOOT+OPEN_RACE+start()+[(GAS, 150)], [(0, 2), (GAS, 90)]
    options, back = tap(PAUSE)+tap(DOWN, 2)+tap(SPACE), tap(PAUSE)+[(PAUSE, 3)]
    # The speed in mph, and the first of the volumes.
    wander = tap(DOWN)+step(1)+tap(DOWN, 4)+tap(SPACE)+tap(DOWN, 2)+step(-2)+tap(PAUSE)
    plain, run = (play(game, way+steps, folder/name, game.scenery(0), save if name == "run" else None) for name, steps in
                  (("plain", on), ("run", options+wander+back+on[1:])))
    result = on_course(game, run, 0, CIRCUIT)
    moves = [f"{prefix}{name}" for prefix in ("", *(f"{car}_" for car in FIELD_NAMES)) for name in ("distance", "lateral", "speed")]
    wrong = {k: (run.state[k], plain.state[k]) for k in (*moves, "elapsed", "gear", "hits") if run.state[k] != plain.state[k]}
    require(not wrong, f"the pause changes the race: {wrong}")
    require(run.records[OPTIONS] == 2 and run.tuned[2] != plain.tuned[2], f"options {run.records[OPTIONS]}, volumes {run.tuned[2]:#x}")
    # Not every car changes up soon, and on a steep street it may stay in its second gear. So this begins a second behind the start.
    # Drive on until the car changes up without the lever.
    way = BOOT+OPEN_RACE+start()+[(GAS, COUNTDOWN+30)]
    held = play(game, way, folder/"held").state["gear"]
    for frames in (90, 180, 300, 450):
        free = play(game, way+[(0, 2), (GAS, frames)], folder/f"free-{frames}")
        if free.state["gear"] > held:
            break
    else:
        raise ValueError(f"the car stays in gear {held}")
    lever = play(game, way+options+tap(SPACE)+back+[(GAS, frames)], folder/"lever")
    require((lever.records[OPTIONS], lever.state["gear"]) == (1, held), f"gear {lever.state['gear']} with a lever, not {held}")
    asked = play(game, way+tap(PAUSE)+tap(DOWN)+tap(SPACE)+tap(DOWN)+tap(UP)+tap(SPACE), folder/"asked")
    require(asked.state["phase"] == PAUSED and asked.state["elapsed"], "a lap starts again before the player is sure")
    again = play(game, way+tap(PAUSE)+tap(DOWN)+tap(SPACE, 2)+[(GAS, 30)], folder/"again")
    require((again.state["phase"], again.state["elapsed"]) == (1, 0), f"the race did not start again: phase {again.state['phase']}")
    return dict(result, gear=free.state["gear"], lever=lever.state["gear"], worst_paused_us=max(asked.costs))


def kept(game, folder, seconds):
    """Leave the garage, let the drive save, and boot again with the save file."""
    save, car, tune = folder/"Test.sav", 1, 1
    run = play(game, BOOT+OPEN_GARAGE+fit(car, tune)+[(0, 30)], folder/"run", save=save)
    page = struct.pack(f"<{RECORDS}I", *run.records)
    require(run.drive["save_commits"] and page in save.read_bytes(), "the save file lacks the page")
    require(run.records[27:29] == (car+1, tune), f"wrong choice saved: {run.records[27:30]}")
    again = play(game, BOOT+[(0, 45)], folder/"again", save=save)
    require((again.session["car"], again.session["tune"], again.session["mesh_car"], again.session["fitted"]) ==
            (car, tune, car, car*hub.MOST["TUNES"]+tune), f"the car did not come back: {again.session}")
    return dict(car=game.cars[car]["name"], tune=tune)


def chosen(game, folder, seconds):
    """Every switch of the options, SPACE for the throttle, the key of the look back for the hand brake, and a race with the gear
    lever and without instruments. The save file keeps it all."""
    save, words = folder/"Test.sav", (1 | 2 | 32 | 512 | HIDDEN, 0x76043215, 0xba89)
    switches = (tap(UP)+tap(SPACE)+(tap(SPACE)+tap(DOWN))*4+tap(SPACE)+(tap(SPACE)+tap(DOWN))*len(SHOWN)+tap(PAUSE) +
                tap(DOWN, 3)+tap(SPACE)+step(5)+tap(UP, 4)+step(1)+tap(PAUSE)*2)
    pull = (30*seconds+120)//4
    lever = [(0, 10), (SPACE, pull), *[(SPACE | SHIFT_UP, 2), (SPACE, pull-2)]*3]
    run = play(game, BOOT+switches+tap(UP, 3)+tap(SPACE)+start()+lever, folder/"run", game.scenery(0), save, peek=MIRROR)
    result = on_course(game, run, 0, CIRCUIT)
    page = struct.pack(f"<{RECORDS}I", *run.records)
    kept = *run.records[OPTIONS:OPTIONS+2], run.more_keys
    require(kept == words and page in save.read_bytes(), f"not saved: {[hex(word) for word in kept]}")
    require(not any(map(any, run.peeked)), "there is a mirror")
    require(run.motors["motor_writes"] == 0, f"the gamepad vibrates: {run.motors}")
    require((run.state["gear"], run.state["keys"], run.state["view"]) == (4, GAS, 1),
            f"gear {run.state['gear']}, keys {run.state['keys']}, view {run.state['view']}")
    if game.original:
        twin(game, run, game.dedicated(0), folder/"twin", save)
    # The next boot reads the file, and a car whose lever nobody touches stays in its first gear.
    again = play(game, BOOT+OPEN_RACE+start()+[(0, 10), (SPACE, 4*pull)], folder/"again", game.scenery(0), save)
    on_course(game, again, 0, CIRCUIT)
    require((again.state["gear"], again.state["keys"]) == (1, GAS), f"gear {again.state['gear']}, keys {again.state['keys']}")
    return dict(result, gear=run.state["gear"], kmh=run.state["speed"], first_gear_kmh=again.state["speed"])


def seated(game, folder, seconds):
    """The camera at the bumper, from the options page. The race stays the same. A pause has that page too, there one step goes
    one camera back, and the save file keeps that."""
    save, options = folder/"Test.sav", tap(UP)+tap(SPACE)+tap(DOWN, 2)+step(2)+tap(PAUSE)
    run = play(game, BOOT+options+tap(UP, 3)+tap(SPACE)+start()+[(GAS, 30*seconds+120)], folder/"run", game.scenery(0), save)
    result = on_course(game, run, 0, CIRCUIT)
    require((run.state["view"], run.records[OPTIONS]) == BUMPER, f"view {run.state['view']}, options {run.records[OPTIONS]}")
    if game.original:
        twin(game, run, game.dedicated(0), folder/"twin", apart=EYES)
    pause = tap(PAUSE)+tap(DOWN, 2)+tap(SPACE)+tap(DOWN, 2)+step(-1)+tap(PAUSE, 2)
    again = play(game, BOOT+OPEN_RACE+start()+[(GAS, 120)]+pause+[(GAS, 30)], folder/"again", game.scenery(0), save)
    on_course(game, again, 0, CIRCUIT)
    require((again.state["view"], again.records[OPTIONS]) == CLOSE, f"view {again.state['view']} after the pause")
    # The next boot begins with the close camera, so the same key leads to the far one.
    left = play(game, BOOT+OPEN_RACE+start()+[(GAS, 120)]+pause+LEAVE+[(0, 30)], folder/"left", save=save)
    page = struct.pack(f"<{RECORDS}I", *left.records)
    require(left.state["phase"] == 0 and left.records[OPTIONS] == 0 and page in save.read_bytes(),
            f"options {left.records[OPTIONS]} in the menu, not saved")
    return dict(result, slowest_behind_us=max(again.costs))


def displayed(game, folder, seconds):
    """The switches of the instruments. What one of them hides looks as it does without any instrument, by the key for that, and the
    others look as usual. They never change the race."""
    lines = sorted({y for _, *spots in SHOWN.values() for *_, rows in spots for y in rows})
    peek = [*MIRROR, *(("ps1.vram_1m", 2048*y, 2*640) for y in lines)]
    drive, hide = [(GAS, 30*seconds+116)], [(GAS, 60), (GAS | DISPLAY, 2), (GAS, 30*seconds+54)]
    some = "gauges", "mirror", "places", "style"  # The gates move up to the place of the clock if only that is away.

    def page(off):
        switches = [press for row in SHOWN for press in tap(SPACE, int(row in off))+tap(DOWN)]
        return tap(UP)+tap(SPACE)+tap(DOWN, 4)+tap(SPACE)+switches+tap(PAUSE)*2+tap(UP, 3)+tap(SPACE)

    def race(name, off=(), steps=drive):
        # There are lamps that flash. In all pictures they do it at the same time, because every race begins at the same time.
        way = page(off) if off else OPEN_RACE
        wait = sum(frames for _, frames in page(some))-sum(frames for _, frames in way)
        run = play(game, BOOT+[(0, wait)]+way+start()+steps, folder/name, game.scenery(0), peek=peek)
        on_course(game, run, 0, CIRCUIT)
        left, right, *picture = run.peeked
        return run, any(map(any, (left, right))), {y: np.frombuffer(line, np.uint16) for y, line in zip(lines, picture)}

    plain, bare = race("run"), race("bare", steps=hide)
    result, changes = on_course(game, plain[0], 0, CIRCUIT), {}
    for name, off in (("some", some), ("others", [row for row in SHOWN if row not in some])):
        run, mirror, picture = race(name, off)
        moves = {k: (run.state[k], plain[0].state[k]) for k in ("distance", "lateral", "speed", "elapsed", "place") if run.state[k] != plain[0].state[k]}
        require(not moves and run.records[OPTIONS] == sum(SHOWN[row][0] for row in off), f"options {run.records[OPTIONS]}, another race: {moves}")
        require(mirror == ("mirror" not in off), f"{name}: the mirror does not follow its switch")
        for row, left, right, rows in ((row, *spot) for row, (_, *spots) in SHOWN.items() for spot in spots):
            here, usual, empty = (np.stack([shown[y][left:right] for y in rows]) for shown in (picture, plain[2], bare[2]))
            wrong, change = (100*float(np.mean(a != b)) for a, b in ((here, empty if row in off else usual), (usual, empty)))
            require(wrong < 2 and change > 5, f"{row} {'off' if row in off else 'on'}: {wrong:.0f} percent look different, of {change:.0f}")
            changes[row] = round(change)
    return dict(result, percent_of_their_places=changes)


def handled(game, folder, seconds):
    """The hand brake in a turn. The car turns farther and loses speed, the gamepad shakes, and the other keys do their work:
    one hides the instruments, and the other one goes through the cameras. The save file keeps the camera."""
    # On the first straight. Behind it, a car that only knows the throttle slides anyway.
    save, way = folder/"Test.sav", BOOT+OPEN_RACE+start()+[(GAS, 270)]
    runs = [play(game, way+[(GAS | RIGHT | hand, 14)], folder/name) for name, hand in (("run", HAND), ("without", 0))]
    for run in runs:
        on_course(game, run, 0, CIRCUIT)
    (slip, kmh, motors), (little, faster, _) = ((abs(run.state["slip_angle"]), run.state["speed"], run.motors["motors"]) for run in runs)
    require(slip > 2*little and kmh < faster-4, f"the hand brake does little: slip {slip} and {little}, speed {kmh} and {faster}")
    require(motors >> 8 >= 80 and runs[0].motors["motor_writes"] >= 12, f"the gamepad does not vibrate: {runs[0].motors}")
    # The race goes on as if nobody had pressed the other two, which v19 does not have.
    sight = [(GAS, 30), (GAS | DISPLAY, 2), (GAS, 30), *[(GAS | CAMERA, 2), (GAS, 8)]*2]
    run = play(game, way+sight, folder/"sight", game.scenery(0), save, peek=[BARE])
    result = on_course(game, run, 0, CIRCUIT)
    require((run.state["view"], run.records[OPTIONS], *run.peeked) == (*BUMPER, bytes([1, 0, 0, 0])),
            f"view {run.state['view']}, options {run.records[OPTIONS]}, instruments {run.peeked}")
    if game.original:
        twin(game, run, game.dedicated(0), folder/"twin", apart=EYES | {"alerts"})
    # The third time leads back to the first camera, and the second time shows the instruments again.
    again = play(game, way+sight+[(GAS | CAMERA | DISPLAY, 2), (GAS, 8)]+LEAVE+[(0, 30)], folder/"again", save=save, peek=[BARE])
    require((again.records[OPTIONS], *again.peeked) == (BUMPER[1], bytes(4)) and
            struct.pack(f"<{RECORDS}I", *again.records) in save.read_bytes(), f"options {again.records[OPTIONS]}, instruments {again.peeked}")
    return dict(result, slip=slip, without=little, kmh=kmh, faster=faster, motors=hex(motors))


def scraped(game, folder, seconds):
    """Sparks. A car that leans on a wall sends a shower of them back along it, and they are in the picture. Without a wall there are
    none, and that run ends before a bend brings one. The race is the same one from the bumper and with a look back. In a pause the
    options push the car aside, and the sparks do not draw lines to where they were."""
    header = (Path(__file__).resolve().parents[1]/"src"/"foreground.h").read_text(encoding="utf-8")
    embers = [int(word, 16) for word in re.search(r"ember\[\]=\{([^}]*)\}", header)[1].split(",")]
    embers = [(rgb >> 19 & 31) | (rgb >> 11 & 31) << 5 | (rgb >> 3 & 31) << 10 for rgb in embers]
    flown = g.DRAM, 0x180000+4*(len(STATE)+4), 4  # Behind LOOKING.
    peek = [flown, *(("ps1.vram_1m", 2048*y+2*330, 2*150) for y in range(270, 470, 4))]  # To the right of the car.
    way, lean = BOOT+OPEN_RACE+start(TO_FREE)+[(GAS, COUNTDOWN+150)], GAS | RIGHT
    runs = {}
    for name, steps in (("run", [(lean, 80)]), ("without", [(GAS, 30)]), ("bumper", [(lean | CAMERA, 2), (lean, 18)]*2+[(lean, 40)]),
                        ("back", [(lean, 60), (lean | BEHIND, 20)]),
                        ("pause", [(lean, 80), *tap(PAUSE), *tap(DOWN, 2), *tap(SPACE), (0, 30)])):
        run = runs[name] = play(game, way+steps, folder/name, peek=peek)
        require(run.state["phase"] == (PAUSED if name == "pause" else RACING) and max(run.costs) < 33_000,
                f"{name}: phase {run.state['phase']}, {max(run.costs)} us")
    require(not runs["without"].state["hits"], "the drive without a wall hits something")
    many, none, still = ((struct.unpack("<I", run.peeked[0])[0], sum(int(np.isin(np.frombuffer(row, "<u2") & 32767, embers).sum())
                         for row in run.peeked[1:])) for run in (runs["run"], runs["without"], runs["pause"]))
    require(many[0] > 20 and many[1] > 40 and not none[0] and many[1] > 4*none[1], f"sparks and their dots: {many} at a wall, {none} without")
    require(still[0] > 20 and still[1] <= many[1], f"sparks and their dots: {still} in a pause, {many} before")
    moves = "distance", "lateral", "speed", "hits", "gear"
    ways = {name: (*(run.state[key] for key in moves), struct.unpack("<I", run.peeked[0])[0]) for name, run in runs.items()
            if name not in ("without", "pause")}
    require(len(set(ways.values())) == 1 and runs["bumper"].state["view"] == BUMPER[0] and runs["back"].state["phase"] == RACING,
            f"another race: {ways}, view {runs['bumper'].state['view']}")
    return dict(sparks=many[0], dots=many[1], hits=runs["run"].state["hits"], kmh=runs["run"].state["speed"],
                worst_us=max(max(run.costs) for run in runs.values()))


def smoked(game, folder, seconds):
    """Smoke. The nitrous that goes off before GO rises from both sides of the hood, the tyres smoke where they turn on the spot or
    slide, and the exhaust bangs when the engine comes up again. A car that rolls leaves nothing. Some of it lies on the car, but not
    from the bumper, and the race is the same one."""
    street = [("ps1.vram_1m", 2048*y, 1280) for y in range(200, 480, 8)]
    peek = [FUMES, ("saturn.vdp1_vram_512k", 0, 1536), *street]

    def seen(name, *steps):
        run = play(game, BOOT+OPEN_RACE+start(TO_FREE)+list(steps), folder/name, peek=peek)
        require(max(run.costs) < 33_000, f"{name}: {max(run.costs)} us")
        commands = [struct.unpack_from("<16H", run.peeked[1], at) for at in range(0, 1536, 32)]
        commands = commands[:next(i for i, words in enumerate(commands) if words[0] >> 15)]
        dots = np.frombuffer(b"".join(run.peeked[2:]), "<u2").reshape(-1, 640)
        light = sum((dots >> shift & 31).astype(int) for shift in (0, 5, 10))
        return run, *struct.unpack("<3I", run.peeked[0]), sum(words[4] >= 0x70000 >> 3 for words in commands), light

    # While the car waits, nothing in the street but the nitrous gets lighter, and nothing darker.
    waiting, *none, light = seen("waiting", (0, 40))
    purge, clouds, bangs, jets, veils, lighter = seen("purge", (NITRO, 40))
    require(waiting.state["phase"] == purge.state["phase"] == RACING-1, f"phases {waiting.state['phase']} and {purge.state['phase']}")
    more, less = (int(np.count_nonzero(change > 2)) for change in (lighter-light, light-lighter))
    require(not any(none) and jets > 20 and clouds == 2*jets and not bangs and more > 300 > 10*less,
            f"purge: {jets} pictures with {clouds} clouds, {more} lighter dots and {less} darker ones, {none} without")
    off, straight = [(GAS, COUNTDOWN+25)], [(GAS, COUNTDOWN+120)]
    spun, rolled, still = (seen(name, *steps)[1:5] for name, steps in (("start", off), ("rolling", straight), ("straight", straight+[(GAS, 40)])))
    require(spun[0] >= 6 and spun[3] and not any(spun[1:3]) and still[0] == rolled[0] and not still[3],
            f"clouds, bangs, purges and those on the car: {spun} at the start, {rolled} and {still} behind it")
    # A slide in both cameras. Then the brakes, and the pedal once more.
    slide = GAS | RIGHT | HAND
    (chase, *slid, _), (bumper, *hidden, _) = (seen(name, *straight, *turn) for name, turn in (
        ("slide", [(slide, 18)]), ("bumper", [(slide | CAMERA, 2), (slide, 4)]*2+[(slide, 6)])))
    moves = "distance", "lateral", "speed", "hits", "gear", "slip_angle"
    ways = [[run.state[key] for key in moves] for run in (chase, bumper)]
    require(slid[0] > still[0]+4 and slid[3] and slid[:3] == hidden[:3] and not hidden[3] and ways[0] == ways[1] and
            bumper.state["view"] == BUMPER[0], f"a slide: {slid}, {hidden} from the bumper, {ways}, view {bumper.state['view']}")
    again, _, bangs, *_ = seen("bang", *straight, (BRAKE, 45), (GAS, 60))
    require(bangs >= 1, "no bang")
    return dict(clouds=slid[0], on_the_car=max(spun[3], slid[3]), purges=jets, lighter_dots=more, bangs=bangs, kmh=chase.state["speed"],
                worst_us=max(max(run.costs) for run in (waiting, purge, chase, bumper, again)))


def smeared(game, folder, seconds):
    """The blur at speed, and its switch behind those of the instruments. It is the same race without it, and the same picture as long
    as the car is slow. At speed the sides of the street lose their edges, but not their light. Where the road leads to stays sharp,
    and the sky behind the city can still be seen."""
    lines = range(2, 480, 4)
    peek = [BLUR, *(("ps1.vram_1m", 2048*y, 2*640) for y in lines)]
    page = tap(UP)+tap(SPACE)+tap(DOWN, 4)+tap(SPACE)+tap(DOWN, len(SHOWN))+tap(SPACE)+tap(PAUSE)*2+tap(UP, 3)+tap(SPACE)
    later = sum(frames for _, frames in page)-sum(frames for _, frames in OPEN_RACE)  # Lamps flash at the same time then.

    def race(name, sharp, *steps):
        run = play(game, BOOT+(page if sharp else [(0, later)]+OPEN_RACE)+start()+list(steps), folder/name, peek=peek)
        mark, *rows = run.peeked
        require(run.records[OPTIONS] == sharp*SHARP, f"{name}: options {run.records[OPTIONS]}")
        dots = np.frombuffer(b"".join(rows), "<u2").reshape(-1, 640)
        return run, int.from_bytes(mark, "little"), np.stack([dots >> shift & 31 for shift in (0, 5, 10)], 2).astype(int), dots > 0

    slow = [(GAS, COUNTDOWN+75)]
    (calm, none, *early), (same, never, *other) = (race(name, name == "calm", *slow) for name in ("calm", "slow"))
    other = float((early[0] != other[0]).any(2).mean())  # The wind is another one each time, and it moves the rain.
    require(not none and not never and calm.state["speed"] == same.state["speed"] < 90 and other < .002,
            f"another picture at {same.state['speed']} km/h: {100*other:.2f} percent")
    # Nobody steers, and a wall can take the speed away at any moment. So the picture is the one of the fastest moment of some.
    drives = {name: [(GAS, 30*seconds), (GAS | NITRO, boost)] for name, boost in (("run", 90), ("shorter", 60), ("shortest", 30))}
    fastest, (run, mark, soft, more) = max(((name, race(name, False, *way)) for name, way in drives.items()), key=lambda drive: drive[1][0].state["speed"])
    sharp, none, clear, full = race("sharp", True, *drives[fastest])
    result = on_course(game, run, 0, CIRCUIT)
    moves = {k: (run.state[k], sharp.state[k]) for k in ("distance", "lateral", "speed", "elapsed", "place") if run.state[k] != sharp.state[k]}
    require(not moves and not none and mark == 0xe6000001, f"marks {none:#x} and {mark:#x} at {run.state['speed']} km/h, another race: {moves}")

    def part(y0, y1, *columns):  # No instrument is there.
        rows = [i for i, y in enumerate(lines) if y0 <= y < y1]
        return [np.concatenate([picture[rows][:, x0:x1] for x0, x1 in columns], 1) for picture in (clear, soft, full, more)]

    edges, light = [], []
    for picture in part(260, 340, (0, 200), (440, 640))[:2]:
        edges.append(float(np.abs(np.diff(picture, axis=1)).mean()))
        light.append(picture.mean((0, 1)))
    brighter = float(np.abs(light[1]-light[0]).max())
    require(edges[1] < .75*edges[0] and brighter < 1, f"edges {edges[0]:.2f}, now {edges[1]:.2f}, and the light is {brighter:.2f} of 31 off")
    far, near, had, _ = part(150, 250, (256, 384))
    moved = float((np.abs(near-far).max(2) > 1)[had].mean())
    _, _, had, has = part(114, 200, (0, 256), (384, 640))
    closed = float((has & ~had).sum()/max(1, (~had).sum()))
    require(moved < .06 and closed < .5, f"{100*moved:.1f} percent of the far end and {100*closed:.0f} percent of the sky look different")
    return dict(result, kmh=run.state["speed"], edges_percent=round(100*edges[1]/edges[0]), light_off=round(brighter, 2),
                worst_us=max(run.costs), sharp_us=max(sharp.costs))


def leaps(game):
    """The courses on which cars fly, each with the metres from its start to the first jump. The nearest one comes first."""
    path = game.original and game.original/line.JUMPS
    if not (path and path.is_file()):
        return []
    edges = {number: [8*row[1] for row in told["jumps"]] for number, told in machine.read(path).items()}
    return sorted((min(edges[row["name"]]), int(row["name"])) for row in game.courses if edges.get(row["name"]))


def climbs(game):
    """The steepest hill of each circuit and sprint: how steep it is in percent, the metres to where it begins, and the course."""
    path = game.original and game.original/line.JUMPS
    told = machine.read(path) if path and path.is_file() else {}
    rows = [(int(row["name"]), told.get(row["name"], {}).get("hill")) for row in game.courses if row["event"] in (CIRCUIT, SPRINT)]
    return [(hill[0], 8*hill[1], number) for number, hill in rows if hill]


def flown(game, folder, seconds):
    """A jump. The car of the test driver leaves the road, and cameras at the roadside show that in slow motion, if the options ask for
    short jumps too. Without these cameras it is the same race, to the last bit."""
    def race(number, name, pictures, turns):
        event, first = hub.event_of(number), 1000+number % 1000
        place = [game.courses[i]["name"] for i in game.forward(event)].index(str(first))
        page = tap(UP)+tap(SPACE)+tap(DOWN, 4)+tap(SPACE)+tap(DOWN, len(SHOWN)+1)+step(turns)+[(0, 8-4*turns)]+tap(PAUSE)*2+tap(UP, 3)
        way = BOOT+page+tap(SPACE)+start(event, place, int(number != first))
        run = play(game, way+[(0, pictures)], folder/f"{number}-{name}", package=package, peek=[LOOKING, JUMPED, *CARS])
        on_course(game, run, course, event)
        require(run.records[OPTIONS] == WATCHING[turns] and run.state["max_us"] < 33_000,
                f"{name}: options {run.records[OPTIONS]}, {run.state['max_us']} us")
        return run, *struct.unpack("<6I", b"".join(run.peeked[:2]))

    for metres, number in leaps(game)[:3]:
        course = [row["name"] for row in game.courses].index(str(number))
        (folder/str(number)).mkdir()
        package = chauffeur(game, folder/str(number), number)
        pictures = COUNTDOWN+30*(metres//25+8)
        run, _, _, jumps, watched, began, added = race(number, "run", pictures, 1)
        if watched:
            break
    else:
        raise ValueError(f"no camera has seen a jump on {[number for _, number in leaps(game)[:3]]}")
    # The first of these cameras has the car for longer than that.
    (half, back, lens, *_), (plain, *none) = (race(number, name, count, turns) for name, count, turns in (
        ("half", pictures-run.state["frame"]+began+12, 1), ("plain", pictures-added, 2)))
    dots = np.frombuffer(b"".join(half.peeked[2:]), "<u2").reshape(-1, 640) != 0
    require((half.state["view"], back) == (JUMP, 1) and 400 <= lens <= 800 and dots.sum() > 60,
            f"view {half.state['view']}, lens {lens}, {dots.sum()} dots of a car")
    wrong = {k: (run.state[k], plain.state[k]) for k in STATE
             if k not in CLOCKS | STEPS | EYES | {"alerts"} and run.state[k] != plain.state[k]}
    require(not wrong and run.event == plain.event and none == [0, 400, jumps, 0, 0, 0], f"another race without them: {wrong}, {none}")
    return dict(title=game.courses[course]["title"], metres=metres, jumps=jumps, pictures=watched, added=added, lens=lens,
                dots=int(dots.sum()), worst_us=max(row.state["max_us"] for row in (run, half, plain)))


def turned(game, folder, seconds):
    """A look back. The ST018 has the other program then, and its first one again as soon as the key is up. Its stack never comes
    close to them. The race stays the same, and no wall ahead has lost its picture."""
    streets, room = (game.root/hub.STREETS).read_bytes(), (hub.AT["STREETS_END"]-hub.AT["STREETS"])//2
    programs = [streets[at:at+VIEW] for at in (0, room)]
    load = dict(zip(hub.PARTS, game.courses[0]["parts"]))["city.bin"]
    city_at = game.targets[load["target"]], load["offset"], city.STRIDE*(game.courses[0]["metres"]//8)
    peek = [("snes.st018_ram_16k", 0, 4*VIEW), LOOKING, *MIRROR, city_at]
    way = BOOT+OPEN_RACE+start()+[(GAS, 30*seconds+120)]
    run = play(game, way+[(GAS | BEHIND, 20)], folder/"run", peek=peek)
    on_course(game, run, 0, CIRCUIT)
    memory, looking, *mirror, _ = run.peeked
    require((memory[:VIEW], looking) == (programs[1], bytes([1, 0, 0, 0])), "the view back is missing")
    require(any(map(any, mirror)), "there was no mirror before")
    again = play(game, way+[(GAS | BEHIND, 45), (GAS, 15)], folder/"again", peek=peek)
    result = on_course(game, again, 0, CIRCUIT)
    memory, looking, *_, sectors = again.peeked
    require((memory[:VIEW], looking) == (programs[0], bytes(4)), "the view ahead does not come back")
    # Nobody has written where the stack has not been.
    unused = hub.SWAP-room-len(memory[room:hub.SWAP].lstrip(b"\0"))
    require(unused >= 32, "the stack of the street program is too large")
    original, here, dark = game.read(load["lba"], load["sectors"]), again.state["segment"], 0
    for i in range(0, len(sectors), city.STRIDE):
        ahead = (i//city.STRIDE-here) % (len(sectors)//city.STRIDE)
        for k in range(city.DRAWN[0][0]):
            shown, own = (struct.unpack_from("<I", raw, i+at+4*k)[0] for raw, at in ((sectors, city.LOOKS_AT), (original, city.OWN_AT)))
            far = max(last for panels, last in city.DRAWN if k < panels)  # The street program goes no farther with this panel.
            require(shown == own or shown == DARK and ahead > far, f"panel {k} of the sector {ahead} ahead shows {shown:#x}")
            dark += shown != own
    if game.original:
        twin(game, again, game.dedicated(0), folder/"twin", apart=EYES | {"alerts"})
    return dict(result, slowest_behind_us=max(run.costs+again.costs), dark_elsewhere=dark, stack=hub.SWAP-room-unused)


def painted(game, folder, seconds):
    """A metallic paint, a window tint and a neon light. The race stays the same. The save file keeps the look of each car."""
    save, page = folder/"Test.sav", Palette(game.read(game.looks["lba"], 1))
    picks = [(group, page.cells(group)//2) for group in (1, WINDOWS, NEON) if page.cells(group)]
    look = page.look(*picks)
    away = len(game.below())  # From this row to the one that leads to the race.
    keys = (tap(UP, 1+away)+tap(SPACE)+[press for pick in picks for press in page.go(*pick)+tap(SPACE)] +
            tap(PAUSE)+tap(DOWN, away)+tap(SPACE))
    run = play(game, BOOT+OPEN_GARAGE+keys+start()+[(GAS, 30*seconds+120)], folder/"run",
               game.scenery(0)+game.windows(game.looks), save)
    result = on_course(game, run, 0, CIRCUIT)
    style = 3+(look & 255)  # The first four paints are part of every race program.
    require(run.records[LOOK] == look and struct.pack(f"<{RECORDS}I", *run.records) in save.read_bytes() and
            run.state["style"] == style, f"look {run.records[LOOK]:#x} in place of {look:#x}, paint {run.state['style']}")
    if game.original:
        twin(game, run, game.dedicated(0), folder/"twin", apart=("style",))
    again = play(game, BOOT+[(0, 30)], folder/"again", save=save)
    other = play(game, BOOT+OPEN_GARAGE+tap(RIGHT)+[(0, 30)], folder/"other", save=save)
    require((again.state["style"], other.state["style"]) == (style, 0), "the look went to another car")
    return dict(result, look=hex(look))


def vivid(rows, name="color"):
    """The number of the most colourful one, counted from one."""
    return 1+max(range(len(rows)), key=lambda i: (len(set(rows[i][name])), max(rows[i][name])-min(rows[i][name])))


def lit(raw, facing, turned=None, first=0):
    """How far the faces of a part of the table of light are from the ones of this paint, as look_row() of src/looks.h mixes them. first is
    where its 16 slopes begin in look_level. The table is born with rounded numbers, so one is still right."""
    base = np.frombuffer(raw, "<u4")[::2].reshape(16, 2, 32)  # All directions come twice.
    slopes, lamps = map(np.array, polygons.looks())
    facing, turned, weight = np.array(facing), np.array(facing if turned is None else turned), slopes[first:first+16]
    own, bright = facing*256+(turned-facing)*weight[:, 6:], weight[:, :1]+(weight[:, 1:2]*lamps[:, 0]+128 >> 8)
    wanted = np.minimum(own[:, None]*bright[..., None]+32768 >> 16, 255)
    return int(abs(np.stack([base >> shift & 255 for shift in (16, 8, 0)], -1).astype(int)-wanted[:, None]).max())


def accented(game, folder, seconds, car=0, tune=1):
    """Colours of their own for a spoiler, rims, an exhaust and the calipers behind the rims. The board has the rims that shapes.py
    mixes, and the table of light shows the other two. The race stays the same. The save file keeps the colours of each car, and a
    part that the car came with takes none."""
    save, table = folder/"Test.sav", game.read(game.looks["lba"], game.looks["sectors"])
    colours, rows, page = looks.unpack(table), game.wardrobe(car), Palette(table)
    below, parts, lights = len(game.below(car)), len(Palette.PARTS), game.light(0)
    picks = [min(1, len(row)-1) if kind in (shapes.BLOCKS.index("spoiler"), RIM, shapes.BLOCKS.index("exhaust")) else 0 for kind, row in enumerate(rows)]
    numbers = [vivid([row for row in colours["paints"] if row["finish"] == 0], "facing"), *(vivid(colours[name]) for name in ("rims", "pipes", "brakes"))]
    paint, rim, pipe, brake = (rows[number-1] for rows, number in zip((colours["paints"], colours["rims"], colours["pipes"], colours["brakes"]), numbers))
    # As it comes, the car takes no colour. Its brakes are of iron once they are better ones.
    stock = game.rims(car, 0, None, IRON)
    keys = [press for i in range(parts) for press in page.open()+page.dye(i+1, 1)+tap(PAUSE)]
    run = play(game, BOOT+OPEN_GARAGE+tap(UP, 1+below)+keys+tap(UP, 3)+step(tune)+[(0, 30)], folder/"stock", stock[0]+stock[1], save)
    worn(run, rims=stock)
    require(not (run.missing or any(run.accents)), f"a stock car has colours of its own: {run.accents[:2]}, {len(run.missing)} other rims")

    page = Palette(table)
    fit = tap(DOWN)+step(tune)+tap(DOWN, 2)+tap(SPACE)+[press for pick in picks[1:] for press in step(pick)+tap(DOWN)]+tap(PAUSE)+tap(DOWN)
    dye = page.open()+[press for i, number in enumerate(numbers) for press in page.dye(i+1, number)]
    painted = game.rims(car, picks[RIM], rim["color"], brake["color"])
    peek = [(g.DRAM, lights+8192*polygons.MATERIALS.index(name), 8192) for name in ("paint", "spoiler", "pipe")]
    run = play(game, BOOT+OPEN_GARAGE+fit+dye+tap(PAUSE)+tap(DOWN, below)+tap(SPACE)+start()+[(GAS, 30*seconds+120)], folder/"run",
               [*game.scenery(0), *painted[0], *painted[1]], save, peek=peek)
    worn(run, rims=painted)
    result = on_course(game, run, 0, CIRCUIT, car, tune)
    require(run.blocks == [row[pick][0] for row, pick in zip(rows, picks)], f"other parts on the car: {run.blocks}")
    require(run.accents[car] == page.word() and struct.pack("<I", page.word()) in save.read_bytes(), f"the save has {run.accents[car]:#x}")
    off = [lit(raw, *colour) for raw, colour in zip(run.peeked, ((polygons.PAINTS[0],), (paint["facing"], paint["turned"]), (pipe["color"], None, 32)))]
    require(max(off) <= 1, f"other colours on the car, its spoiler and its exhaust, by up to {off}")
    if game.original:
        twin(game, run, game.dedicated(0, car, tune), folder/"twin")
    again = worn(play(game, BOOT+[(0, 60)], folder/"again", painted[0]+painted[1], save), rims=painted)
    require(not again.missing and again.accents == run.accents, f"the colours did not come back: {len(again.missing)}, {again.accents[car]:#x}")
    # Without the better brakes the calipers are those of the car again, and the player can wash the rims.
    washed = game.rims(car, picks[RIM])
    bare = worn(play(game, BOOT+OPEN_GARAGE+tap(DOWN)+step(-tune)+tap(DOWN, 3)+page.open()+page.dye(2, 0)+[(0, 45)], folder/"washed",
                     washed[0]+washed[1], save), rims=washed)
    require(not bare.missing and bare.accents[car] == page.word(), f"the rims keep their colour: {len(bare.missing)}, {bare.accents[car]:#x}")
    result.update(numbers=numbers, slowest_menu_us=max(max(run.costs), max(bare.costs)))
    if len(game.cars) > 1:
        other = play(game, BOOT+OPEN_GARAGE+tap(RIGHT)+[(0, 60)], folder/"other", save=save, peek=[RIMS])
        require(not any(other.accents[1:]) and other.session["car"] == 1 and struct.unpack("<2I", *other.peeked)[other.rows >> RIM & 1] == 0,
                "another car has the colours too")
    return result


def kept_coat(records, at):
    """The number of the part of each kind that two words of the save page hold. The body itself comes first."""
    return [records[at+word] >> shift & mask for word, shift, mask in bodywork.fields()]


def bodied(game, folder, seconds, car=0):
    """Another part of every kind on the first car, but no wide body. The race stays the same. The save file keeps what each car wears."""
    save, rows = folder/"Test.sav", game.wardrobe(car)
    picks = [kind and ((len(row)-1)*(kind % 2) or min(1, len(row)-1)) for kind, row in enumerate(rows)]
    keys = [press for row, pick in list(zip(rows, picks))[1:]
            for press in step(pick if 2*pick <= len(row) else pick-len(row))+tap(DOWN)]
    wanted, places = [row[pick] for row, pick in zip(rows, picks)], []
    for kind, (lba, sectors, *_) in enumerate(wanted):
        places.append([game.block(kind, row, lba, sectors) if lba else [] for row in (0, 1)])
    leave = tap(PAUSE)+tap(DOWN, 1+len(game.below(car)))+tap(SPACE)
    run = play(game, BOOT+OPEN_BODY+keys+[(0, 60)]+leave+start()+[(GAS, 30*seconds+120)], folder/"run",
               [*game.scenery(0), *(window for pair in places for windows in pair for window in windows)], save)
    # Each block has two places, and only the one on display counts.
    spare = {(bank, hex(at)) for kind, pair in enumerate(places) for bank, at, _ in pair[~run.rows >> kind & 1]}
    run.missing = [gap for gap in run.missing if gap not in spare]
    result = on_course(game, run, 0, CIRCUIT)
    require(run.blocks == [lba for lba, *_ in wanted], f"other parts on the car: {run.blocks}")
    require(kept_coat(run.records, COAT+2*car) == picks and struct.pack(f"<{RECORDS}I", *run.records) in save.read_bytes(),
            f"not saved: {kept_coat(run.records, COAT+2*car)} in place of {picks}")
    if game.original:
        twin(game, run, game.dedicated(0), folder/"twin")
    again = play(game, BOOT+[(0, 60)], folder/"again", save=save)
    require(again.blocks == run.blocks, f"the parts did not come back: {again.blocks}")
    if len(game.cars) > 1:
        other = play(game, BOOT+OPEN_GARAGE+tap(RIGHT)+[(0, 60)], folder/"other", save=save)
        require(other.blocks == [row[0][0] for row in game.wardrobe(1)], "another car wears them too")
    return dict(result, parts=picks[1:])


def widened(game, folder, seconds):
    """A wide body takes the place of the bumpers and the skirts, and those stay as they are until it is gone. Its wheels stand further
    out. A vinyl, the lines of the doors and the stickers lie on it as on the disc, and the race stays the same. The save file keeps it.
    One that cannot be read is not there."""
    car = next(i for i in range(len(game.cars)) if len(game.wardrobe(i)[0]) > 1)
    save, rows = folder/"Test.sav", game.wardrobe(car)
    body, bumper = len(rows[0])-1, min(1, len(rows[1])-1)
    # The last row of the page has the wide bodies, right above the first one. Below them the keys change nothing but the cursor.
    keys = (tap(DOWN, 3)+tap(SPACE)+step(bumper)+tap(UP)+step(body)+[(0, 45)] +
            [press for _ in range(3) for press in tap(DOWN)+tap(RIGHT)]+tap(PAUSE))
    numbers, plain = [body, bumper]+[0]*(len(rows)-2), [0, bumper]+[0]*(len(rows)-2)
    pictures = panes = ((), ())
    views = lambda body: {}
    if game.cars[car]["vinyls"]["sectors"] and game.brands["sectors"]:
        table, (offers, _) = game.read(game.looks["lba"], game.looks["sectors"]), game.vinyls(car)
        page, table, sheet, labels = Palette(table), looks.unpack(table), Sheet(offers), Labels(game, car, body=body)
        paint = table["paints"][page.number(0, 1)-1]
        keys += tap(DOWN)+tap(SPACE)+page.go(0, 1)+tap(SPACE)+tap(PAUSE)+tap(DOWN)+tap(SPACE)+[(0, 20)]
        keys += sheet.pick(offers[0])+tap(PAUSE)+tap(DOWN)+tap(SPACE)+[(0, 20)]
        for i, zone in enumerate(zone for zone in labels.zones if zone.endswith(("door", "panel"))):
            keys += labels.turn(zone)+labels.arrange(i % 2 == 1 and len(labels.zones[zone]) > 1)
            keys += labels.place(labels.zones[zone][labels.layout(zone)]-1)+labels.pick((5*i+1) % len(labels.offered), i % 2 == 0)
        keys += [(0, 45)]+tap(PAUSE)+tap(DOWN, game.onward("decals", car))

        def views(body):
            return dict(pictures=game.picture(car, paint, table["inks"], sheet.layers, labels, body))
    else:
        keys += tap(DOWN, 1+len(game.below(car)))

    def seen(name, steps, numbers, package=None):
        """What stands on the wheels and the paint of a car with these parts belongs there."""
        more = dict(views(numbers[0]), rims=game.wheels(car, 0, numbers[0]))
        windows = [window for rows in more.values() for row in rows for window in row]
        run = worn(play(game, steps, folder/name, windows, save, package, peek=[TRACK]), **more)
        require(run.missing == [] and run.blocks == game.shown(car, numbers), f"{name}: {run.blocks}, {run.missing[:4]}")
        wide = game.read(*rows[0][numbers[0]][:2])
        front, rear = struct.unpack_from("<2i", wide, shapes.HEAD.size) if numbers[0] else (0, 0)
        require(struct.unpack("<2I", *run.peeked)[run.rows >> RIM & 1] == front | rear << 16, f"{name}: other wheels {run.peeked}")
        return run

    run = seen("garage", BOOT+OPEN_GARAGE+step(car)+[(0, 30*bool(car))]+keys, numbers)
    require(kept_coat(run.records, COAT+2*car) == numbers, f"not kept: {kept_coat(run.records, COAT+2*car)}")
    drive = BOOT+[(0, 60)]+OPEN_RACE+start()+[(GAS, 30*seconds+120)]
    run = play(game, drive, folder/"run", game.scenery(0), save)
    result = on_course(game, run, 0, CIRCUIT, car)
    require(run.blocks == game.shown(car, numbers), f"other parts in the race: {run.blocks}")
    if game.original and not car:
        twin(game, run, game.dedicated(0), folder/"twin", apart=("style",))
    first = rows[0][body][0]

    def spoil(raw):
        """The place of this body in the list of parts."""
        at = game.cars[car]["shapes"]["lba"]*hub.SECTOR+bodywork.HEAD.size+body*bodywork.SHAPE.size
        require(struct.unpack_from("<I", raw, at) == (first,), "the list has another part there")
        struct.pack_into("<I", raw, at, game.sectors)

    broken = seen("broken", BOOT+[(0, 150)], plain, copy(game, folder, spoil))
    require(broken.session["error"] == 2 and kept_coat(broken.records, COAT+2*car) == numbers, "a body that cannot be read")
    off = BOOT+OPEN_BODY+tap(UP)+step(-body)+tap(PAUSE)+[(0, 60)]
    require(kept_coat(seen("off", off, plain).records, COAT+2*car) == plain, "the car still has its wide body")
    return dict(result, body=body, wider_mm=[round(value/1.024) for value in struct.unpack_from("<2i", game.read(*rows[0][body][:2]), shapes.HEAD.size)])


def worn(run, pictures=(), panes=((), ()), rims=((), ())):
    """The picture on the paint lies in one of two places, and so do the body with the windows and the rims. Forget the places that
    are not in use."""
    require(not pictures or run.skin in SKINS, "the car has no vinyls")
    spare = {(bank, hex(at)) for bank, at, _ in (*(pictures and pictures[1-SKINS.index(run.skin)]), *panes[~run.rows & 1], *rims[~run.rows >> RIM & 1])}
    run.missing = [gap for gap in run.missing if gap not in spare]
    return run


def decorated(game, folder, seconds, car=0):
    """A vinyl in each of the four layers, in other colours and on another paint. The picture on the car is the one that
    skins.py mixes, and the race stays the same. The save file keeps the layers of each car. A layer that cannot be read is
    left out, and a car whose list cannot be read has none."""
    save, table = folder/"Test.sav", game.read(game.looks["lba"], game.looks["sectors"])
    (offers, _), page, table = game.vinyls(car), Palette(table), looks.unpack(table)
    pick = 1 if page.cells(1) else 0, 1
    paint, sheet = table["paints"][page.number(*pick)-1], Sheet(offers)
    keys = tap(UP, 1+game.onward("paint", car))+tap(SPACE)+page.go(*pick)+tap(SPACE)+tap(PAUSE)+tap(DOWN)+tap(SPACE)+[(0, 20)]
    for i in range(skins.LAYERS):
        # The last one of its kind, from kinds all over the list.
        keys += sheet.turn(i) if i else []
        kinds = list(dict.fromkeys(row["group"] for row in sheet.on_offer()))
        vinyl = sheet.on_offer(kinds[(2*i+1)*len(kinds)//(2*skins.LAYERS)])[-1]
        keys += sheet.pick(vinyl)
        for k in range(vinyl["inks"]):
            keys += sheet.dye(k, (sheet.layers[i][1][k]+17+i) % len(table["inks"]))
    chosen = sheet.layers
    pictures = game.picture(car, paint, table["inks"], chosen)
    run = worn(play(game, BOOT+OPEN_GARAGE+keys+tap(PAUSE)+tap(DOWN, game.onward("vinyls", car))+tap(SPACE)+start()+[(GAS, 30*seconds+120)],
                    folder/"run", [*game.scenery(0), *sum(pictures, [])], save), pictures)
    result = on_course(game, run, 0, CIRCUIT)
    wanted = sheet.words()
    require(run.layers[car] == wanted and not any(map(any, run.layers[:car]+run.layers[car+1:])) and
            struct.pack("<4I", *wanted) in save.read_bytes(), f"not saved: {run.layers[car]} in place of {wanted}")
    if game.original:
        twin(game, run, game.dedicated(0), folder/"twin", apart=("style",))
    again = worn(play(game, BOOT+[(0, 90)], folder/"again", sum(pictures, []), save), pictures)
    require(not again.missing, f"the vinyls did not come back: {again.missing[:4]}")

    def spoil(raw):
        """The third layer, and the list of the next car."""
        past, row = struct.pack("<I", game.sectors), offers.index(chosen[2][0])
        for at in (game.cars[car]["vinyls"]["lba"]*hub.SECTOR+skins.LIST.size+row*skins.VINYL.size+16,
                   16+hub.MOST["COURSES"]*hub.COURSE.size+(car+1)*hub.CAR.size+5*16):
            raw[at:at+4] = past

    if len(game.cars) > car+1:
        package, pictures = copy(game, folder, spoil), game.picture(car, paint, table["inks"], chosen[:2]+chosen[3:])
        broken = worn(play(game, BOOT+[(0, 90)], folder/"broken", sum(pictures, []), save, package), pictures)
        require(not broken.missing and broken.session["error"] == 2, f"a bad layer spoils the others: {broken.missing[:4]}")
        # The page of the next car has nothing to offer, and its race goes on without any.
        away = game.onward("vinyls", car+1)
        look = tap(RIGHT)+[(0, 45)]+tap(UP, 1+away)+tap(SPACE)+[(0, 20)]+tap(RIGHT, 3)+tap(PAUSE)
        other = play(game, BOOT+OPEN_GARAGE+look+tap(DOWN, away)+tap(SPACE)+start()+[(GAS, 150)], folder/"other", package=package)
        require((other.skin, other.swapped, other.session["mesh_car"], other.state["phase"]) == (0, 0, car+1, RACING) and
                not any(word & skins.NUMBERS for row in other.layers for word in row), f"no race without a list: {other.session}")
    return dict(result, vinyls=[row["name"] for row, _ in chosen])


def labelled(game, folder, seconds, car=0):
    """Stickers in every zone of a car, on a vinyl and another paint. The pictures on the paint and on the windows are the ones that
    stickers.py makes, and the race stays the same. The save file keeps them for each car. A hood of another shape has none, and
    without the pictures of the car it goes with what is on its windows."""
    save, table = folder/"Test.sav", game.read(game.looks["lba"], game.looks["sectors"])
    (offers, _), page, table, rows = game.vinyls(car), Palette(table), looks.unpack(table), game.wardrobe(car)
    pick = 1 if page.cells(1) else 0, 1
    paint, sheet, labels = table["paints"][page.number(*pick)-1], Sheet(offers), Labels(game, car)
    keys = tap(UP, 1+game.onward("paint", car))+tap(SPACE)+page.go(*pick)+tap(SPACE)+tap(PAUSE)+tap(DOWN)+tap(SPACE)+[(0, 20)]
    keys += sheet.pick(offers[len(offers)//2])+tap(PAUSE)+tap(DOWN)+tap(SPACE)+[(0, 20)]
    count = len(labels.offered)
    for i, zone in enumerate(labels.zones):
        # The first and the last place of the smaller ones, from makers all over the list, in white and in black.
        keys += labels.turn(zone)+labels.arrange(i % 2 == 0 and len(labels.zones[zone]) > 1)
        last = labels.zones[zone][labels.layout(zone)]-1
        for spot in sorted({0, last}):
            keys += labels.place(spot)+labels.pick((5*i+3*spot+1) % count, (i+spot) % 2 == 0)
    pictures, panes = game.picture(car, paint, table["inks"], sheet.layers, labels), game.panes(car, labels)
    leave = tap(PAUSE)+tap(DOWN, game.onward("decals", car))+tap(SPACE)
    run = worn(play(game, BOOT+OPEN_GARAGE+keys+[(0, 60)]+leave+start()+[(GAS, 30*seconds+120)], folder/"run",
                    [*game.scenery(0), *sum(pictures, []), *sum(panes, [])], save), pictures, panes)
    result, wanted = on_course(game, run, 0, CIRCUIT), labels.words()
    require(run.stickers[car] == wanted and not any(map(any, run.stickers[:car]+run.stickers[car+1:])) and
            struct.pack(f"<{stickers.WORDS}I", *wanted) in save.read_bytes(), f"not saved: {run.stickers[car]} in place of {wanted}")
    require(run.panes == sum(labels.worn.get((zone, 0), 0) << 8*i for i, zone in enumerate(stickers.ZONES[:2])), f"windows {run.panes:#x}")
    if game.original:
        twin(game, run, game.dedicated(0), folder/"twin", apart=("style",))
    again = worn(play(game, BOOT+[(0, 120)], folder/"again", [*sum(pictures, []), *sum(panes, [])], save), pictures, panes)
    require(not again.missing, f"the stickers did not come back: {again.missing[:4]}")

    hood = shapes.BLOCKS.index("hood")
    if "hood" in labels.zones and len(rows[hood]) > 1:
        kept, plain = save.read_bytes(), Labels(game, car)
        plain.worn, plain.small = {key: value for key, value in labels.worn.items() if key[0] != "hood"}, labels.small-{"hood"}
        pictures = game.picture(car, paint, table["inks"], sheet.layers, plain)
        other = worn(play(game, BOOT+OPEN_BODY+tap(DOWN, hood-1)+step(1)+tap(PAUSE)+[(0, 90)], folder/"hood", sum(pictures, []), save), pictures)
        require(not other.missing and other.stickers[car] == wanted, f"stickers on another hood: {other.missing[:4]}")
        save.write_bytes(kept)

    def spoil(raw):
        """The pictures for the paint of this car, and the ones for all windows."""
        tail = game.cars[car]["vinyls"]["lba"]*hub.SECTOR+skins.LIST.size+skins.VINYL.size*skins.MOST
        for at in range(tail, tail+12, 4):
            if any(raw[at:at+4]):
                raw[at:at+4] = struct.pack("<I", game.sectors)

    pictures = game.picture(car, paint, table["inks"], sheet.layers)
    broken = worn(play(game, BOOT+[(0, 150)], folder/"broken", sum(pictures, []), save, copy(game, folder, spoil)), pictures)
    require(not broken.missing and broken.session["error"] == 2 and broken.stickers[car] == wanted,
            f"bad stickers spoil the vinyl: {broken.missing[:4]}")
    return dict(result, stickers=len(labels.worn), makers=len({value & 127 for value in labels.worn.values()}))


def company(game, folder, seconds):
    """Each visit to the page of a race brings other cars to it. A restart keeps them. If one of them cannot be read,
    the next one in the list takes its place."""
    rivals, traffic = game.riders()
    rows, page = rivals+traffic, BOOT+OPEN_RACE+[(0, 30)]

    def cars(run):
        """The places of the six cars in the list of the disc, once all of them are in memory."""
        require(run.rides == run.next and len({*run.next}) == 6, f"cars {run.rides} in place of {run.next}")
        require(all(0 < n <= len(rivals) for n in run.next[:3]) and all(len(rivals) < n <= len(rows) for n in run.next[3:]),
                f"cars that the disc does not have: {run.next}")
        return [n-1 for n in run.next]

    def memory(picked):
        return [window for place, n in enumerate(picked) for window in game.rider(place, rows[n])]

    first = cars(play(game, page, folder/"page"))
    run = play(game, page+start()+[(GAS, 150)]+tap(RESTART)+[(GAS, 30*seconds+120)], folder/"run", game.scenery(0)+memory(first))
    result = on_course(game, run, 0, CIRCUIT)
    require(cars(run) == first, "a restart brings other cars")
    require(cars(play(game, page+start()+[(GAS, 150)]+LEAVE+[(0, 30)], folder/"again")) != first, "the next race has the same cars")

    def spoil(raw):
        for n in (first[0], first[3]):
            at = game.cast["lba"]*hub.SECTOR+cast.HEAD.size+cast.RIDE.size*n
            raw[at:at+3] = game.sectors.to_bytes(3, "little")

    def behind(n, taken):
        start, count = (0, len(rivals)) if n < len(rivals) else (len(rivals), len(traffic))
        return next(m for m in ((n+i-start) % count+start for i in range(1, count)) if m not in taken)

    others = [behind(n, first) if i in (0, 3) else n for i, n in enumerate(first)]
    run = play(game, page+start()+[(GAS, 150)], folder/"broken", game.scenery(0)+memory(others), package=copy(game, folder, spoil))
    require(run.missing == [] and cars(run) == others and run.state["phase"] == RACING and run.session["error"] == 2,
            f"cars {run.next} in place of {others}, error {run.session['error']}: {run.missing[:4]}")
    return dict(result, cars=first, replaced=[others[0], others[3]])


def car_and_cash(run):
    """The career on the save page."""
    return dict(zip("car level cash earned bought fitted".split(), run.records[CAREER:]),
                won=run.records[CAREER+6:CAREER+10], used=run.records[CAREER+10], races=run.records[CAREER+11],
                wins=run.records[CAREER+12])


def bits(numbers, words=1):
    """Numbers as set bits of 32-bit words."""
    whole = sum(1 << number for number in set(numbers))
    return tuple(whole >> 32*i & 0xffffffff for i in range(words))


def career_page(game, me, level=0, races=0, score=0, off=0xffffffff, name="", issues=(), fresh=(), layers=(0,)*skins.LAYERS,
                labels=(0,)*stickers.WORDS, place=0, options=0):
    """The save page of a career that has come as far as me, a career.Career, maybe without a car yet. score are the player's
    style points, and off has a bit for each movie that is turned off. issues are the numbers of the magazines that the player has,
    and fresh those that are new. layers and labels are the words for the vinyls and the stickers of the car, and place is the
    player's among all of them."""
    page = [0]*RECORDS
    safety, chances = ([number for number, event in sorted(me.events.items()) if test(event)]
                       for test in (lambda event: event["kind"] == story.SAFETY, story.prizes))
    page[0], page[2], page[OPTIONS] = int.from_bytes(saves.MAGIC, "little"), 1, options
    page[CAREER:CAREER+CAREER_WORDS] = (
        me.car and 1+[car["name"] for car in game.cars].index(me.car) or 0, level, me.cash, me.earned,
        *bits(3*part+step-1 for part, step in me.bought), sum(step << 2*part for part, step in enumerate(me.fitted)),
        *bits(me.won, 4), *bits(map(safety.index, me.used)), races, races)
    page[DRESS:SHELL] = [sum(number << shift for (number, _), shift in zip(me.color, (0, 8, 13))),
                         *(bits(number for kind, number in me.looks if kind == which and which and number)[0] for which in range(3))]+[0]*48
    if me.coats:
        levels = [[part[2] for part in row] for row in game.wardrobe(page[CAREER]-1)]
        numbers, steps = zip(*me.coat)
        page[SHELL:SHELL+3] = bodywork.words([me.body, *numbers], [0, *steps])
        page[SHELL+3:SHELL+19] = bits((bodywork.place(levels, 1+kind, number) for kind, number in me.coats if number), bodywork.OWNED)
    more = struct.pack(f"<4s{EXTRAS-1}I", b"NHE1", *[0]*(STYLE-1-len(layers)), *layers, score, *[0]*(TUNED-STUCK-len(labels)),
                       *labels, *[0]*(FILMED-TUNED), off, *[0]*(PRIZES-FILMED-1), *bits(map(chances.index, me.taken)), *bits(me.gained),
                       *struct.unpack("<3I", name.encode("ascii").ljust(12, b"\0")), *bits(issues), *bits(fresh), place)
    return struct.pack(f"<{RECORDS}I", *page)+more


def save_career(game, path, me, **facts):
    """Write a save file for the only player of a career."""
    path.write_bytes(saves.placed(game.manifest["save"], career_page(game, me, **facts)))


def prepare(me, offers):
    """Buy every part, and as many stars as the next event of a career takes. offers are the looks for the car."""
    for part, step in me.missing():
        me.buy(part, step)
    if all(me.lock(number) for number in me.opened()):
        me.groom(offers, min(me.asked.get(number, 0) for number in me.opened()))


def next_win(me, offers):
    """Win the next event of a career, after prepare(). If the event has unique parts, the player keeps the first one that drives the
    car. Those of the body count as if this car had none."""
    prepare(me, offers)
    me.finish(next(number for number in me.opened() if not me.lock(number)), 0, True)
    if me.owes() is not None:
        me.take(next((prize for prize in story.prizes(me.events[me.owes()]) if prize[0] == "part"), None))


def reach(me, offers, wanted):
    """Win events in their order until one that is wanted can start, and buy what they ask for. Returns its number."""
    while me.opened():
        for number in me.opened():
            if wanted(me.events[number]) and not me.lock(number):
                return number
        next_win(me, offers)
    raise ValueError("the career has no such event")


def undress(me):
    """The car as it came, whatever the player bought for its looks."""
    me.body, me.coat, me.color = 0, [(0, 0)]*len(me.coat), [(0, 0)]*len(me.color)
    me.coats.clear()
    me.looks.clear()


def unique_parts(me):
    """The unique parts that drive the car of a career. They come on top of what the shop has fitted."""
    return [part for i, part in enumerate(Levels._fields) if story.bit(("part", i)) in me.gained]


def driven_by(me):
    """The same with the parts from the shop, as a mix."""
    return mixture(me.fitted, unique_parts(me))


def beginner(game, level=0):
    """The player who has won the first event of a career in the car on loan, and still has no other one."""
    me = game.player()
    me.begin(level)
    return me


def new_career(game):
    """The same player behind BUY_CAR."""
    me = beginner(game)
    me.choose(next(car["name"] for car in game.cars if car["name"] in me.offered()))
    return me


def quiet(game, path, off=0xffffffff, told=(), options=0):
    """A save file for a game that nobody has played. off has a bit for each movie that is turned off, and told has other words for
    the statistics."""
    page = bytearray(saves.PAGE)
    if options:
        struct.pack_into("<4s", page, 0, saves.MAGIC)
        for word, value in ((2, 1), (OPTIONS, options)):
            struct.pack_into("<I", page, 4*word, value)
    struct.pack_into("<4s", page, 4*RECORDS, b"NHE1")
    struct.pack_into("<I", page, 4*(RECORDS+FILMED), off)
    struct.pack_into(f"<{len(told)}I", page, 4*(RECORDS+TOLD), *told)
    path.write_bytes(saves.placed(game.manifest["save"], bytes(page)))
    return path


def debut(game, folder, seconds):
    """The player's first car, and the first event on the map."""
    me, save = new_career(game), folder/"Test.sav"
    save_career(game, save, beginner(game), races=1)
    car = [car["name"] for car in game.cars].index(me.car)
    number = me.opened()[0]
    event, mode = me.events[number], story.EVENTS[me.events[number]["mode"]]
    (track, laps), rivals = event["stages"][0], len(event["rivals"])
    course = [row["name"] for row in game.courses].index(str(track))
    run = play(game, BOOT+BUY_CAR+START_EVENT+drive(mode, seconds), folder/"run", game.scenery(course)+game.windows(game.career), save)
    result = on_course(game, run, course, mode, car, mix=0, rivals=rivals)
    require(car_and_cash(run) == dict(car=car+1, level=0, cash=me.cash, earned=me.earned, bought=0, fitted=0, won=(1, 0, 0, 0),
                                      used=0, races=1, wins=1), f"another career on the save page: {car_and_cash(run)}")
    require((run.career["live"], run.career["event"], run.career["state"]) == (1, number, 0), f"another event: {run.career}")
    require(mode in (DRAG, SPRINT) or run.state["laps"] == laps, f"{run.state['laps']} laps in place of {laps}")
    if game.cast["sectors"]:
        # The rivals of the career have cars of their own.
        keys = [row["key"] for row in cast.load(game.original, sha256((game.original/"nsfu.images.json").read_bytes()).hexdigest())["rivals"]]
        wanted = [keys.index(rival["car"])+1 if rival["car"] in keys else None for rival in event["rivals"]]
        require(run.rides == run.next and all(place in (None, ride) for place, ride in zip(wanted, run.rides)),
                f"rivals in the cars {run.rides} in place of {wanted}")
    return dict(result, event=number, cash=me.cash)


def light(game, folder, seconds):
    """The career's shop sells a neon light once, and none that is still locked or costs too much."""
    me, raw = new_career(game), game.read(game.looks["lba"], game.looks["sectors"])
    page, levels = Palette(raw), [row["level"] for row in looks.unpack(raw)["neons"]]
    car = [car["name"] for car in game.cars].index(me.car)

    def on_sale(level):
        return me.free(me.by_look[3*looks.KINDS.index("neon")+level-1])

    while not any(map(on_sale, levels)):
        next_win(me, game.offers(car))
    undress(me)
    first = next(i for i, level in enumerate(levels) if on_sale(level))
    price = me.look_prices[looks.KINDS.index("neon")][levels[first]-1]
    me.cash = 2*price-1  # Enough for one light, but not for two.
    others = [i for i, level in enumerate(levels) if i != first and (not on_sale(level) or level >= levels[first])]
    save_career(game, folder/"Test.sav", me)
    wanted = [first, *others[:1], *[i for i in others if not on_sale(levels[i])][:1], first]
    keys = tap(DOWN, len(me.opened()))+tap(SPACE)+tap(UP, 1+len(game.below()))+tap(SPACE)
    run = play(game, BOOT+OPEN_EVENTS+keys+[press for i in wanted for press in page.go(NEON, i+1)+tap(SPACE)]+tap(PAUSE)+[(0, 30)],
               folder/"run", save=folder/"Test.sav")
    got = car_and_cash(run)["cash"], run.records[DRESS:DRESS+4]
    require(got == (price-1, (page.look((NEON, first+1)), 0, 0, 1 << first+1)), f"another purchase: {got}")
    require(struct.pack(f"<{RECORDS}I", *run.records) in (folder/"Test.sav").read_bytes(), "the save file lacks the light")
    return dict(light=first+1, price=price, tried=len(wanted))


def reserved(game, folder, seconds):
    """The career's shop paints single parts for nothing, but only in colours of a level that its paints have as well."""
    me, table = new_career(game), looks.unpack(game.read(game.looks["lba"], game.looks["sectors"]))
    car, page = [car["name"] for car in game.cars].index(me.car), Palette(game.read(game.looks["lba"], 1))
    number, level = next((i, part[2]) for i, part in enumerate(game.wardrobe(car)[RIM]) if i)
    me.coat[RIM-1] = number, level
    me.coats.add((RIM-1, number))
    free = {level for level in (1, 2, 3) if level == 1 or me.free(me.by_look[level-1]) or (level == 2 and me.free(me.by_look[2]))}
    first, *locked = [next((i+1 for i, row in enumerate(table["rims"]) if (row["level"] in free) == wanted), 0) for wanted in (True, False)]
    save_career(game, folder/"Test.sav", me)
    shown = game.rims(car, number, table["rims"][first-1]["color"])
    keys = tap(DOWN, len(me.opened()))+tap(SPACE)+tap(UP, 1+len(game.below(car)))+page.open()+page.dye(2, first)
    run = worn(play(game, BOOT+OPEN_EVENTS+keys+[press for i in locked if i for press in page.dye(2, i)]+tap(PAUSE)+[(0, 45)], folder/"run",
                    shown[0]+shown[1], folder/"Test.sav"), rims=shown)
    got = car_and_cash(run)["cash"], run.records[DRESS:DRESS+4], run.accents
    require(got == (me.cash, (0,)*4, (*[0]*24, first << 8)) and not run.missing, f"another colour: {got}, {len(run.missing)}")
    return dict(rims=number, colour=first, locked=locked)


def outfit(game, folder, seconds):
    """The career's shop sells a part of the body once, and none that is still locked or costs too much. After a trade
    the other car has a part of the same level, or of the best one below it."""
    me, names = new_career(game), [car["name"] for car in game.cars]
    car = names.index(me.car)
    rows = game.wardrobe(car)
    offers = [(kind, number, part[2]) for kind, row in enumerate(rows) for number, part in enumerate(row) if number]

    def on_sale(kind, level):
        return level < bodywork.SPECIAL and me.free(me.by_coat[3*(kind-1)+level-1])

    # Go on until there is something to buy and another car to have.
    while me.opened() and not (len(me.showroom()) > 1 and any(on_sale(kind, level) and me.coat_prices[kind-1][level-1]
                                                              for kind, _, level in offers)):
        next_win(me, game.offers(car))
    undress(me)
    first = next(row for row in offers if on_sale(row[0], row[2]) and me.coat_prices[row[0]-1][row[2]-1])
    price = me.coat_prices[first[0]-1][first[2]-1]
    me.cash = 2*price-1  # Enough for this part, but not for another one like it.
    dear = [row for row in offers if row != first and on_sale(row[0], row[2]) and me.coat_prices[row[0]-1][row[2]-1] >= price]
    locked = [row for row in offers if not on_sale(row[0], row[2])]
    save_career(game, folder/"Test.sav", me)
    # From the row of the first part of the shop to the page. At the end, take the part off again and put it back on.
    below = len(game.below(car))
    shop = OPEN_EVENTS+tap(DOWN, len(me.opened()))+tap(SPACE)+tap(UP, 2+below)+tap(SPACE)
    keys, here, shown, worn = [], 1, 0, [0]*len(rows)
    for kind, number, _ in [first, *dear[:1], *locked[:1], (first[0], 0, 0), first]:
        if kind != here:
            shown = worn[kind]  # The page forgets what was only on show.
        keys += tap(DOWN, (kind-here) % len(rows))+step(number-shown)+[(0, 10)]+tap(SPACE)+[(0, 4)]
        here, shown = kind, number
        if kind == first[0] and number in (0, first[1]):
            worn[kind] = number
    run = play(game, BOOT+shop+keys+tap(PAUSE)+[(0, 45)], folder/"run", save=folder/"Test.sav")
    place = bodywork.place([[part[2] for part in row] for row in rows], *first[:2])
    owned = [1 << place % 32 if word == place//32 else 0 for word in range(bodywork.OWNED)]
    got = car_and_cash(run)["cash"], kept_coat(run.records, SHELL), list(run.records[SHELL+3:SHELL+19])
    require(got == (price-1, worn, owned), f"another purchase: {got}")
    require(run.blocks == [row[number][0] for row, number in zip(rows, worn)], f"the car wears {run.blocks}")
    page = struct.pack(f"<{RECORDS}I", *run.records)
    require(page in (folder/"Test.sav").read_bytes(), "the save file lacks the part")
    result = dict(kind=shapes.BLOCKS[first[0]], number=first[1], price=price, tried=3+len(dear[:1]+locked[:1]))
    others = [name for name in names[car+1:]+names[:car] if name in me.showroom()]
    if others:
        there = names.index(others[0])
        me.cash = price+max(0, me.worth[others[0]]-me.worth[me.car])
        save_career(game, folder/"Trade.sav", me)
        buy = tap(DOWN, first[0]-1)+step(first[1])+[(0, 10)]+tap(SPACE)+tap(PAUSE)
        # The row with the car is the first one, right behind the last one.
        run = play(game, BOOT+shop+buy+tap(DOWN, 1+below)+tap(RIGHT)+[(0, 45)]+tap(SPACE)+[(0, 60)], folder/"trade",
                   save=folder/"Trade.sav")
        rows = game.wardrobe(there)
        levels = [part[2] for part in rows[first[0]]]
        best = max(level for level in levels if level <= first[2])
        worn = [levels.index(best) if kind == first[0] else 0 for kind in range(len(rows))]
        got = car_and_cash(run)
        require((got["car"], got["cash"]) == (there+1, 0) and kept_coat(run.records, SHELL) == worn and
                run.blocks == [row[number][0] for row, number in zip(rows, worn)],
                f"after the trade {got} with {kept_coat(run.records, SHELL)} in place of {worn}")
        result.update(traded=names[there], level=best)
    return result


FIRST_PRICE, FIRST_PURSE = 1000, 1500


def retold(game, folder, mode, stages, purse, stars=0, prizes=()):
    """A copy of the package whose disc tells a career with one event, and a save file with the first car and all parts.
    The car has so many stars, or as many as its looks can bring. The event can have prizes. The third result is the career.Career.

    The car is the one of the recorded drives, and the rivals are those of a quick race in Club. The event in the car on loan
    is the same one. Its purse pays for the first car, and for no other. No camera watches a jump: behind its slow motion the
    recorded keys would come too early.
    """
    cars, courses = [car["name"] for car in game.cars], [row["name"] for row in game.courses]
    event = dict(id=1, kind=int(len(stages) > 1), mode=mode, title="A TEST", text="It pays, or it does not.", needs=[], any=False,
                 stages=stages, rivals=[dict(name=name, skill=[0]*3) for name in ("ONE", "TWO", "THREE")], traffic=3, band=1.,
                 limit=[0.]*3, purse=[purse]*3, factor=[1/256]*3, rewards=[])
    told = dict(events=[dict(event, id=0, kind=0, stages=stages[:1], purse=[FIRST_PURSE]*3), dict(event, prizes=list(prizes))], final=1,
                cars=dict.fromkeys(cars, 2*FIRST_PRICE) | {cars[0]: FIRST_PRICE}, prices=[[100]*3]*9, looks=[[0]*3]*3)
    # The recorded drive wins in the car that it was made with, so that one is on loan here, in the looks of the real one.
    table, briefings = story.pack(told, courses, cars, lent=dict(vars(Loan(game)), car=cars[0]))

    def change(raw):
        for load, new in ((game.career, table), (game.briefings, briefings)):
            raw[load["lba"]*hub.SECTOR:load["lba"]*hub.SECTOR+len(new)] = new

    style = game.points()
    me = story.Career(told, (), *(style[name] for name in ("worth", "stars") if style))
    me.car, me.cash, me.earned, me.won = cars[0], 50, 50, {0}
    me.bought = {(part, step) for part in range(9) for step in (1, 2, 3)}
    me.fitted[Levels._fields.index("nitrous")] = 1
    if stars:
        me.groom(game.offers(0), stars)
    save_career(game, folder/"Test.sav", me, options=UNWATCHED)
    return copy(game, folder, change), folder/"Test.sav", me


def onward(game):
    """The keys that leave the results of a race. With style points, the first one shows their page and the second one fills it."""
    return tap(SPACE, 3 if game.style["sectors"] else 1)


def one_time(run, name):
    """The records hold a time for this course and for no other. In seconds."""
    # The order of record_index in src/profile.h.
    names = [first+i for first in (1001, 2001, 1102, 2102) for i in range(8)]
    times = dict(zip(names, run.records[6:14]+run.records[30:54]))
    time = times.pop(int(name))
    require(time and not any(times.values()), f"wrong records {run.records}")
    return round(time/60, 2)


def one_record(game, run, course, kind, save):
    """The save file holds a time for this course and for no other, and the statistics know about one race of this kind."""
    magic, _, _, wins, finishes = run.records[:5]
    best, metres = one_time(run, game.courses[course]["name"]), game.courses[course]["metres"]
    require(magic == 0x0142484e and finishes+wins <= 2, f"wrong records {run.records}")
    told = [(0, 0, 0)]*4
    told[kind] = 1, wins, run.points
    require(run.told[:5] == (*told, 0) and metres <= run.told[5] < metres+20, f"wrong statistics {run.told}, {run.points} points")
    for words in (run.records, [word for row in run.told[:4] for word in row]+[*run.told[4:]]):
        require(struct.pack(f"<{len(words)}I", *words) in save.read_bytes(), "the record is not in the save file")
    require(run.drive["save_commits"] >= 1, "nothing was saved")
    return dict(best_s=best, finishes=finishes, wins=wins, points=run.points)


def driven(game, name):
    """The course that a recorded drive of the v19 package belongs to."""
    number = machine.read(game.original/DRIVES)[name]["course"]
    return next(i for i, row in enumerate(game.courses) if row["name"] == number)


def race(game, folder, name, choices, last, then=()):
    """Choose a race, replay a recorded drive to its finish line and go on with more steps to the last course. No camera watches a
    jump, as in retold()."""
    seconds, steps = machine.read(game.original/DRIVES)[name]["seconds"], BOOT+OPEN_RACE+start(**choices)
    save = quiet(game, folder/"Test.sav", off=0, options=UNWATCHED)
    kept = save.read_bytes()
    began = play(game, steps+[(0, 45)], folder/"start", save=save).stamps[0]-LEAD
    save.write_bytes(kept)
    done, (more, frames) = began+1e6*seconds, schedule(then)
    keys = [*schedule(steps)[0], *recorded(game.original/f"{name}.json", began, seconds),
            *((done+us-FIRST, value) for us, value in more)]
    (folder/"run").mkdir()
    run = Run(game.root, "nsfu.images.json", keys, done+frames*1e5/3, folder/"run", game.scenery(last), save)
    require(run.session["late"] == run.state["late"] == 0, "a frame came late")
    return run


def replayed(game, folder, package, save, path, seconds, then, way=OPEN_EVENTS+START_EVENT, peek=()):
    """The one event of a retold career with a recorded drive, and more steps after it."""
    steps, kept = BOOT+way, save.read_bytes()
    began = play(game, steps+[(0, 45)], folder/"start", package=package, save=save).stamps[0]-LEAD
    save.write_bytes(kept)
    done, (more, frames) = began+1e6*seconds, schedule(then)
    keys = [*schedule(steps)[0], *recorded(path, began, seconds), *((done+us-FIRST, value) for us, value in more)]
    (folder/"run").mkdir()
    run = Run(package, "nsfu.images.json", keys, done+frames*1e5/3, folder/"run", save=save, peek=peek)
    require(run.session["late"] == run.state["late"] == 0, "a frame came late")
    return run


class Loan:
    """The car on loan for the first event, in the words that the disc has for it. They are those of a save."""
    def __init__(self, game):
        raw = game.read(game.career["lba"], game.career["sectors"])
        car, self.look, *words, self.accent = story.LOAN.unpack_from(raw, story.HEAD.size+story.SLOTS*story.EVENT.size)
        self.car, self.coat, self.layers, self.stickers = car-1, tuple(words[:3]), tuple(words[3:7]), tuple(words[7:])

    def blocks(self, game):
        """The first sector of each part of its body."""
        return game.shown(self.car, kept_coat(self.coat, 0)) if game.cars[self.car]["shapes"]["sectors"] else [0]*len(shapes.BLOCKS)

    def rims(self, game):
        """The picture of its rims as Game.rims() has it. Its brakes are the ones that the car was built with."""
        number, colour = kept_coat(self.coat, 0)[RIM], self.accent >> 8 & 255
        if not game.cars[self.car]["shapes"]["sectors"]:
            return (), ()
        table = looks.unpack(game.read(game.looks["lba"], game.looks["sectors"])) if game.looks["sectors"] else {}
        return game.rims(self.car, number, table["rims"][colour-1]["color"] if number and colour else None)

    def pictures(self, game):
        """Its paint with the vinyls and the stickers on it, and its windows, as Game.picture() and Game.panes() have them."""
        if not (game.looks["sectors"] and self.look & 255 and (any(self.layers) or any(self.stickers))):
            return None
        table, raw = looks.unpack(game.read(game.looks["lba"], game.looks["sectors"])), struct.pack(f"<{stickers.WORDS}I", *self.stickers)
        offers, labels = {row["number"]: row for row in game.vinyls(self.car)[0]}, Labels(game, self.car)
        layers = [(offers.get(word & skins.NUMBERS), [word >> shift & 127 for shift in (10, 17, 24)]) for word in self.layers]
        starts = [*stickers.SLOTS.values(), stickers.SMALL]
        labels.worn = {(zone, at-first): raw[at] for zone, first, end in zip(stickers.ZONES, starts, starts[1:])
                       # There are no stickers on a hood of another shape.
                       if zone != "hood" or not kept_coat(self.coat, 0)[shapes.BLOCKS.index("hood")] for at in range(first, end) if raw[at]}
        labels.small = {zone for i, zone in enumerate(stickers.ZONES[4:]) if raw[stickers.SMALL] >> i & 1}
        paint, body = table["paints"][(self.look & 255)-1], kept_coat(self.coat, 0)[0]
        return (game.picture(self.car, paint, table["inks"], layers, labels if game.brands["sectors"] else None, body),
                game.panes(self.car, labels, body) if game.brands["sectors"] else ((), ()))

    def worn(self, game, run):
        """The player's car of this run is the one on loan."""
        own = run.records[DRESS], run.accents[-1], run.layers[-1], run.stickers[-1], kept_coat(run.records, SHELL)
        require(own == (self.look, self.accent, self.layers, self.stickers, kept_coat(self.coat, 0)), f"the car on loan has other looks: {own}")
        require((run.session["car"], run.session["mesh_car"]) == (self.car, self.car) and run.blocks == self.blocks(game),
                f"another car than the one on loan: {run.session}, {run.blocks}")


NOTHING = dict(car=0, cash=0, earned=0, bought=0, fitted=0, won=(0, 0, 0, 0), used=0, races=0, wins=0)  # Of a new career.


def lent(game, folder, seconds):
    """The first event of a career. The game lends the player a car for it, with all that the disc has for that one, whatever
    stands in the garage of the quick races. Who gives up can race it again, and the quick races keep their own car. So they do
    when a career that is under way starts over."""
    loan, save, event = Loan(game), folder/"Test.sav", game.player().events[0]
    mode, (track, laps), rivals = story.EVENTS[event["mode"]], event["stages"][0], len(event["rivals"])
    course = [row["name"] for row in game.courses].index(str(track))
    other = next(i for i in (*range(1, len(game.cars)), 0) if i != loan.car)
    (pictures, panes), rims = loan.pictures(game) or ((), ((), ())), loan.rims(game)  # More than one run has views for.
    quiet(game, save)
    run = play(game, BOOT+OPEN_GARAGE+step(other)+tap(PAUSE)+tap(UP, 2)+START_FIRST+drive(mode, seconds), folder/"run",
               [*game.scenery(course), *(window for row in (*pictures, *panes) for window in row)], save)
    worn(run, pictures, panes)
    result = on_course(game, run, course, mode, loan.car, mix=0, rivals=rivals)
    loan.worn(game, run)
    require(car_and_cash(run) == dict(NOTHING, level=1), f"another career on the save page: {car_and_cash(run)}")
    require((run.career["live"], run.career["event"], run.career["state"]) == (1, 0, 0), f"another event: {run.career}")
    require(mode in (DRAG, SPRINT) or run.state["laps"] == laps, f"{run.state['laps']} laps in place of {laps}")

    def back(run, level):
        """In the main menu, with the car of the quick races."""
        parts = [row[0][0] for row in game.wardrobe(other)] if game.cars[other]["shapes"]["sectors"] else [0]*len(shapes.BLOCKS)
        require((run.state["phase"], run.career["live"], run.session["car"], run.session["mesh_car"], run.records[CHOICE]) ==
                (0, 0, other, other, other+1) and run.blocks == parts, f"not the car of the quick races: {run.session}, {run.records[CHOICE]}")
        require(car_and_cash(run) == dict(NOTHING, level=level), f"no new career: {car_and_cash(run)}")

    give_up = START_FIRST+[(0, 110)]+QUIT+[(0, 30)]
    run = play(game, BOOT+give_up+tap(SPACE)+[(0, 10)]+drive(mode, seconds), folder/"again", [*rims[0], *rims[1]], save)
    worn(run, rims=rims)
    on_course(game, run, course, mode, loan.car, mix=0, rivals=rivals)
    loan.worn(game, run)
    back(play(game, BOOT+give_up+tap(PAUSE)+[(0, 60)], folder/"back", save=save), 1)
    me = new_career(game)
    save_career(game, save, me, level=2, races=1)
    over = tap(UP)+tap(SPACE, 2)+[(0, 30)]  # The last row.
    back(play(game, BOOT+OPEN_GARAGE+step(other)+tap(PAUSE)+tap(UP, 2)+OPEN_EVENTS+over+tap(PAUSE)+[(0, 60)], folder/"over", save=save), 2)
    return dict(result, car=game.cars[loan.car]["name"])


def paid(game, folder, seconds):
    """The first event is won, in the car on loan, and may have a movie for that. Its purse is there, and that car is gone with all
    that it wore. The player picks a car, now or behind the next start of the game. Only the ones that the purse pays for are on
    offer."""
    package, save, _ = retold(game, folder, "drift", [[1302, 1]], 700)
    films, _, _, scenes = game.films() if game.movies["sectors"] else ((), 0, (), {})
    number = scenes.get(0, (0, 0, 0))[1]
    quiet(game, save, ~(1 << number >> 1) & 0xffffffff)
    run = replayed(game, folder, package, save, game.original/"drift-track.json", line.TRACK_S,
                   [(GAS, 450), (0, 10), *onward(game), (0, 60)], START_FIRST, CINEMA+MUSIC if number else ())
    won = dict(NOTHING, level=1, cash=FIRST_PURSE, earned=FIRST_PURSE, won=(1, 0, 0, 0), races=1, wins=1)
    require(car_and_cash(run) == won and run.career["state"] == RUN_WON and run.career["paid"] == FIRST_PURSE,
            f"the win pays {car_and_cash(run)}, {run.career}")
    if number:
        Film(run).plays(game, films[number-1])
    # The first press goes to the next car. There is none, for all others cost more.
    again = play(game, BOOT+OPEN_EVENTS+[(0, 30)]+tap(RIGHT)+tap(DOWN)+tap(SPACE)+[(0, 45)], folder/"again", save=save, package=package)
    require(car_and_cash(again) == dict(won, car=1, cash=FIRST_PURSE-FIRST_PRICE), f"the first car: {car_and_cash(again)}")
    for name, state in (("the choice", run), ("the career", again)):
        own = state.records[DRESS], state.accents[-1], *state.layers[-1], *state.stickers[-1], *kept_coat(state.records, SHELL)
        require(not any(own), f"{name} begins with the looks of the car on loan: {own}")
    require(again.session["mesh_car"] == 0 and
            again.blocks == ([row[0][0] for row in game.wardrobe(0)] if game.cars[0]["shapes"]["sectors"] else [0]*len(shapes.BLOCKS)),
            f"another car: {again.session}, {again.blocks}")
    return dict(paid=run.career["paid"], cash=FIRST_PURSE-FIRST_PRICE, movie=number and films[number-1]["title"])


def prize(game, folder, seconds):
    """An event with a certain winner: the recorded slides on the drift track against rivals who score next to nothing. Behind the
    results, the winner picks one of two unique parts."""
    package, save, _ = retold(game, folder, "drift", [[1302, 1]], 700, prizes=[["part", 2], ["part", 6]])
    run = replayed(game, folder, package, save, game.original/"drift-track.json", line.TRACK_S,
                   [(GAS, 450), (0, 10), *onward(game), (0, 20), *tap(DOWN), *tap(SPACE), (0, 20)])  # A long lap takes more than the recording.
    got = car_and_cash(run)
    require((got["cash"], got["earned"], got["won"][0], got["races"], got["wins"]) == (750, 750, 3, 1, 1), f"the win pays {got}")
    require(run.career["state"] == RUN_WON and run.career["paid"] == 700 and run.career["places"][3] == 1, f"no win: {run.career}")
    require(run.prizes == (1, 1 << story.bit(("part", 6))), f"another prize: {run.prizes}")
    again = play(game, BOOT+[(0, 45)], folder/"again", save=save, package=package)
    require((car_and_cash(again), again.prizes) == (got, run.prizes), f"the save file lost the prize: {car_and_cash(again)}, {again.prizes}")
    return dict(cash=got["cash"], paid=run.career["paid"])


def defeat(game, folder, seconds):
    """A blown engine on the strip pays nothing, and the event can be raced again."""
    course = game.forward(DRAG)[0]
    package, save, _ = retold(game, folder, "drag", [[int(game.courses[course]["name"]), 1]], 700)
    run = play(game, BOOT+OPEN_EVENTS+START_EVENT+[(GAS, 330), (0, 10), *tap(RESTART), *drive(DRAG, seconds)], folder/"run",
               game.scenery(course), package=package, save=save)
    got = car_and_cash(run)
    result = on_course(game, run, course, DRAG, mix=got["fitted"])
    require((got["cash"], got["won"][0], got["races"], got["wins"]) == (50, 1, 1, 0), f"a defeat pays {got}")
    return dict(result, cash=got["cash"])


def cup(game, folder, seconds):
    """Two circuits: the recorded lap, its points, and the start of the second stage."""
    course, other = driven(game, "lap"), 0
    names = [int(row["name"]) for row in game.courses]
    package, save, _ = retold(game, folder, "circuit", [[names[course], 1], [names[other], 2]], 700)
    run = replayed(game, folder, package, save, game.original/"lap.json", machine.read(game.original/DRIVES)["lap"]["seconds"],
                   [(0, 10), *onward(game), (GAS, 200)])
    result, got = on_course(game, run, other, CIRCUIT, mix=1 << 8), run.career
    require((got["stage"], got["state"], run.state["laps"]) == (1, 0, 2), f"not in the second stage: {got}")
    require(sorted(got["places"]) == [1, 2, 3, 4] and got["points"] == [10-2*place for place in got["places"]],
            f"wrong points: {got}")
    return dict(result, first_place=got["places"][3], points=got["points"][3])


def scored(game, folder, seconds):
    """The recorded sprint pays style points, and with stars it pays as many times more. The save file keeps them.
    The race is the same for both cars."""
    stages, runs = [[int(game.courses[driven(game, "sprint")]["name"]), 1]], []
    for name, wanted in (("plain", 0), ("starry", 5)):
        place = folder/name
        place.mkdir()
        package, save, me = retold(game, place, "sprint", stages, 700, wanted)
        run = replayed(game, place, package, save, game.original/"sprint.json", machine.read(game.original/DRIVES)["sprint"]["seconds"],
                       [(0, 10)])
        kept = play(game, BOOT+[(0, 30)], place/"again", save=save, package=package)
        require(run.state["phase"] in RESULTS and 0 < run.points == kept.points, f"{run.points} points, and {kept.points} in the save file")
        runs.append((run, me.stars()[0]))
    (plain, _), (starry, stars) = runs
    same = [(run.state[key], run.event[13]) for run in (plain, starry) for key in ("elapsed", "distance", "lateral", "hits", "place")]
    require(same[:5] == same[5:], f"the stars change the race: {same}")
    require(stars > 1 and starry.points == stars*plain.points, f"{starry.points} points with {stars} stars in place of {plain.points}")
    return dict(points=plain.points, stars=stars, worst_us=max(max(plain.costs), max(starry.costs)))


def gifts(game, event, car, owned=()):
    """The rows of the page with the prizes of an event: each prize, and the number of the part if it is one of the body. The page
    leaves out those that the player owns."""
    found = []
    for kind, which in sorted({tuple(prize) for prize in story.prizes(event)}, key=story.bit):
        row = [part[2] for part in game.wardrobe(car)[which]] if kind == "body" else [story.PRIZE]
        found += [((kind, which), number) for number, level in enumerate(row) if level == story.PRIZE and (which-1, number) not in owned]
    return found


def owing(game, kinds=("part", "body")):
    """A career in which the first event with each of these kinds of prizes owes the player one that is right for the car. Returns the
    player and the place of the car on the disc."""
    me = new_career(game)
    car, owed = [car["name"] for car in game.cars].index(me.car), set()
    for wanted in kinds:
        while not (found := [number for number in me.won if any(prize[0] == wanted for prize, _ in gifts(game, me.events[number], car))]):
            next_win(me, game.offers(car))
        owed.add(min(found))
    undress(me)
    me.taken, me.gained = {number for number in me.won if story.prizes(me.events[number])}-owed, set()
    return me, car


def gifted(game, folder, seconds):
    """Whoever has won unique parts picks one of them before the map comes, also with a save from before there were any. The car wears
    the one under the cursor. The first choice drives it from then on, and the second one is on its body. Who has a car without any of
    the parts gets the ones of the next car."""
    (me, car), save, wardrobe = owing(game), folder/"Test.sav", game.wardrobe
    first, wearing = deepcopy(me), lambda: [me.body, *(number for number, _ in me.coat)]
    chances = [number for number, event in sorted(me.events.items()) if story.prizes(event)]

    def kept(run, name):
        """The save has what the player has."""
        words = *bits(map(chances.index, me.taken)), *bits(me.gained)
        require((run.prizes, list(kept_coat(run.records, SHELL)), run.session["error"]) == (words, wearing(), 0),
                f"{name}: the prizes {run.prizes} and the parts {kept_coat(run.records, SHELL)} in place of {words} and {wearing()}")
        require(struct.pack("<2I", *run.prizes) in save.read_bytes(), f"{name}: the prizes are not in the save file")

    def shown(run, name, prize, number):
        """The car on display has this part."""
        (kind, which), coat, drives = prize, wearing(), car+1 << MIXED | driven_by(me)
        if kind == "body":
            coat[which] = number
            coat[0] *= not 0 < which < 4  # A bumper or the skirts would lie under a wide body.
        elif kind == "part":
            drives |= mixture((), [Levels._fields[which]])
        require(run.blocks == game.shown(car, coat) and run.session["fitted"] == drives,
                f"{name}: the car shows {run.blocks} and drives {run.session['fitted']:#x} in place of {prize} {number}, {drives:#x}")

    save_career(game, save, me)
    steps, names = BOOT+OPEN_EVENTS, []
    for turn in ("first", "second"):
        rows = gifts(game, me.events[me.owes()], car, me.coats)
        prize, number = rows[min(1, len(rows)-1)]
        there = tap(DOWN, min(1, len(rows)-1))
        run = play(game, steps+tap(PAUSE)+[(0, 10)]+OPEN_EVENTS+there+[(0, 60)], folder/turn, save=save)  # Leave the page, and come back to it.
        kept(run, turn)
        shown(run, turn, prize, number)
        me.take(prize, number)
        names.append((*prize, number))
        run = play(game, steps+there+[(0, 10)]+tap(SPACE)+[(0, 60)], folder/f"{turn}-taken", save=save)
        kept(run, f"{turn} taken")
        if me.owes() is not None:
            shown(run, f"{turn} taken", *gifts(game, me.events[me.owes()], car, me.coats)[0])
    number = next(number for number in me.opened() if not me.lock(number))
    event, mode = me.events[number], story.EVENTS[me.events[number]["mode"]]
    course, load = [row["name"] for row in game.courses].index(str(event["stages"][0][0])), game.cars[car]["mixes"]
    tune = parts.fit(game.read(load["lba"], load["sectors"]), Levels(*me.fitted), unique_parts(me))
    run = play(game, steps+tap(DOWN, me.opened().index(number))+START_EVENT+drive(mode, seconds), folder/"run",
               [*game.scenery(course), (g.DRAM, g.TUNE, tune)], save)
    result = on_course(game, run, course, mode, car, mix=driven_by(me), rivals=len(event["rivals"]))
    require(run.blocks == game.shown(car, wearing()), f"another body in the race: {run.blocks}")

    # Now the first of these events has a part that no list of this car has.
    me, number = first, first.owes()
    none = next((kind for kind, row in enumerate(wardrobe(car)) if all(part[2] != story.PRIZE for part in row)), None)
    if none is not None:
        codes = bytes(128+story.bit(prize) for prize in story.prizes(me.events[number]))
        at = game.career["lba"]*hub.SECTOR+story.HEAD.size+number*story.EVENT.size

        def change(disc):
            row = bytes(disc[at:at+story.EVENT.size])
            require(row.count(codes) == 1, "the disc has other prizes")
            disc[at:at+len(row)] = row.replace(codes, bytes([128+none]).ljust(len(codes), b"\xff"))

        me.events[number] = dict(me.events[number], prizes=[["body", none]])
        save_career(game, save, me)
        me.take()
        run = play(game, steps+[(0, 20)]+tap(SPACE)+[(0, 60)], folder/"none", save=save, package=copy(game, folder, change))
        kept(run, "none")
        shown(run, "none", *gifts(game, me.events[me.owes()], car)[0])

    # The next car gets the first unique part of each kind that the player has gained. It wears none, for the old one did not either.
    me.taken, me.gained, me.cash = set(chances) & me.won, {story.bit(("body", kind)) for kind in range(bodywork.KINDS)}, 900_000
    save_career(game, save, me)
    run = play(game, steps+tap(DOWN, len(me.opened()))+tap(SPACE)+tap(UP)+tap(RIGHT)+[(0, 60)]+tap(SPACE)+[(0, 40)], folder/"trade", save=save)
    new = run.records[CAREER]-1
    levels = [[part[2] for part in row] for row in wardrobe(new)]
    wanted = bits((bodywork.place(levels, kind, row.index(story.PRIZE)) for kind, row in enumerate(levels) if story.PRIZE in row), bodywork.OWNED)
    require(game.cars[new]["name"] in me.showroom() and new != car and run.records[SHELL+3:SHELL+19] == wanted,
            f"the car {new} came with {run.records[SHELL+3:SHELL+19]} in place of {wanted}")
    require(not any(kept_coat(run.records, SHELL)), f"it wears {kept_coat(run.records, SHELL)}")
    return dict(result, prizes=names, none=none, next=game.cars[new]["name"])


def unlocked(game, folder, seconds):
    """In the career, a vinyl waits for its style points. One point less is not enough. The unique ones are the prize of an event."""
    me = new_career(game)
    car = [car["name"] for car in game.cars].index(me.car)
    prizes, (offers, _) = [need for need, _ in game.points()["prizes"]], game.vinyls(car)
    hidden = [skins.GROUPS.index(name) for name in ("UNIQUE", "MAKERS")]  # The page has these only once they are unlocked.
    vinyl = next(row for row in offers if 0 < row["unlock"] <= len(prizes) and row["group"] not in hidden)
    need, tried = prizes[vinyl["unlock"]-1], []
    for name, score in (("less", need-1), ("enough", need)):
        save_career(game, folder/f"{name}.sav", me, score=score)
        sheet = Sheet([row for row in offers if row["group"] not in hidden or not row["unlock"] or
                       (row["unlock"] <= len(prizes) and prizes[row["unlock"]-1] <= score)])
        shop = tap(DOWN, len(me.opened()))+tap(SPACE)+tap(UP, 1+game.onward("vinyls", car))+tap(SPACE)+[(0, 20)]
        run = play(game, BOOT+OPEN_EVENTS+shop+sheet.pick(vinyl)+[(0, 10)]+tap(PAUSE)+[(0, 40)], folder/name, save=folder/f"{name}.sav")
        tried.append(run.layers[-1][0] & skins.NUMBERS)
        require(run.points == score and not run.session["error"], f"{run.points} points in place of {score}")
    require(tried == [0, vinyl["number"]], f"the car got the vinyls {tried} in place of none and {vinyl['number']}")
    unique = next((row for row in offers if row["unlock"] == 254), None)
    if unique:
        me.gained.add(story.bit(("vinyls", 0)))
        save_career(game, folder/"unique.sav", me)
        sheet = Sheet([row for row in offers if row["group"] not in hidden or row["unlock"] in (0, 254)])
        run = play(game, BOOT+OPEN_EVENTS+shop+sheet.pick(unique)+[(0, 10)]+tap(PAUSE)+[(0, 40)], folder/"unique", save=folder/"unique.sav")
        require(run.layers[-1][0] & skins.NUMBERS == unique["number"] and not run.session["error"], f"no unique vinyl: {run.layers[-1]}")
    return dict(vinyl=vinyl["name"].rstrip(b"\0").decode(), points=need, unique=unique and unique["name"].rstrip(b"\0").decode())


def sealed(game, folder, seconds):
    """In the career the windows take stickers from the start. Two events unlock the sides of the car, and its hood. The page
    leaves out the makers that a career does not have yet."""
    me = new_career(game)
    car = [car["name"] for car in game.cars].index(me.car)
    offered = [i for i, maker in enumerate(game.makers()) if maker["offered"] or maker["cars"] >> car & 1]
    tried = []
    for name in ("before", "sides", "hood"):
        if name != "before":
            while not me.free(me.by_zone[name == "hood"]):
                next_win(me, game.offers(car))
        undress(me)
        save_career(game, folder/f"{name}.sav", me)
        labels = Labels(game, car, offered)
        keys = tap(DOWN, len(me.opened()))+tap(SPACE)+tap(UP, 1+game.onward("decals", car))+tap(SPACE)+[(0, 20)]
        for zone in labels.zones:
            keys += labels.turn(zone)+labels.pick(offered[-1], True)
            locked = zone in stickers.LAYOUTS and not me.free(me.by_zone[zone == "hood"])
            if locked:
                del labels.worn[zone, 0]
        run = play(game, BOOT+OPEN_EVENTS+keys+[(0, 10)]+tap(PAUSE)+[(0, 60)], folder/name, save=folder/f"{name}.sav")
        require(run.stickers[-1] == labels.words() and not any(map(any, run.stickers[:-1])) and not run.session["error"],
                f"{name}: the car has {run.stickers[-1]} in place of {labels.words()}")
        tried.append(len(labels.worn))
    return dict(makers=len(offered), of=len(game.makers()), stickers=tried)


def presentable(game, folder, seconds):
    """An event that asks for stars does not start until the car has them."""
    me = new_career(game)
    car = [car["name"] for car in game.cars].index(me.car)
    while not any(me.lock(number) == "stars" for number in me.opened()):
        next_win(me, game.offers(car))
    number = next(number for number in me.opened() if me.lock(number) == "stars")
    me.cash = 900_000  # Not much less than the save page may hold.
    for part, step in me.missing():
        me.buy(part, step)
    event, mode = me.events[number], story.EVENTS[me.events[number]["mode"]]
    course = [row["name"] for row in game.courses].index(str(event["stages"][0][0]))
    keys = BOOT+OPEN_EVENTS+tap(DOWN, me.opened().index(number))+START_EVENT
    save_career(game, folder/"Test.sav", me)
    run = play(game, keys+[(0, 60)], folder/"plain", save=folder/"Test.sav")
    require((run.state["phase"], run.session["boots"], run.career["event"]) == (0, 0, number), f"it started without stars: {run.career}")
    me.groom(game.offers(car), me.asked[number])
    require(me.lock(number) is None, f"this car cannot get {me.asked[number]} stars")
    save_career(game, folder/"Test.sav", me)
    run = play(game, keys+drive(mode, seconds), folder/"run", game.scenery(course), folder/"Test.sav")
    result = on_course(game, run, course, mode, car, mix=driven_by(me), rivals=len(event["rivals"]))
    return dict(result, event=number, stars=me.asked[number])


def named(game, folder, seconds):
    """The player types a name of at most eight letters. The key with the arrow takes the last one off, and nobody keeps a space at
    the end. The save file has the name, and the options show it."""
    save = folder/"Test.sav"
    row = Writing(game, (280-broad("NOVA 7-Z"), 122+22*8, "NOVA 7-Z "))
    run = play(game, BOOT+OPEN_PLAYERS+tap(SPACE)+typed("NOVXX<<A 7-ZED")+tap(PAUSE)+[(0, 4)], folder/"run", save=save, peek=row.peek)
    require(run.name == "NOVA 7-Z" and run.name.encode("ascii") in save.read_bytes(), f"another name: {run.name!r}")
    row.check(run)
    again = play(game, BOOT+OPEN_PLAYERS+tap(RIGHT)+tap(SPACE)+typed("<<<", False)+tap(PAUSE)+[(0, 30)], folder/"again", save=save)
    require(again.name == "NOVA" and b"NOVA\0\0" in save.read_bytes(), f"another name: {again.name!r}")
    return dict(names=[run.name, again.name])


def several(game, folder, seconds):
    """A second player starts without anything, and the first one finds everything again. While a game loads, the name of its player
    is there. With more than one, the game begins with the question who is here. Nobody gets a name that another one has. A player
    who is deleted leaves the save file."""
    def pages():
        """The words of each place in the save file, and behind them those of the one who plays. The menu notes its car in two of them
        and the turn of the songs in another one."""
        data, noted = saves.unpack(save.read_bytes())[1], (CHOICE, CHOICE+1, RECORDS+TUNED+3)
        rows = [struct.unpack_from(f"<{RECORDS+EXTRAS}I", data, at) for at in range(0, len(data), saves.PAGE)]
        return [[word for i, word in enumerate(row) if i not in noted] for row in rows]

    def look(name, steps, *lines, **choice):
        sheet = Writing(game, *lines)
        run = play(game, BOOT+steps+[(0, 45)], folder/name, save=save, peek=sheet.peek, **choice)
        sheet.check(run)
        return run

    def rows(*names):
        return (44, 36, "PLAYERS", 2), *((46, 122+22*i, name) for i, name in enumerate(names))

    save, main = folder/"Test.sav", (44, 36, "NSFU-BH", 2)
    me = beginner(game) if game.career["sectors"] else None
    if me:
        save_career(game, save, me, level=2, races=3, score=777, name="NOVA")
    else:
        quiet(game, save)
        look("name", OPEN_PLAYERS+tap(SPACE)+typed("NOVA"))
    play(game, BOOT+OPEN_GARAGE+fit(1, 0)+[(0, 30)], folder/"garage", save=save)
    first, kept, new = pages()[-1], save.read_bytes(), OPEN_PLAYERS+tap(DOWN)+tap(SPACE)+typed("KIM")
    sheet = Writing(game, (36, 363, "LOADING"), (122, 363, "KIM "))
    for frames in range(2):  # Before and after the new page comes to the place of the old one.
        sheet.check(play(game, BOOT+new[:-2]+[(SPACE, frames)], folder/f"loading-{frames}", save=save, peek=sheet.peek))
        save.write_bytes(kept)
    # LOADING stays until the car of the new player is there, if it is another one. Another disc takes longer for the program.
    for frames in range(4, 60, 8):
        run = play(game, BOOT+new+[(0, frames)], folder/f"waiting-{frames}", save=save, peek=sheet.peek)
        save.write_bytes(kept)
        if run.stamps and run.session["boots"]:
            break
    waited = run.session["car"] != run.session["mesh_car"]
    if waited:
        sheet.check(run)
    run = look("new", new+[(0, 45)], main)
    mine, *rest, now = pages()
    require((run.name, run.place, run.session["boots"]) == ("KIM", 1, 1), f"another player: {run.name!r} in place {run.place}")
    require(mine == first and not any(any(row[:1]) for row in rest), "the first player's page is another one")
    require(run.points == 0 and not any(run.records[CAREER:CAREER+CAREER_WORDS]), "the new player has something already")
    # Only the first program asks who is here. The cursor is at the one who played last.
    look("start", [], *rows("NOVA", "KIM", "NEW PLAYER"), (280-broad("PLAY"), 144, "PLAY"))
    run = look("back", tap(SPACE), main)
    require((run.name, run.session["boots"]) == ("KIM", 0), "the player had to wait for the same game")
    run = look("other", tap(UP)+tap(SPACE)+[(0, 45)], main)
    require((run.name, run.place) == ("NOVA", 0) and pages()[-1] == first and pages()[1] == now, "the first player's game is another one")
    # A name that is there already.
    taken = look("taken", tap(DOWN, 2)+tap(SPACE)+typed("KIM"), (44, 36, "NEW PLAYER", 2), (46, 308, "SOMEBODY HAS THIS NAME"))
    require(taken.name == "NOVA" and pages()[-1] == first, "two players have the same name")
    run = look("gone", tap(DOWN)+tap(RIGHT)+tap(SPACE)*2, *rows("NOVA", "NEW PLAYER"))
    require(run.name == "NOVA" and pages()[-1] == first and not any(pages()[1]), "a page is still there")
    return dict(players=["NOVA", "KIM"], waited=waited, slowest_us=max(run.costs))


def climbed(me, ranks, win):
    """Let a career win until two events have brought a place on the same page of the rankings. Returns it as it was when a page was still
    without a place, which can be over by then, and as it is now, and the page with the two."""
    early, won = deepcopy(me), []
    while me.opened() and len(won) == len(set(won)):
        win()
        won = [page for event, (page, _) in ranks.items() if int(event) in me.won]
        if len(set(won)) < papers.PAGES:
            early = deepcopy(me)
    return early, me, max(range(papers.PAGES), key=won.count)


def ranked(game, folder, seconds):
    """The rankings show who stands where after the last event that the player has won, and there the player's name. A page on which
    the player has no place yet says so, if need be earlier in the career. Space leads to the page for the name and back."""
    table, me, save, places = game.printed(), new_career(game), folder/"Test.sav", []
    car = [car["name"] for car in game.cars].index(me.car)
    early, late, often = climbed(me, table["ranks"], lambda: next_win(me, game.offers(car)))
    for name, me in (("YOU", late), ("NOVA 7", early)):
        lists = table["lists"][papers.last(dict(events=me.events.values(), final=me.final), me.won)]
        mine = [papers.place(table, me.won, page) for page in range(papers.PAGES)]
        page = often if me is late else mine.index(0)
        way = BOOT+OPEN_EVENTS+tap(DOWN, len(me.opened())+1)+tap(SPACE)
        save.unlink(missing_ok=True)
        save_career(game, save, me)
        places.append(mine)
        kind = next(mode for mode in papers.MODES if story.EVENTS[mode] == table["modes"][page]).upper()
        rows = [(86, 140+21*i, (name if i+1 == mine[page] else table["racers"][racer])+" ") for i, racer in enumerate(lists[page])]
        if not mine[page]:
            rows += [(86, 358, name+" "), (290-broad("NO PLACE YET"), 358, "NO PLACE YET")]
        sheet = Writing(game, (54, 112, kind), *rows)
        keys = way+(tap(SPACE)+typed(name) if name != "YOU" else [])+tap(RIGHT, page)+[(0, 4)]
        run = play(game, keys, folder/name[:4], save=save, peek=sheet.peek)
        sheet.check(run)
    require(run.name == name and name.encode("ascii") in save.read_bytes(), f"another name: {run.name!r}")
    return dict(events=sorted(late.won), places=places[0])


def famous(game, events=1):
    """A new career that goes on until this many events, all nine parts, a star and the looks of the car have brought magazines. Returns the
    career, the numbers of the magazines, how many of them are for looks, and the words for the vinyls and the stickers of the car."""
    table, me = game.printed(), new_career(game)
    car = [car["name"] for car in game.cars].index(me.car)
    offers, zones = game.offers(car), Labels(game, car).zones
    vinyl = max((row for row in game.vinyls(car)[0] if row["unlock"] < 254), key=lambda row: row["level"])
    layers = vinyl["number"] | 1 << 10 | 2 << 24, *[0]*(skins.LAYERS-1)
    labels = stickers.words({(zone, 0): 1 for zone in ("windshield", "left door", "hood") if zone in zones})
    decal = 3 if "hood" in zones else 2 if "left door" in zones else 1
    while True:
        me.cash = 900_000
        for part, step in me.missing():
            me.buy(part, step)
        me.groom(offers, 99)
        four = papers.looks([level for _, level in me.coat+me.color], vinyl["level"], decal)
        have = papers.earned(table, me.won, me.fitted, me.stars()[0], four)
        if (len(me.won & set(map(int, table["issues"]))) >= events and any(four)) or len(me.opened()) == 0 or me.final in me.won:
            return me, have, sum(four), layers, labels
        next_win(me, offers)


def published(game, folder, seconds):
    """Events, nine parts, a star and the looks of the car have brought their magazines when the map opens. The list begins at the
    first new one, and shows its text. One that the player goes on from is no longer new. A new career has none."""
    table, (me, have, four, layers, labels) = game.printed(), famous(game)
    save, way = folder/"Test.sav", BOOT+OPEN_EVENTS+[(0, 45)]
    rows, all_, first = len(me.opened()), bits(have)[0], min(have)
    save_career(game, save, me, layers=layers, labels=labels)
    top = min(max(first-5, 0), papers.ISSUES-10)
    lines = [(58-10*(n > 8), 96+22*i, f"{n+1}") for i, n in enumerate(range(top, top+10))]
    lines += [(86, 96+22*i, table["magazines"][n]["title"]+" " if n in have else "NOT YET ") for i, n in enumerate(range(top, top+10))]
    lines += [(568, 96+22*i, "NEW") for i, n in enumerate(range(top, top+10)) if n in have]
    lines += [(46, 324+18*i, text+" ") for i, text in enumerate(table["magazines"][first]["text"])]
    sheet = Writing(game, *lines)
    run = play(game, way+tap(DOWN, rows+2)+tap(SPACE)+[(0, 4)], folder/"run", save=save, peek=sheet.peek)
    require(run.issues == (all_, all_), f"the magazines {run.issues} in place of {sorted(have)}")
    sheet.check(run)
    again = play(game, way+tap(DOWN, rows+2)+tap(SPACE)+tap(DOWN)+tap(PAUSE)+[(0, 30)], folder/"again", save=save)
    wanted = all_, all_ & ~(3 << first)
    require(again.issues == wanted and struct.pack("<2I", *wanted) in save.read_bytes(), f"the magazines {again.issues} in place of {wanted}")
    fresh = play(game, way+tap(UP)+tap(SPACE, 2)+[(0, 30)], folder/"new", save=save)
    require(fresh.issues == (0, 0) and not fresh.records[CAREER], f"a new career with {fresh.issues}")
    return dict(magazines=sorted(have), parts=min(me.fitted), stars=me.stars()[0], looks=four)


def covered(game, folder, seconds):
    """A magazine opens with the player's car on its cover. The picture and the mask for what is in front of the car come from the disc,
    and the corners of the car are where the converter's camera sees them. A and D turn to the next magazine that the player has, and
    one that is missing stays shut. The rivals make room for the mask, and are back for the next event. Without its mask a cover
    shows the whole car."""
    table, me, save = game.printed(), new_career(game), folder/"Test.sav"
    shots, have = table["covers"], {issue for event, issue in table["issues"].items() if int(event) in me.won}
    have |= set([number for number, shot in enumerate(shots) if shot and number not in have][:3:2])
    first, *_, other = sorted(number for number in have if shots[number])
    shut, car = min({*range(papers.ISSUES)}-have), [car["name"] for car in game.cars].index(me.car)
    body = shapes.unpack(shapes.alone(game.read(*game.wardrobe(car)[0][0][:2])))
    sheet = Writing(game, (56, 420, "MORE "), (56, 444, "BACK "))
    # The picture of the letters is clear in the middle of a cover. While the page waits for the disc, it is dark.
    middle, lists = ("ps1.vram_1m", 2048*200, 2*640), [(hub.VIDEO, row+body["list"], VIEW) for row in ROWS]
    places = [(hub.VIDEO, at, VIEW) for at in FIELD]
    rows, costs = len(me.opened()), []
    way = BOOT+OPEN_EVENTS+[(0, 45)]+tap(DOWN, rows+2)+tap(SPACE)

    def look(name, keys, number=None, masked=True, package=None, peek=()):
        """Press these keys on the list. They end at the cover with this number, or on another page."""
        save_career(game, save, me, issues=have, fresh=(first, other))
        shot, target, expected = number is not None and shots[number], game.rooms[0]["target"], []
        if shot:
            behind = covers.BEHIND//hub.SECTOR
            loads = [(shot["sector"], behind, game.rooms[0]["offset"])]+[(shot["sector"]+behind, covers.FRONT_BYTES//hub.SECTOR, FIELD[0])]*masked
            expected = [window for lba, sectors, offset in loads for window in game.windows(dict(lba=lba, sectors=sectors, target=target, offset=offset))]
        run = play(game, way+keys, folder/name, expected, save, package, [ROOM, middle, *lists, *(sheet.peek if shot else peek)])
        room, = struct.unpack("<i", run.peeked[0])
        require(room == 1+len(game.rooms)+number if shot else room <= len(game.rooms), f"the page shows room {room}")
        costs.append(max(run.costs))
        if not shot:
            return run
        require(not run.missing, f"another cover: {run.missing[:4]}")
        require(not any(run.peeked[1]), "something is in front of the cover")
        sheet.check(run, 4)
        lens = np.reshape(shot["turn"], (3, 4))/([covers.TURN]*3+[covers.PLACE])
        seen = np.frombuffer(run.peeked[2+(run.rows & 1)], "<u4").reshape(-1, 8)[:, 1:4].copy().view("<f4")[:body["records"]]
        away = abs(seen[:, :2]-np.array([covers.spot(lens, *place)[:2] for place in body["place"][:len(seen)]])).max()
        require(away < 1, f"the car is {away:.1f} pixels beside its place on the cover")
        return run

    run = look("shut", tap(DOWN if shut > first else UP, abs(shut-first))+tap(SPACE)+[(0, 30)])
    require(run.issues == (bits(have)[0], bits({other})[0]), f"the magazines {run.issues}")
    open_ = tap(SPACE)+[(0, 45)]
    look("first", open_, first)
    run = look("next", open_+tap(RIGHT)+[(0, 45)], other)
    require(run.issues == (bits(have)[0], bits({other})[0]), f"the magazines {run.issues}")
    look("around", open_+tap(LEFT, 2)+[(0, 45)], first)
    # Back to the map and to its first event, which waits for its rivals.
    run = look("rivals", open_+tap(PAUSE, 2)+tap(UP, rows+2)+tap(SPACE)+[(0, 90)], peek=places)
    cars = [row for cast_ in game.riders() for row in cast_]
    require(run.rides == run.next and any(run.next) and all(not n or raw[:cast.PAGE_BYTES] == game.read(cars[n-1], 2)[:VIEW] for n, raw in zip(run.next, run.peeked[4:])),
            f"cars {run.rides} in place of {run.next}")

    def spoil(raw):
        """The mask lies behind the end of the disc."""
        at = game.papers["lba"]*hub.SECTOR+papers.BYTES-papers.COVER.size*(papers.ISSUES-first)
        struct.pack_into("<I", raw, at, game.sectors-covers.BEHIND//hub.SECTOR)
    shots[first]["sector"] = game.sectors-covers.BEHIND//hub.SECTOR
    run = look("bare", open_+[(0, 60)], first, False, copy(game, folder, spoil))
    require(run.session["error"] == 2, f"error {run.session['error']} without a mask")
    return dict(magazines=[first+1, other+1], slowest_us=max(costs))


def rolling(game, folder, seconds):
    """The credits come from the disc when their page opens. They go up a pixel with each picture, eight with S, and begin again behind
    the last line. If nobody can read them, the page is empty."""
    top, bottom, high = 84, 424, (16, 20, 26, 40)  # As in src/papers_menu.h and src/papers.h.
    lines, page = game.printed()["credits"], tap(UP)+tap(SPACE)+tap(UP)+tap(SPACE)

    def shown(steps):
        """What the page shows after moves by so many pixels: the first line on it, and where that one is."""
        first, y = 0, bottom
        for count in steps:
            y -= count
            while first < len(lines) and y+high[lines[first][0]] <= top:
                y += high[lines[first][0]]
                first += 1
            if first == len(lines):
                first, y = 0, bottom
        found = []
        for size, text in lines[first:]:
            if y >= bottom:
                break
            big = 1+(size == 3)
            if text and y >= top and y+(30 if size == 3 else 16) <= bottom:
                found.append((320-broad(text, big)//2, y, text, big))
            y += high[size]
        return found

    # While W is down, the first line waits below. Around the picture where all have gone by, they begin again.
    whole = 1+(sum(high[size] for size, _ in lines)+bottom-top)//8
    for name, keys, steps in (("first", [(0, 150)], [1]*150), ("fast", [(DOWN, 40), (0, 30)], [8]*40+[1]*30),
                              *[("last", [(DOWN, whole), (0, 100)], [8]*whole+[1]*100)]*(whole < 900)):
        sheet = Writing(game, *shown(steps+[1]))  # The run ends behind one more picture.
        run = play(game, BOOT+page+[(UP, 40)]+keys, folder/name, peek=sheet.peek)
        sheet.check(run)

    def spoil(raw):
        struct.pack_into("<I", raw, game.papers["lba"]*hub.SECTOR+8, game.sectors)
    run = play(game, BOOT+page+[(DOWN, 40), (0, 110)], folder/"lost", package=copy(game, folder, spoil), peek=[(g.DRAM, hub.AT["CREDITS"], 1)])
    require(run.session["error"] == 2 and run.peeked == [b"\0"], f"error {run.session['error']} without credits")
    return dict(lines=len(lines), pictures=whole)


def beaten(game, folder, seconds):
    """The test driver races on a strip against the fastest rivals. If its time is a moment better than the record of the PC game, the
    results say so, and there is a new magazine. If nobody can beat the record, there is none. The page of the race shows it."""
    names = [row["name"] for row in game.courses]
    course, me, issue = names.index("1201"), new_career(game), 1 << papers.TASKS["records"]
    at = game.papers["lba"]*hub.SECTOR+papers.HEAD.size+papers.NAMES*papers.RACERS+(papers.PLACES*papers.PAGES+3)*story.SLOTS+4*course
    way, runs = BOOT+OPEN_RACE+choose(DRAG, 0, 0, 0, 0, 2), []
    sheet = Writing(game, (230, 294, "TRACK RECORD BEATEN "))

    for name, record in (("missed", 1), ("beaten", None)):
        (folder/name).mkdir()
        save, record = folder/name/"Test.sav", record or runs[0].records[PRO_RUN]+1
        save_career(game, save, me, name="NOVA")
        package = chauffeur(game, folder/name, "1201", more=lambda raw: struct.pack_into("<I", raw, at, record))
        run = play(game, way+tap(SPACE)+[(0, 45*30)], folder/name/"run", package=package, save=save, peek=sheet.peek)
        require((run.session["course"], run.session["pro"], run.event[13]) == (course, 1, DRAG) and run.state["phase"] in RESULTS,
                f"no race on the strip: {run.session}, {run.state['phase']}")
        runs.append(run)
    slow, fast = runs
    best = slow.records[PRO_RUN]
    require(best == fast.records[PRO_RUN] > 0 and (slow.issues, fast.issues) == ((0, 0), (issue, issue)),
            f"{best} and {fast.records[PRO_RUN]} ticks bring {slow.issues} and {fast.issues}")
    sheet.check(fast)
    try:
        sheet.check(slow)
    except ValueError:
        pass
    else:
        raise ValueError("a record that still stands is called beaten")
    page = Writing(game, (404, 250, "BEST RUN "), *clock(532, 250, best), (404, 268, "RECORD "), *clock(532, 268, record))
    # The save file has the skill of the rivals.
    page.check(play(game, BOOT+OPEN_RACE+choose(DRAG)+[(0, 4)], folder/"page", package=package, save=save, peek=page.peek))
    return dict(seconds=round(best/60, 2), record=round(record/60, 2))


def finish(game, folder, seconds):
    """The recorded sprint up to its results."""
    course = driven(game, "sprint")
    run = race(game, folder, "sprint", dict(events=TO_SPRINT, tracks=game.forward(SPRINT).index(course)), course)
    result = on_course(game, run, course, SPRINT, phases=RESULTS)
    require(result["metres"] >= game.courses[course]["metres"], f"the race ended after {result['metres']} m")
    return dict(result, **one_record(game, run, course, 1, folder/"Test.sav"))


def lap(game, folder, seconds):
    """The recorded lap of a circuit in reverse, its results, and a race on the same circuit the other way."""
    names = [row["name"] for row in game.courses]
    course = driven(game, "lap")
    forward = names.index("1"+names[course][1:])
    run = race(game, folder, "lap", dict(tracks=game.forward(CIRCUIT).index(forward), turn=1), forward,
               [(0, 4), *onward(game), (0, 10), *start(turn=1), (GAS, 180)])
    return dict(on_course(game, run, forward, CIRCUIT), **one_record(game, run, course, 0, folder/"Test.sav"))


def damaged(game, folder, seconds):
    """A course, a car, one of its parts, a career, its papers, colors and style points that cannot be read, and a disc without its catalogue."""
    past = struct.pack("<I", game.sectors)
    course = 16+hub.COURSE.size+44+16*2                                            # The surface of the second course.
    # The mesh of the second car, or its list of blocks. A bumper of the first car is one that it can go without.
    car, part = 16+hub.MOST["COURSES"]*hub.COURSE.size+hub.CAR.size+16, None
    if game.cars[1]["shapes"]["sectors"]:
        car += 3*16
        part = game.cars[0]["shapes"]["lba"]*hub.SECTOR+bodywork.HEAD.size+(1+len(game.wardrobe(0)[0]))*bodywork.SHAPE.size
    events, colors, style, gazette = map(hub.behind, ("career", "looks", "style", "papers"))

    def spoil(at, value):
        def change(raw):
            raw[at:at+4] = value
        return change

    results = {}
    # The way back leads to the walls of a street that the car has driven along.
    driven = OPEN_RACE+start()+[(GAS, 30*seconds+120)]+LEAVE
    for name, at, value, steps in (("course", course, past, driven+start(tracks=1)+[(0, 45)]),
                                   ("car", car, past, OPEN_GARAGE+step(1)+[(0, 45)]),
                                   ("part", part, past, OPEN_BODY+step(1)+[(0, 45)]+tap(PAUSE)+tap(DOWN, 1+len(game.below()))+tap(SPACE) +
                                    start()+[(GAS, 150)]),
                                   # Without its career, the menu begins with the quick races.
                                   ("career", events, past, tap(SPACE)+start()+[(GAS, 150)]),
                                   ("colors", colors, past, OPEN_RACE+start()+[(GAS, 150)]),
                                   ("points", style, past, OPEN_RACE+start()+[(GAS, 150)]),
                                   ("papers", gazette, past, OPEN_RACE+start()+[(GAS, 150)]),
                                   ("catalogue", 0, bytes(4), [(GAS, 150)])):
        if not dict(career=game.career["sectors"], colors=game.looks["sectors"], points=game.style["sectors"], papers=game.papers["sectors"],
                    part=part).get(name, 1):
            continue
        (folder/name).mkdir()
        package = copy(game, folder/name, spoil(at, value))
        # The garage has a picture of its own in the place of the sky.
        expected = [window for window in game.scenery(0) if name != "car" or not part or window[0] != hub.VIDEO]
        run = play(game, BOOT+steps, folder/name/"run", expected, package=package)
        require(not run.missing, f"the first circuit is gone: {run.missing[:4]}")
        if name == "catalogue":
            require(run.session["magic"] == 0 and run.state["phase"] == 2 and run.state["late"] == 0,
                    "a disc without a catalogue must leave the race in memory playable")
        elif name == "part":
            wanted = [row[0][0] if kind != 1 else 0 for kind, row in enumerate(game.wardrobe(0))]
            require(run.state["phase"] == 2 and run.state["late"] == 0 and run.blocks == wanted,
                    f"a car must go without a bad part, and keep the others: {run.blocks}")
        elif name in ("career", "colors", "points", "papers"):
            require(run.state["phase"] == 2 and run.state["late"] == 0 and not run.career["live"],
                    f"bad {name} must leave the quick races playable")
        else:
            require(run.session["error"] == 2 and run.state["phase"] == 0 and run.session["course"] == 0 and
                    run.session["car"] == run.session["mesh_car"] == 0, f"no way back from a bad {name}: {run.session}")
        results[name] = dict(phase=run.state["phase"], error=run.session["error"], failures=run.drive["failures"])
    return results


def cases(game, other=1):
    """Every case by name. In the menu the events stand to the right of Circuit in the order of their numbers,
    and left of Circuit comes the last one."""
    found = {"another circuit": partial(there, other=other, tracks=other), "back again": partial(back, other=other),
             "another car": fitted, "drift attack": partial(event, mode=ATTACK), "knockout": partial(event, mode=KNOCKOUT),
             "race options": ruled, "pause": halted, "save file": kept, "options": chosen, "instruments": displayed,
             "camera": seated, "hand brake": handled, "sparks": scraped, "smoke": smoked, "speed blur": smeared, "look back": turned, "damaged disc": damaged}
    if game.cars[0]["mixes"]["sectors"]:
        found["own parts"] = own_parts
    if game.looks["sectors"]:
        found["paint"] = painted
    if game.cars[0]["shapes"]["sectors"]:
        found["body parts"] = bodied
        if any(len(game.wardrobe(car)[0]) > 1 for car in range(len(game.cars))):
            found["wide body"] = widened
        if game.looks["sectors"]:
            found["part paints"] = accented
    if game.cars[0]["vinyls"]["sectors"]:
        found["vinyls"] = decorated
        if game.brands["sectors"]:
            found["decals"] = labelled
    if game.cast["sectors"]:
        found["other cars"] = company
    if game.sounds["sectors"]:
        found["sounds"] = sounding
    if game.songs["sectors"]:
        found["music"], found["sound page"] = partial(musical, other=other), tuned
    if game.movies["sectors"]:
        found["movies"] = watched
        if game.career["sectors"]:
            found["story movies"] = staged
    found["stick"] = leaning
    if leaps(game):
        found["jump"] = flown
    for mode, name in ((DRIFT, "drift track"), (DRAG, "drag")):
        if game.forward(mode):
            found[name] = partial(event, mode=mode)
        if len(game.forward(mode)) > 1:
            # One step to the left of the first one is the last one. The strips run both ways.
            found["last "+name] = partial(event, mode=mode, tracks=-1, turn=int(mode == DRAG))
    if game.career["sectors"] and game.original and (game.original/story.FILE).is_file():
        found["car on loan"], found["first event"] = lent, debut
        if game.looks["sectors"]:
            found["neon light"] = light
            if game.cars[0]["shapes"]["sectors"]:
                found["locked paint"] = reserved
        if game.cars[0]["shapes"]["sectors"] and any(map(any, game.player().coat_prices)):
            found["body shop"] = outfit
        if game.cars[0]["mixes"]["sectors"] and game.cars[0]["shapes"]["sectors"] and any(map(story.prizes, game.player().events.values())):
            found["unique parts"] = gifted
        if "decals" in game.below() and story.NEVER not in game.player().by_zone:
            found["locked decals"] = sealed
        if (game.original/"drift-track.json").is_file():
            found["first car"], found["prize money"] = paid, prize
        if game.forward(DRAG):
            found["lost event"] = defeat
        if (game.original/DRIVES).is_file() and "lap" in machine.read(game.original/DRIVES):
            found["tournament"] = cup
        if game.style["sectors"]:
            found["locked vinyl"] = unlocked
            if any(game.player().asked.values()):
                found["stars"] = presentable
            if (game.original/DRIVES).is_file() and "sprint" in machine.read(game.original/DRIVES):
                found["style points"] = scored
    found.update({"your name": named, "players": several})
    if game.papers["sectors"] and "first event" in found:
        found["rankings"] = ranked
        if game.cars[0]["vinyls"]["sectors"] and game.brands["sectors"] and game.style["sectors"]:
            found["magazines"] = published
        if game.cast["sectors"] and sum(map(bool, game.printed()["covers"])) > 2:
            found["covers"] = covered
    if game.papers["sectors"]:
        found["credits"] = rolling
        if "first event" in found and (game.original/line.DRIVERS/"1201.arm").is_file():
            found["track record"] = beaten
    if game.forward(SPRINT):
        found["sprint"] = partial(there, other=game.forward(SPRINT)[0], events=TO_SPRINT)
    if game.original and (game.original/line.DRIVERS).is_dir():
        found["free run"] = alone
    if game.original and (game.original/DRIVES).is_file():
        found.update((case, test) for drive, case, test in (("sprint", "finish line", finish), ("lap", "a lap", lap))
                     if drive in machine.read(game.original/DRIVES))
    for i, row in enumerate(game.courses):
        if row["name"] == "2"+game.courses[0]["name"][1:]:
            found["reverse"] = partial(there, other=i, turn=1)
    return found


def check(game, names, seconds, folder, jobs=2):
    """Run the named cases, or all of them. Yields each name with its result or its error."""
    todo = cases(game)

    def one(name):
        place = folder/name.replace(" ", "-")
        place.mkdir()
        return todo[name](game, place, seconds)

    with ThreadPoolExecutor(jobs) as pool:
        running = {name: pool.submit(one, name) for name in names or todo}
        for name, job in running.items():
            try:
                yield name, job.result()
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                yield name, error


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("--original", type=Path, help="the v19 package, to compare the races with its own")
    parser.add_argument("--seconds", type=int, default=12, help="length of each drive after the countdown")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--case", action="append", help="run only this case. Repeat for more")
    options = parser.parse_args()
    target, failed = Game(options.package, options.original), 0
    with TemporaryDirectory(dir=target.root.parent) as scratch:
        for title, outcome in check(target, options.case, options.seconds, Path(scratch), options.jobs):
            bad = isinstance(outcome, Exception)
            failed += bad
            print("FAIL" if bad else "PASS", title, outcome, flush=True)
    raise SystemExit(f"{failed} cases failed" if failed else 0)
