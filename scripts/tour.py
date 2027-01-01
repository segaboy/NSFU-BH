# SPDX-License-Identifier: Apache-2.0
"""Write the recorded tours of the in-game menu, for replay.py --film.

menu.json         the garage, a race and the drift track. Both drives are the ones that the v19 package recorded
                  of itself. The tour only moves them to the time at which the menu starts the race, so the
                  car takes the same line. The board's own clock says when that is
options.json      manual gears, mph, the close camera and the keys, then a race with them
camera.json       a race from the bumper, and after each pause from another camera
controls.json     the page with the keys, then a race with the last four of them: a look back, the cameras, no instruments
                  and the hand brake
quick.json        a circuit with fewer rivals and more laps, its pause with the options, a free run on another street and the
                  statistics of a player who has raced before
paint.json        some paints of each finish, window tints and neon lights, then the race of the v19 package with them
body.json         a part of each kind for the body of the car, from bumpers to exhausts, then the same race with them
details.json      better brakes, a spoiler, other rims and an exhaust, colours for each of them, then a race with these
vinyls.json       vinyls of some kinds, two layers in colours of their own, then the same race with them
decals.json       stickers of some makers in every zone of the car, then the same race with them
rivals.json       the beginning of the same race four times, each time against other cars
sounds.json       the same race in two cars with different engines
music.json        the page for the sound and the list of songs, then a race on another course with a song for it
movies.json       the list of the movies, one of them, and the one of the career's shop
prologue.json     the first event of a career, in the car on loan: its movie, its race, and if that ends in time also its purse, the
                  movie for a win and the cars that the player can choose from
new-career.json   what comes behind it: the first car, the events, and the beginning of a race
career-race.json  a drag race of a career that is under way, its purse, its style points and the parts shop
prizes.json       the unique parts that three events of a career have: one that drives the car, a part of its body and new vinyls,
                  then a race with them
papers.json       the records of some tracks, a name for the player, the credits, the rankings of a career, and its magazines with the
                  player's car on their covers
players.json      two players with a car and a career of their own, and a third one who starts from the beginning
sparks.json       a free run in which the car leans on both walls, at last from the close camera
smoke.json        a race with the nitrous going off before it starts, smoke behind the wheels of all cars, and two slides, one of them with
                  a look back
blur.json         a race on a drag strip, where the blur of the city goes away for a moment in the pause
jump.json         the switch for the cameras beside the road, then a race over the nearest jump. If that is far away, a film begins shortly
                  before it

Those from movies.json to players.json and quick.json begin with a save file of the same name. In the first two of them the movies are
turned on.

In the others the test driver races in a copy of the package. The tour repeats its buttons.
"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from functools import partial
import shutil
import struct
import subprocess

import career as story
from check_hub import (BEHIND, BLUR, BOOT, BRAKE, CAMERA, CHOICE, CIRCUIT, COAT, COUNTDOWN, DISPLAY, DOWN, DRAG, DRESS, DRIFT, EXTRAS, FIRST, FREE,
                       FUMES, GAS, HAND, JUMPED, LEAD, LEFT, LOOK, NEON, NITRO, OPTIONS, PAUSE, RECORDS, RESULTS, RIGHT, RIM, RUN_WON, SHARP,
                       SHELL, SHOWN, SPACE, SPRINT, UP, WATCHING, WINDOWS, Game, Labels, Loan, Palette, Run, Sheet, beginner, bits, car_and_cash,
                       career_page, chauffeur, climbs, dump, famous, gifts, leaps, moment, new_career, next_win, owing, prepare, quiet, reach, recorded,
                       require, save_career, schedule, started, typed)
import hub
import line
import looks
import nsfu_machine as machine
import papers
from replay import TOURS
import saves
import shapes
import skins
import songbank

DRIVES = ("race.json", "drift-track.json")
RACE_S, DRIFT_S = 13, 20  # Countdown and drive.
LOAD_S = 2.5              # More than a course takes to load.
CHOSEN_S = 30             # Countdown and drive of the race with manual gears.
WATCHED_S = 38            # Countdown and drive of the race with three cameras.
PAUSES_S = 18, 26         # When it stops for another one.
KEYED_S = 42              # Countdown and drive of the race with the last four keys.
BACK_S, EYES_S, BARE_S, SLIDE_S = 8, 14, 22, 28  # When the first three do their work, and from when on the hand brake waits for a bend.
QUICK_S, STOP_S, LONE_S = 20, 11, 11  # Countdown and drive of the race with other options, its pause, and the free run.
PAINTED_S = 16            # The same for the race with a new paint, new parts or vinyls.
RIVALS_S, RIVALS = 10, 4  # Countdown and drive against other cars, and how often.
HEARD_S = 18              # Countdown and drive of each race for its sounds.
PLAYED_S = 25             # The same for the race behind the list of songs.
WON_S = 16                # And for the one with unique parts.
SCRAPED_S = 29            # Countdown and drive of the free run along the walls.
SCRAPES_S = 9, 15, 23     # When the car turns to one of them.
SMOKED_S = 27             # Countdown and drive of the race with the smoke.
RUSHED_S, SHARP_S = 36, 20  # Countdown and drive of the race with the blur, and when it stops to turn that off for a moment.
BEFORE_S = 14             # A film of a far jump begins so long before it.
HILL_M, HILL_S = 160, 6   # So much road belongs to a hill, and the time in slow motion and behind it.
SEEN_S = 12, 6            # The most of a movie in the film: of one from the list, and in a career.
LENT_S = 47               # The race in the car on loan may take that long with its countdown. The film leaves a longer one early.
FIRST_S = 34              # Countdown and drive of the first race in a car of one's own.
MILE_S = 48               # A slow car has reached the end of a strip by then.
LONGEST_S = 60            # The limit of replay.py for a film.
SHOWN_S = 31              # A page of the garage may take that long in a film that also shows a race.
PAGE = 135                # Frames for the page with the style points of a drag race, which has ten rows at most.


def press(key, times=1, rest=11):
    """Slow enough to follow in a film."""
    return [(key, 3), (0, rest)]*times


def leaving(slow=20):
    """From a race to its menu page, through the last row of the pause and its question."""
    return press(PAUSE, rest=slow)+press(UP, rest=slow)+press(SPACE, 2, slow)


def hurried(steps):
    """The same steps with shorter rests, should they take longer than SHOWN_S. What a page offers depends on the game data."""
    rests = sum(frames for keys, frames in steps if not keys)
    left = rests-max(0, sum(frames for _, frames in steps)-30*SHOWN_S)
    return [(keys, frames if keys else max(3, frames*left//rests)) for keys, frames in steps]


TRACK = "1302"  # Where the drift drive was recorded.


def garage(game):
    """Look at two cars, fit some parts, choose a paint and start a race."""
    return (BOOT+[(0, 30)]+press(UP, 3, 6)+press(SPACE, rest=30)+press(RIGHT, 2, 30)+press(LEFT, 2, 20) +
            press(DOWN, 2, 6)+press(SPACE, rest=20)+press(DOWN, 2, 6)+press(RIGHT, 3, 15)+press(PAUSE, rest=15) +
            press(UP)+press(RIGHT, rest=15)+press(DOWN, 3, 6)+press(RIGHT, rest=20)+press(DOWN, len(game.below())) +
            press(SPACE, rest=30)+[(SPACE, 3)])


def again(tracks):
    """From the race to the drift track that stands some places behind the first one."""
    # The event is the first row, right behind the last one.
    return (leaving()+press(DOWN, rest=6)+press(RIGHT, 3, 15)+[(0, 20)]+press(DOWN, rest=6)+press(RIGHT, tracks, 15) +
            press(UP, 2, 6)+[(SPACE, 3), (0, 1)])


def write(game, folder):
    """Write menu.json. Returns the length of the tour in seconds."""
    yards = [game.courses[i]["name"] for i in game.forward(DRIFT)]
    require(TRACK in yards, "the tour needs the drift track")

    def run(events, frame, name):
        (folder/name).mkdir()
        result = Run(game.root, "nsfu.images.json", events, moment(frame)+30000, folder/name)
        require(not result.state["fault"] and result.session["magic"], f"the tour stops at its {name}")
        return result

    keys, frame = schedule(garage(game))
    # The race must run before it tells when it began.
    _, began = started(run([*keys, (moment(frame)-15000, GAS)], frame+COUNTDOWN+15, "race"))
    keys += recorded(game.original/DRIVES[0], began, RACE_S)
    frame = round((began+RACE_S*1e6-FIRST)*3/1e5)+1
    more, frame = schedule(again(yards.index(TRACK)), frame)
    keys += more
    # The first picture of the new race program tells when it started.
    stop = frame+40
    result = run(keys, stop, "drift track")
    require(result.session["boots"] == 1 and result.state["phase"] == 1, "the drift track did not load")
    began = result.stamps[0]-LEAD
    keys += recorded(game.original/DRIVES[1], began, DRIFT_S)
    return keep(game, "menu", keys, began+1e6*DRIFT_S)


def keep(game, name, keys, until, best=0):
    """Returns the length of the tour in seconds. Should it be too long for a film, the second best comes before it, where one begins."""
    seconds = round(until/1e6, 1)
    since = round(best, 1) if seconds > LONGEST_S else 0
    require(seconds-since <= LONGEST_S, f"the tour takes {seconds-since} s")
    dump(game.root/f"{name}.json", line.replay([(us/1000, value) for us, value in keys]))
    return [since, seconds] if since else seconds


def run(game, folder, name, keys, until, save=None, package=None, log=False, peek=()):
    """Boot the board for a part of a tour, with a copy of its save file."""
    (folder/name).mkdir()
    kept = save and shutil.copyfile(save, folder/name/"Test.sav")
    result = Run(package or game.root, "nsfu.images.json", keys, until, folder/name, save=kept, log=log, peek=peek)
    require(not result.state["fault"] and result.session["magic"] and not result.session["error"], f"the tour stops at its {name}")
    require(result.state["late"] == result.session["late"] == 0, "a frame came late")
    return result


def race(game, folder, steps, number, seconds, save=None, before=(), frame=0, during=()):
    """Lead the test driver to a race on the course with this number. before are the keys up to a frame of the tour, and
    during has more steps for some seconds of the race.

    Returns all keys with those of the drive, the time at which the race began, and the end of the drive.
    """
    # The test driver adds its own buttons to the ones that are held.
    more, frame = schedule([*steps, (0, 1)], frame)
    keys = [*before, *more]
    first, began = started(run(game, folder, "start", keys, moment(frame+COUNTDOWN)+1e6*LOAD_S, save))
    pressed = [(began+1e6*at+us-FIRST, value) for at, more in during for us, value in schedule(more)[0]]
    drive = run(game, folder, "rehearsal", [*keys, *pressed], began+1e6*seconds, save, chauffeur(game, folder, number), True)
    return keys+[(began+1000*ms-FIRST, value) for ms, value in line.presses(drive.pressed[first:])], began, drive


def repeat(game, folder, keys, until, drive, save=None, peek=()):
    """Play the whole tour on the package itself. It has to show the race that the test driver drove."""
    film = run(game, folder, "film", keys, until, save, peek=peek)
    # The program with the test driver is a bit longer, so its race began some milliseconds later.
    require(film.state["phase"] == drive.state["phase"] and
            abs(film.state["distance"]-drive.state["distance"]) < 5*256 and
            abs(film.state["lateral"]-drive.state["lateral"]) < 128, "the film shows another race than the rehearsal")
    return film


def choices(game, folder):
    """Write options.json. Returns its length in seconds."""
    # The first three rows are the gears, the speed and the camera. The fifth one has a switch for every instrument, and the
    # leader board goes. The last one has the keys. There the nitrous takes the key of another action and gets its own back.
    steps = (BOOT+[(0, 30)]+press(UP, rest=20)+press(SPACE, rest=35)+press(SPACE, rest=30) +
             (press(DOWN)+press(SPACE, rest=30))*2+press(DOWN, 2, 6)+press(SPACE, rest=30)+press(DOWN, 4, 9)+press(SPACE, rest=25) +
             press(PAUSE, rest=15)+press(DOWN, 3, 6)+press(SPACE, rest=45)+press(DOWN, 4, 6) +
             press(RIGHT, rest=35)+press(LEFT, rest=25)+press(PAUSE, rest=20)*2+press(UP, 3, 6)+press(SPACE, rest=30) +
             [(SPACE, 3)])
    keys, began, drive = race(game, folder, steps, int(game.courses[0]["name"]), CHOSEN_S)
    film = repeat(game, folder, keys, began+1e6*CHOSEN_S, drive)
    require(film.records[OPTIONS:OPTIONS+2] == (1 | 2 | 8 | 32, 0) and film.state["gear"] > 1, "the race has other options")
    return keep(game, "options", keys, film.until)


def watching(game, folder):
    """Write camera.json. Returns its length in seconds."""
    steps = (BOOT+[(0, 30)]+press(UP, rest=20)+press(SPACE, rest=25)+press(DOWN, 2, 8)+press(RIGHT, 2, 25)+press(PAUSE, rest=15) +
             press(UP, 3, 6)+press(SPACE, rest=25)+[(SPACE, 3)])
    # From the bumper to the far camera, and to the close one. The pause has the options too, and the camera is their third row.
    other = (press(PAUSE)+press(DOWN, 2, 5)+press(SPACE)+press(DOWN, 2, 5)+press(RIGHT, rest=25)+press(PAUSE, rest=9) +
             [(PAUSE, 3), (0, 1)])
    keys, began, drive = race(game, folder, steps, int(game.courses[0]["name"]), WATCHED_S,
                              during=[(second, other) for second in PAUSES_S])
    film = repeat(game, folder, keys, began+1e6*WATCHED_S, drive)
    require(film.state["view"] == 1, "the race ends with another camera")
    return keep(game, "camera", keys, film.until)


def bend(pressed, after):
    """When the test driver begins to steer for long, in seconds. pressed has the keys of a race, picture by picture."""
    ways = [bool(keys & LEFT)-bool(keys & RIGHT) for keys in pressed]
    return next((n/30 for n in range(30*after, len(ways)-30) if abs(sum(ways[n:n+30])) >= 20), after)


def pressing(game, folder):
    """Write controls.json. Returns its length in seconds."""
    # From below to the options, and there to the controls. Their last rows are these four.
    steps = (BOOT+[(0, 30)]+press(UP, rest=20)+press(SPACE, rest=20)+press(DOWN, 7, 6)+press(SPACE, rest=30)+press(UP, 4, 12) +
             [(0, 20)]+press(PAUSE, rest=15)*2+press(UP, 3, 6)+press(SPACE, rest=25)+[(SPACE, 3)])
    number, last = int(game.courses[0]["name"]), KEYED_S-4
    (folder/"plain").mkdir()
    *_, plain = race(game, folder/"plain", steps, number, KEYED_S)
    slide = min(bend(plain.pressed[-30*KEYED_S:], SLIDE_S), last-3)
    keys, began, drive = race(game, folder, steps, number, KEYED_S, during=[
        (BACK_S, [(BEHIND, 90), (0, 1)]), (EYES_S, press(CAMERA, 3, 60)), (BARE_S, press(DISPLAY, 2, 90)),
        (slide, [(HAND, 16), (0, 1)]), (last, [(BEHIND, 60), (0, 1)])])
    film = repeat(game, folder, keys, began+1e6*KEYED_S, drive)
    require(film.state["view"] == 0 and film.state["peak_slip"] > plain.state["peak_slip"], "the race has another camera at its end, or no slide")
    return keep(game, "controls", keys, film.until)


def choosing(game, folder):
    """Write quick.json and quick.sav. Returns the length of the tour in seconds."""
    # Of circuits, sprints, drag and drift races: starts, wins and style points. Then blown engines and metres.
    save = quiet(game, folder/"quick.sav", told=(14, 9, 12650, 8, 5, 7020, 6, 4, 2310, 5, 3, 0, 1, 61_840))
    # Down from the first row: four laps, one rival who is better, less traffic, and nobody catches up.
    steps = (BOOT+[(0, 30)]+press(UP, 4, 6)+press(SPACE, rest=35)+press(DOWN, 4, 7)+press(RIGHT, 3, 12)+press(DOWN, rest=7) +
             press(LEFT, 2, 14)+press(DOWN, rest=7)+press(RIGHT, rest=16)+press(DOWN, rest=7)+press(LEFT, 2, 14)+press(DOWN, rest=7) +
             press(RIGHT, rest=16)+press(DOWN, rest=12)+[(SPACE, 3)])
    # The options in the pause: the speed in mph, and among the instruments no map.
    stop = (press(PAUSE, rest=22)+press(DOWN, 2, 8)+press(SPACE, rest=22)+press(DOWN, rest=8)+press(SPACE, rest=16)+press(DOWN, 3, 6) +
            press(SPACE, rest=22)+press(DOWN, rest=8)+press(SPACE, rest=20)+press(PAUSE, 2, 12)+[(PAUSE, 3), (0, 1)])
    (folder/"race").mkdir()
    keys, began, _ = race(game, folder/"race", steps, int(game.courses[0]["name"]), QUICK_S, save, during=[(STOP_S, stop)])
    # To the left of the first event is the free run, and to the left of its first course the last one.
    course = (game.forward(SPRINT) or game.forward(CIRCUIT))[-1]
    steps = leaving(14)+press(DOWN, rest=10)+press(LEFT, rest=22)+press(DOWN, rest=10)+press(LEFT, rest=30)+press(UP, 2, 6)+[(SPACE, 3)]
    (folder/"free").mkdir()
    keys, began, drive = race(game, folder/"free", steps, int(game.courses[course]["name"]), LONE_S, save, keys,
                              round((began+QUICK_S*1e6-FIRST)*3/1e5)+1)
    repeat(game, folder, keys, began+1e6*LONE_S, drive, save)
    more, frame = schedule(leaving(14)+press(PAUSE, rest=14)+press(DOWN, 2, 6)+press(SPACE, rest=30)+press(LEFT, rest=100),
                           round((began+LONE_S*1e6-FIRST)*3/1e5)+1)
    keys += more
    film = run(game, folder, "end", keys, moment(frame)+30000, save)
    require(film.state["phase"] == 0 and film.told[0][0] == 14 and film.told[5] > 61_840, f"the film ends somewhere else: {film.told}")
    return keep_both(game, save, keys, film.until)


def dressing(game, folder):
    """Write paint.json. Returns its length in seconds."""
    page, steps, picks = Palette(game.read(game.looks["lba"], 1)), [], []
    # Where the cursor stops in each group, as shares of its cells. The car keeps the last one of a pearl paint, a tint and a light.
    for group, stops in ((0, (.1, .45, .8)), (1, (.2, .7)), (2, (.25, .6)), (WINDOWS, (.3, .7)), (NEON, (.25, .5, .8))):
        cells = [int(stop*page.cells(group)) for stop in stops if page.cells(group)]
        for cell in cells:
            steps += page.go(group, cell, lambda key, times: press(key, times, 4))+[(0, 18)]
        if cells and group >= 2:
            steps += press(SPACE, rest=12)
            picks.append((group, cells[-1]))
    steps = (BOOT+[(0, 30)]+press(UP, 3, 6)+press(SPACE, rest=25)+press(DOWN, 4, 6)+press(SPACE, rest=35)+hurried(steps)+[(0, 15)] +
             press(PAUSE, rest=25)+press(DOWN, len(game.below()))+press(SPACE, rest=20)+[(SPACE, 3), (0, 1)])
    keys, frame = schedule(steps)
    _, began = started(run(game, folder, "start", keys, moment(frame+COUNTDOWN+15)))
    keys += recorded(game.original/DRIVES[0], began, PAINTED_S)
    film = run(game, folder, "film", keys, began+1e6*PAINTED_S)
    require(film.records[LOOK] == page.look(*picks), "the car has another look")
    return keep(game, "paint", keys, film.until)


def tailoring(game, folder):
    """Write body.json. Returns its length in seconds."""
    rows, steps = game.wardrobe(0), []
    picks = [min(2, len(rows[0])-1)]
    for row in rows[1:]:
        # The plate turns until one sees the part. Try two of them and go back to the first one, or as many as there are.
        steps += [(0, 22)]+press(RIGHT, min(2, len(row)-1), 20)+press(LEFT, int(len(row) > 2), 16)+press(DOWN, rest=8)
        picks.append(min(1, len(row)-1))
    # Below all of these the page has the wide bodies. The race shows the second one, or the only one.
    steps += [(0, 22)]+press(RIGHT, picks[0], 40)
    steps = (BOOT+[(0, 30)]+press(UP, 3, 6)+press(SPACE, rest=30)+press(DOWN, 3, 6)+press(SPACE, rest=20)+hurried(steps)+[(0, 30)] +
             press(PAUSE, rest=25)+press(DOWN, 1+len(game.below()), 6)+press(SPACE, rest=20)+[(SPACE, 3), (0, 1)])
    keys, frame = schedule(steps)
    _, began = started(run(game, folder, "start", keys, moment(frame+COUNTDOWN+15)))
    keys += recorded(game.original/DRIVES[0], began, PAINTED_S)
    film = run(game, folder, "film", keys, began+1e6*PAINTED_S)
    require(film.blocks == game.shown(0, picks), "the car has other parts")
    return keep(game, "body", keys, film.until)


def detailing(game, folder):
    """Write details.json. Returns its length in seconds."""
    page, rows, steps, here = Palette(game.read(game.looks["lba"], 1)), game.wardrobe(0), [], 1
    for kind, most in (("spoiler", 3), ("rims", 1), ("exhaust", 1)):
        row = shapes.BLOCKS.index(kind)
        steps += press(DOWN, row-here, 5)+press(RIGHT, min(most, len(rows[row])-1), 20)
        here = row
    steps += press(PAUSE, rest=20)+press(DOWN, rest=8)+press(SPACE, rest=20)
    page.open()
    # Some colours of each part, as shares of what there is. It keeps the last one.
    for part, stops in enumerate(((.15, .1), (.3, .1), (.4, .2), (.2, 0)), 1):
        for stop in stops:
            steps += page.dye(part, 1+int(stop*page.colours(part)), lambda key, times=1: press(key, times, 3)) if page.colours(part) else []
            steps += [(0, 24)]
    steps = (BOOT+[(0, 30)]+press(UP, 3, 6)+press(SPACE, rest=30)+press(DOWN, rest=8)+press(RIGHT, min(1, game.cars[0]["tunes"]-1), 25) +
             press(DOWN, 2, 6)+press(SPACE, rest=20)+hurried(steps)+[(0, 30)]+press(PAUSE, rest=20)+press(DOWN, len(game.below()), 6) +
             press(SPACE, rest=20)+[(SPACE, 3)])
    keys, began, drive = race(game, folder, steps, int(game.courses[0]["name"]), PAINTED_S)
    film = repeat(game, folder, keys, began+1e6*PAINTED_S, drive)
    require(film.accents[0] == page.word() and film.blocks[RIM] == rows[RIM][min(1, len(rows[RIM])-1)][0], "the car has other details")
    return keep(game, "details", keys, film.until)


def decorating(game, folder):
    """Write vinyls.json. Returns its length in seconds."""
    (offers, _), inks = game.vinyls(0), len(looks.unpack(game.read(game.looks["lba"], game.looks["sectors"]))["inks"])
    kinds, sheet = list(dict.fromkeys(row["group"] for row in offers)), Sheet(offers)

    def show(rest):
        return lambda key, times=1: press(key, times, rest)

    # The first vinyl of some kinds, one after the other. Then two layers, each of a kind that most cars have.
    steps = sheet.pick(next(row for row in offers if row["group"] == kinds[min(6, len(kinds)-1)]), show(25))
    for layer, wish, shares in ((0, "LIGHTNING", (.75, .3)), (1, "STRIPES", (.2, .5))):
        steps += sheet.turn(layer, show(8)) if layer else []
        left = sheet.on_offer(skins.GROUPS.index(wish)) or sheet.on_offer()
        steps += sheet.pick(left[-1], show(8))+[(0, 20)]
        for i, share in list(enumerate(shares))[:left[-1]["inks"]]:
            steps += sheet.dye(i, int(share*inks), show(7))+[(0, 12)]
    steps += sheet.lower(show(35))
    steps = (BOOT+[(0, 30)]+press(UP, 3, 6)+press(SPACE, rest=30)+press(DOWN, 5, 6)+press(SPACE, rest=35)+hurried(steps) +
             press(PAUSE, rest=25)+press(DOWN, game.onward("vinyls"), 6)+press(SPACE, rest=20)+[(SPACE, 3), (0, 1)])
    keys, frame = schedule(steps)
    _, began = started(run(game, folder, "start", keys, moment(frame+COUNTDOWN+15)))
    keys += recorded(game.original/DRIVES[0], began, PAINTED_S)
    film = run(game, folder, "film", keys, began+1e6*PAINTED_S)
    require(film.layers[0] == sheet.words() and film.skin, "the car has other vinyls")
    return keep(game, "vinyls", keys, film.until)


def labelling(game, folder):
    """Write decals.json. Returns its length in seconds."""
    labels, steps = Labels(game, 0), []
    near = [labels.offered[i % len(labels.offered)] for i in (0, -1, 1, -2, 2, -3)]  # Few presses away from an empty place.

    def show(rest):
        return lambda key, times=1: press(key, times, rest)

    for i, zone in enumerate(labels.zones):
        steps += labels.turn(zone, show(14))+labels.arrange(zone == "right panel", show(14))
        for spot in range(min(3, labels.zones[zone][labels.layout(zone)])):
            steps += labels.place(spot, show(8))+labels.pick(near[(2*i+spot) % len(near)], False, show(10))+[(0, 15)]
    steps = (BOOT+[(0, 30)]+press(UP, 3, 6)+press(SPACE, rest=30)+press(DOWN, 6, 6)+press(SPACE, rest=35)+hurried(steps) +
             press(PAUSE, rest=25)+press(DOWN, game.onward("decals"), 6)+press(SPACE, rest=20)+[(SPACE, 3), (0, 1)])
    keys, frame = schedule(steps)
    _, began = started(run(game, folder, "start", keys, moment(frame+COUNTDOWN+15)))
    keys += recorded(game.original/DRIVES[0], began, PAINTED_S)
    film = run(game, folder, "film", keys, began+1e6*PAINTED_S)
    require(film.stickers[0] == labels.words() and film.skin, "the car has other stickers")
    return keep(game, "decals", keys, film.until)


def visitors(game, folder):
    """Write rivals.json. Returns its length in seconds."""
    begin = [*press(SPACE, rest=35), (SPACE, 3), (0, 1)]  # To the race page and into its race.
    keys, frame = schedule([*BOOT, (0, 30), *press(UP, 4, 6), *begin])
    first = run(game, folder, "start", keys, moment(frame+COUNTDOWN+15))
    # Each race begins as long after its key as the first one.
    began = started(first)[1]
    wait = began-moment(frame)
    keys += recorded(game.original/DRIVES[0], began, RIVALS_S)
    for _ in range(RIVALS-1):
        # Another SPACE has left the race before that one, so this page is open already.
        more, frame = schedule(leaving(10)[:-2]+begin, round((began+RIVALS_S*1e6-FIRST)*3/1e5)+1)
        began = moment(frame)+wait
        keys += more+recorded(game.original/DRIVES[0], began, RIVALS_S)
    film = run(game, folder, "film", keys, began+1e6*RIVALS_S)
    require(abs(started(film)[1]-began) < 1000 and film.rides != first.rides, "the last race is not another one")
    return keep(game, "rivals", keys, film.until)


def listening(game, folder):
    """Write sounds.json. Returns its length in seconds."""
    engines = game.groups()[2]
    other = next((i for i, engine in enumerate(engines) if engine != engines[0]), min(1, len(engines)-1))
    number, keys, frame = int(game.courses[0]["name"]), [], 0
    way = BOOT+[(0, 30)]+press(UP, 3, 6)
    for name, cars in (("one", 0), ("another", other)):
        # From the garage with the best parts that the car has.
        steps = (way+press(SPACE, rest=30)+press(RIGHT, cars, 35)+press(DOWN, rest=8)+press(RIGHT, game.cars[cars]["tunes"]-1, 12) +
                 press(UP, 2, 8)+press(SPACE, rest=30)+[(SPACE, 3)])
        (folder/name).mkdir()
        keys, began, drive = race(game, folder/name, steps, number, HEARD_S, None, keys, frame)
        frame = round((began+HEARD_S*1e6-FIRST)*3/1e5)+1
        way = leaving(12)+press(PAUSE, rest=10)+press(DOWN, rest=6)
    film = repeat(game, folder, keys, began+1e6*HEARD_S, drive)
    require(film.session["mesh_car"] == other and all(film.sounds), "the film has other sounds")
    return keep(game, "sounds", keys, film.until)


def playing(game, folder):
    """Write music.json. Returns its length in seconds."""
    course = game.forward(CIRCUIT)[:2][-1]
    # The list opens at the song that plays, the first one for the menu. Listen to the one behind it and to the last one for the
    # races, which may play everywhere then. After that turn the music down and up again.
    steps = (BOOT+[(0, 100)]+press(UP, rest=15)+press(SPACE, rest=15)+press(DOWN, 5, 8)+press(SPACE, rest=30)+press(DOWN, rest=15) +
             press(SPACE, rest=30)+press(DOWN, rest=10)+press(SPACE, rest=110)+press(UP, 2, 10)+press(SPACE, rest=110) +
             press(RIGHT, rest=40)+press(PAUSE, rest=15)+press(DOWN, rest=10)+press(LEFT, 4, 12)+press(RIGHT, 4, 12) +
             press(PAUSE, 2, 12)+press(UP, 3, 6)+press(SPACE, rest=20)+press(DOWN, 2, 6)+press(RIGHT, int(course > 0), 25) +
             press(UP, 2, 6)+[(SPACE, 3)])
    keys, began, drive = race(game, folder, steps, int(game.courses[course]["name"]), PLAYED_S)
    film = repeat(game, folder, keys, began+1e6*PLAYED_S, drive)
    require(film.song["song"] == 1 and any(film.tuned), "the film has another song")
    return keep(game, "music", keys, film.until)


def seen(film, most):
    """The steps for this movie up to its end, or for so many seconds."""
    frames = max(film["pictures"], film["sounds"]*songbank.SAMPLES*30//songbank.RATE)
    return [(0, frames+45)] if frames <= 30*most else [(0, 30*most+25)]+press(SPACE, rest=25)


def keep_both(game, save, keys, until):
    """Keep a tour with the save file that it begins with."""
    seconds = keep(game, save.stem, keys, until)
    shutil.copyfile(save, game.root/save.name)
    return seconds


def screening(game, folder):
    """Write movies.json and movies.sav. Returns the length of the tour in seconds."""
    films, intro, first, _ = game.films()
    story_too, save = bool(game.career["sectors"]), folder/"movies.sav"
    # The last one of those that play at the start is the largest.
    show, (longest, most) = max(intro-1, 0), SEEN_S
    steps = (BOOT+[(0, 30)]+press(UP, rest=15)+press(SPACE, rest=15)+press(DOWN, 6, 8)+press(SPACE, rest=30)+press(DOWN, show, 10) +
             press(SPACE, rest=0)+seen(films[show], longest)+press(DOWN, rest=10)+press(RIGHT, 2, 22)+press(PAUSE, 2, 12))
    if story_too:
        me = new_career(game)
        save_career(game, save, me, level=1, races=1, off=0)
        steps += press(UP, 4, 6)+press(SPACE, rest=45)+press(DOWN, len(me.opened()), 10)+press(SPACE, rest=0)
        steps += seen(films[first[0]-1], most) if first[0] else []
    else:
        quiet(game, save, 0)
    keys, frame = schedule([*steps, (0, 45)])
    film = run(game, folder, "film", keys, moment(frame)+30000, save)
    require(film.state["phase"] == 0 and film.filmed == (0, first[0] and story_too and 1 << first[0]-1) and
            film.career["live"] == story_too, f"the film ends somewhere else: {film.filmed} {film.career}")
    return keep_both(game, save, keys, film.until)


def prologue(game, folder):
    """Write prologue.json and prologue.sav. Returns the length of the tour in seconds."""
    me, save, movies = game.player(), quiet(game, folder/"prologue.sav", 0), bool(game.movies["sectors"])
    films, _, _, scenes = game.films() if movies else ((), 0, (), {})
    scene = [films[number-1] if number else None for number in scenes.get(0, (0, 0, 0))]
    course, most = me.events[0]["stages"][0][0], SEEN_S[1]
    steps = BOOT+[(0, 20)]+press(SPACE, rest=95)+[(SPACE, 3)]+(seen(scene[0], most) if scene[0] else [])
    keys, began, drive = race(game, folder, steps, course, LENT_S, save)
    until = began+1e6*LENT_S
    if drive.state["phase"] in RESULTS:
        # From the results to the cars.
        done, won = began+1e6*(COUNTDOWN/30+drive.state["elapsed"]/60), drive.career["state"] == RUN_WON
        shown = scene[1] if won else scene[2]
        more = [(0, 65)]+(press(SPACE, rest=40)+press(SPACE, rest=40))*(game.style["sectors"] > 0)+press(SPACE, rest=0)
        more += seen(shown, most) if shown else [(0, 45)]
        if won:
            me.begin(1)
            more += press(RIGHT, min(2, len(me.offered())-1), 40)
        more, frames = schedule(more)
        keys = [row for row in keys if row[0] < done]+[(done+us-FIRST+15000, value) for us, value in more]
        until = min(done+frames*1e5/3, 1e6*LONGEST_S)
        keys = [row for row in keys if row[0] < until]
    film = run(game, folder, "film", keys, until, save)
    require((film.career["live"], film.career["event"]) == (1, 0), f"the film shows another event: {film.career}")
    if drive.state["phase"] in RESULTS:
        got = car_and_cash(film)
        require((got["car"], got["cash"], got["races"]) == (0, me.cash, 1), f"the film ends with {got}")
    else:
        Loan(game).worn(game, film)
    return keep_both(game, save, keys, until)


def beginning(game, folder):
    """Write new-career.json and new-career.sav. Returns the length of the tour in seconds."""
    me, save = beginner(game, 1), folder/"new-career.sav"
    save_career(game, save, me, level=1, races=1)
    # The third car that the player can have, or the last one before it.
    cars = [car["name"] for car in game.cars if car["name"] in me.offered()][:3]
    me.choose(cars[-1])
    number = me.opened()[0]
    course = me.events[number]["stages"][0][0]
    steps = (BOOT+[(0, 30)]+press(SPACE, rest=45)+press(RIGHT, len(cars)-1, 45)+press(DOWN, rest=15)+press(SPACE, rest=60) +
             press(SPACE, rest=110)+[(SPACE, 3)])
    keys, began, drive = race(game, folder, steps, course, FIRST_S, save)
    film = repeat(game, folder, keys, began+1e6*FIRST_S, drive, save)
    require(film.career["event"] == number, "the film shows another event")
    return keep_both(game, save, keys, film.until)


def drag_night(me, offers=()):
    """Go on in the career until a drag race is on the map. Returns its number. offers are the looks for the car, see
    career.Career.groom()."""
    return reach(me, offers, lambda event: event["mode"] == "drag" and event["kind"] != story.TOURNAMENT)


def shopping(me, most=2):
    """Fit up to so many new parts, the best that the cash pays for. Returns the presses from the first part's row."""
    steps, row = [], 0
    for part in range(len(me.fitted)):
        levels = [level for other, level in me.missing() if other == part and me.prices[part][level-1] <= me.cash]
        if levels and most:
            steps += press(DOWN, part-row, 6)+[(0, 8)]+press(RIGHT, levels[-1]-me.fitted[part], 20)+press(SPACE, rest=40)
            me.buy(part, levels[-1])
            row, most = part, most-1
    return steps


def afterwards(me, seconds, scored=False):
    """From the results to the shop and up to two new parts, or fewer if there is no time for them. With style points, their
    page comes in between. The rows appear one after the other, or together if there is no time for that either.

    Returns the career with its new parts, the keys and the number of frames.
    """
    slow, fast = press(SPACE, rest=PAGE), press(SPACE, rest=45)+press(SPACE, rest=60)
    for most, page in ((2, slow), (1, slow), (0, slow), (0, fast)):
        buyer = deepcopy(me)
        way = [(0, 90)]+page*scored+press(SPACE, rest=40)+press(DOWN, len(me.opened()), 8)+[(0, 10)]+press(SPACE, rest=20)
        keys, frames = schedule(way+shopping(buyer, most)+[(0, 20)]+press(PAUSE, rest=30))
        if frames <= 30*seconds:
            break
    return buyer, keys, frames


def evening(game, folder, tries=3):
    """Write career-race.json and career-race.sav. Returns the length of the tour in seconds."""
    me, save = new_career(game), folder/"career-race.sav"
    cars = [car["name"] for car in game.cars]
    for attempt in range(tries):
        number, races = drag_night(me, game.offers(cars.index(me.car))), len(me.won)
        save_career(game, save, me, races=races)
        row = me.opened().index(number)
        steps = BOOT+[(0, 30)]+press(SPACE, rest=40)+press(DOWN, row, 10)+press(SPACE, rest=80)+[(SPACE, 3)]
        place = folder/str(attempt)
        place.mkdir()
        keys, began, drive = race(game, place, steps, me.events[number]["stages"][0][0], MILE_S, save)
        me.finish(number, 0, True)
        if drive.state["phase"] == RESULTS[0]:
            break
    else:
        raise ValueError("the test driver won none of the drag races")
    done = began+1e6*(COUNTDOWN/30+drive.state["elapsed"]/60)
    me, more, frames = afterwards(me, LONGEST_S-done/1e6, game.style["sectors"] > 0)
    keys = [row for row in keys if row[0] < done]+[(done+us-FIRST+15000, value) for us, value in more]
    until = done+frames*1e5/3
    film = run(game, folder, "film", keys, until, save)
    got = car_and_cash(film)
    require((got["cash"], got["earned"], got["wins"], got["fitted"]) ==
            (me.cash, me.earned, races+1, sum(level << 2*part for part, level in enumerate(me.fitted))),
            f"the tour ends with {got}")
    return keep_both(game, save, keys, until)


def rewarded(game, folder):
    """Write prizes.json and prizes.sav. Returns the length of the tour in seconds."""
    (me, car), save = owing(game, ("part", "body", "vinyls")), folder/"prizes.sav"
    prepare(me, game.offers(car))  # The race behind the prizes can ask for stars.
    save_career(game, save, me, level=1, races=len(me.won))
    steps = BOOT+[(0, 30)]+press(SPACE, rest=70)
    while me.owes() is not None:
        # The player looks at up to three, and keeps the last one of them. The vinyls show up one after the other.
        rows = gifts(game, me.events[me.owes()], car, me.coats)[:3]
        prize, number = rows[-1]
        steps += press(DOWN, len(rows)-1, 55)+[(0, 130 if prize[0] == "vinyls" else 10)]+press(SPACE, rest=70)
        me.take(prize, number)
    number = next(number for number in me.opened() if not me.lock(number))
    steps += press(DOWN, me.opened().index(number), 10)+press(SPACE, rest=70)+[(SPACE, 3)]
    keys, began, drive = race(game, folder, steps, me.events[number]["stages"][0][0], WON_S, save)
    film = repeat(game, folder, keys, began+1e6*WON_S, drive, save)
    require(film.career["event"] == number and film.prizes[1] == sum(1 << bit for bit in me.gained) and
            film.blocks == game.shown(car, [me.body, *(number for number, _ in me.coat)]), f"the film shows another car: {film.prizes}")
    return keep_both(game, save, keys, film.until)


def reading(game, folder):
    """Write papers.json and papers.sav. Returns the length of the tour in seconds."""
    (me, have, _, layers, labels), save = famous(game, 3), folder/"papers.sav"
    me.cash = 7_500
    save_career(game, save, me, level=1, races=len(me.won), layers=layers, labels=labels)
    # At first some tracks with their records. Behind them the options have the pages for the name and for the credits.
    steps = BOOT+[(0, 30)]+press(DOWN, rest=12)+press(SPACE, rest=20)+press(DOWN, 2, 6)+press(RIGHT, 2, 32)+press(PAUSE, rest=12)
    steps += press(DOWN, 3, 5)+press(SPACE, rest=15)+press(UP, 2, 8)+press(SPACE, 2, 15)+typed("NOVA", press=partial(press, rest=5))+[(0, 25)]
    steps += press(PAUSE, rest=12)+press(DOWN, rest=12)+press(SPACE, rest=30)+[(0, 70), (DOWN, 90), (0, 30)]+press(PAUSE, 2, 12)
    # The map of the career, with its rankings and its magazines below the shop.
    steps += press(DOWN, rest=12)+press(SPACE, rest=45)+press(DOWN, len(me.opened())+1, 6)+press(SPACE, rest=45)+press(RIGHT, papers.PAGES-1, 40)
    steps += press(PAUSE, rest=12)+press(DOWN, rest=12)+press(SPACE, rest=45)+press(DOWN, 3, 22)+press(UP, 3, 8)
    covers = [number for number, cover in enumerate(game.printed()["covers"]) if cover and number in have][:5]
    steps += press(SPACE, rest=75)+press(RIGHT, len(covers)-1, 72) if covers else []
    keys, frame = schedule([*steps, (0, 15)])
    film = run(game, folder, "film", keys, moment(frame)+30000, save)
    require(film.name == "NOVA" and film.issues[0] == bits(have)[0] and film.state["phase"] == 0,
            f"the film ends somewhere else: {film.name!r}, {film.issues}")
    return keep_both(game, save, keys, film.until)


def owner(game, me, place, name, look=None, layers=(0,)*skins.LAYERS, **facts):
    """The save page of a player whose car of the quick races is the one of the career, with the same looks or another one."""
    page = list(struct.unpack(f"<{RECORDS+EXTRAS}I", career_page(game, me, name=name, place=place, layers=layers, **facts)))
    car = [car["name"] for car in game.cars].index(me.car)
    page[CHOICE], page[LOOK+car] = car+1, page[DRESS] if look is None else look
    page[COAT+2*car:COAT+2*car+2] = page[SHELL:SHELL+2]
    page[RECORDS+1+skins.LAYERS*car:RECORDS+1+skins.LAYERS*(car+1)] = layers
    return struct.pack(f"<{len(page)}I", *page)


def gathering(game, folder):
    """Write players.json and players.sav. Returns the length of the tour in seconds."""
    (first, _, _, layers, labels), second, save = famous(game, 2), new_career(game), folder/"players.sav"
    for _ in range(2):
        next_win(second, game.offers([car["name"] for car in game.cars].index(second.car)))
    first.cash, second.cash = 7_500, 2_250
    paint = 1+2*len(looks.unpack(game.read(game.looks["lba"], game.looks["sectors"]))["paints"])//3
    pages = [owner(game, first, 0, "NOVA", layers=layers, labels=labels, level=1, races=len(first.won), score=12_650),
             owner(game, second, 1, "KIM", paint | 1 << 13, races=len(second.won), score=2_310)]
    save.write_bytes(saves.placed(game.manifest["save"], pages[0], [(1, pages[1])]))
    # The game asks who is here. The second player's car comes, and the map of the other career.
    steps = BOOT+[(0, 70)]+press(DOWN, rest=35)+press(RIGHT, rest=35)+press(LEFT, rest=25)+press(SPACE, rest=100)
    steps += press(SPACE, rest=70)+press(PAUSE, rest=20)
    # The options lead to the same page. A new player gives a name and starts from the beginning.
    steps += press(UP, rest=15)+press(SPACE, rest=25)+press(UP, 2, 10)+press(SPACE, rest=40)+press(DOWN, rest=25)
    steps += press(SPACE, rest=25)+typed("ZED", press=partial(press, rest=5))+[(0, 110)]
    keys, frame = schedule(steps)
    film = run(game, folder, "film", keys, moment(frame)+30000, save)
    require((film.name, film.place) == ("ZED", 2) and film.state["phase"] == 0, f"the film ends with another player: {film.name!r}")
    return keep_both(game, save, keys, film.until)


def scraping(game, folder):
    """Write sparks.json. Returns its length in seconds."""
    # The free run is to the left of the first event.
    steps = BOOT+[(0, 30)]+press(UP, 4, 6)+press(SPACE, rest=30)+press(DOWN, rest=12)+press(LEFT, rest=30)+press(UP, rest=20)+[(SPACE, 3)]
    first, second, last = SCRAPES_S
    keys, began, drive = race(game, folder, steps, int(game.courses[0]["name"]), SCRAPED_S, during=[
        (first, [(GAS | RIGHT, 62), (0, 1)]), (second, [(GAS | LEFT, 62), (0, 1)]), (last-3, [(CAMERA, 3), (0, 1)]),
        (last, [(GAS | RIGHT, 66), (0, 1)])])
    film = repeat(game, folder, keys, began+1e6*SCRAPED_S, drive)
    require(film.state["hits"] >= len(SCRAPES_S) and film.state["view"] == 1, f"{film.state['hits']} walls, view {film.state['view']}")
    return keep(game, "sparks", keys, film.until)


def smoking(game, folder):
    """Write smoke.json. Returns its length in seconds."""
    steps = BOOT+[(0, 30)]+press(UP, 4, 6)+press(SPACE, rest=45)+[(SPACE, 3)]
    number = int(game.courses[0]["name"])
    (folder/"plain").mkdir()
    *_, plain = race(game, folder/"plain", steps, number, SMOKED_S)
    first = bend(plain.pressed[-30*SMOKED_S:], 6)
    second = min(bend(plain.pressed[-30*SMOKED_S:], round(first)+7), SMOKED_S-4)
    keys, began, drive = race(game, folder, steps, number, SMOKED_S, during=[
        (0.4, [(NITRO, 14), (0, 8), (NITRO, 24), (0, 1)]), (first, [(HAND, 20), (0, 1)]), (first+3, [(BRAKE, 40), (0, 1)]),
        (second, [(HAND, 8), (HAND | BEHIND, 32), (BEHIND, 20), (0, 1)])])
    film = repeat(game, folder, keys, began+1e6*SMOKED_S, drive, peek=[FUMES])
    clouds, _, purges = struct.unpack("<3I", film.peeked[0])
    require(purges > 20 and clouds > 2*purges+40, f"{purges} pictures with a purge, {clouds} clouds")
    return keep(game, "smoke", keys, film.until)


def rushing(game, folder):
    """Write blur.json. Returns its length in seconds."""
    # On the first strip, or on the first course where there is none. Behind the switch for the blur, the page of the instruments only
    # has the row for the cameras at a jump.
    strips = game.forward(DRAG)
    steps = (BOOT+[(0, 30)]+press(UP, 4, 6)+press(SPACE, rest=35)+press(DOWN, rest=12)+press(RIGHT, DRAG if strips else 0, 12) +
             press(UP, rest=18)+[(SPACE, 3)])
    switch = (press(PAUSE, rest=20)+press(DOWN, 2, 6)+press(SPACE, rest=16)+press(DOWN, 4, 4)+press(SPACE, rest=16)+press(UP, 2, 10) +
              press(SPACE, rest=45)+press(SPACE, rest=40)+press(PAUSE, 2, 10)+[(PAUSE, 3), (0, 1)])
    number = int(game.courses[strips[0] if strips else 0]["name"])
    keys, began, drive = race(game, folder, steps, number, RUSHED_S, during=[(SHARP_S, switch)])
    film = repeat(game, folder, keys, began+1e6*RUSHED_S, drive, peek=[BLUR])
    require(any(film.peeked[0]) and not film.records[OPTIONS], f"no blur at {film.state['speed']} km/h, or other options")
    return keep(game, "blur", keys, film.until)


def heading(game, number):
    """Steps on the race page that lead to this course and start the race."""
    event, first = hub.event_of(number), 1000+number % 1000
    place = [game.courses[i]["name"] for i in game.forward(event)].index(str(first))
    return (press(DOWN, rest=10)+(press(RIGHT, event) if event < DRIFT else press(LEFT, FREE+1-event))+press(DOWN)+press(RIGHT, place) +
            (press(DOWN)+press(RIGHT)+press(UP) if number != first else [])+press(UP, 2, 8)+[(0, 12), (SPACE, 3)])


def climbing(game, folder):
    """Write hills.json. Returns its length in seconds."""
    # The nearest one of the steepest hills. A first drive that ends about there tells when the race comes to it.
    rows = climbs(game)
    metres, number = min((metres, number) for percent, metres, number in rows if 4*percent >= 3*max(rows)[0])
    steps = BOOT+[(0, 30)]+press(UP, 4, 6)+press(SPACE, rest=35)+heading(game, number)
    (folder/"way").mkdir()
    seconds = 6+metres/40
    *_, way = race(game, folder/"way", steps, number, seconds)
    seconds += max(0, metres+HILL_M-way.state["distance"]/256)/max(25, way.state["speed"]/3.6)+HILL_S
    keys, began, drive = race(game, folder, steps, number, seconds)
    film = repeat(game, folder, keys, began+1e6*seconds, drive)
    require(film.state["distance"] > 256*(metres+HILL_M), "the race does not come over the hill")
    return keep(game, "hills", keys, film.until, began/1e6)


def flying(game, folder):
    """Write jump.json. Returns its length in seconds."""
    # The last row of the instruments has the cameras.
    metres, number = leaps(game)[0]
    steps = (BOOT+[(0, 30)]+press(UP, rest=20)+press(SPACE, rest=25)+press(DOWN, 4, 5)+press(SPACE, rest=20)+press(DOWN, len(SHOWN)+1, 4) +
             press(RIGHT, rest=40)+press(PAUSE, 2, 12)+press(UP, 3, 6)+press(SPACE, rest=30)+heading(game, number))
    seconds = metres//25+11
    keys, began, drive = race(game, folder, steps, number, seconds)
    film = repeat(game, folder, keys, began+1e6*seconds, drive, peek=[JUMPED])
    _, jumps, watched, since, _ = struct.unpack("<5I", film.peeked[0])
    require(watched and film.records[OPTIONS] == WATCHING[1], f"{jumps} jumps, and {watched} pictures of them, options {film.records[OPTIONS]}")
    return keep(game, "jump", keys, film.until, (film.stamps[0]+since*1e5/3)/1e6-BEFORE_S)


def record(package, original, folder):
    """Write every tour that the package has the pages for. Returns the seconds of each, or why it has none."""
    game = Game(package, original)
    if not all((game.original/name).is_file() for name in DRIVES):
        return {}  # It was built with --skip-drives.
    drivers = (game.original/line.DRIVERS).is_dir()
    events, body = drivers and game.career["sectors"], game.cars[0]["shapes"]["sectors"]
    unique = {kind for event in game.player().events.values() for kind, _ in story.prizes(event)} if events else ()
    # What famous() needs.
    many = game.papers["sectors"] and game.cars[0]["vinyls"]["sectors"] and game.brands["sectors"] and game.style["sectors"]
    jobs = {name: job for name, (job, possible) in zip(TOURS, (
        (write, True), (choices, drivers), (watching, drivers), (pressing, drivers), (choosing, drivers), (dressing, game.looks["sectors"]),
        (tailoring, body), (detailing, drivers and game.looks["sectors"] and body),
        (decorating, game.cars[0]["vinyls"]["sectors"]), (labelling, "decals" in game.below()),
        (visitors, game.cast["sectors"]), (listening, drivers and game.sounds["sectors"]), (playing, drivers and game.songs["sectors"]),
        (screening, game.movies["sectors"]), (prologue, events), (beginning, events), (evening, events),
        (rewarded, body and len(unique) == 3),
        (reading, events and many), (gathering, events and many), (scraping, drivers), (smoking, drivers), (rushing, drivers),
        (flying, drivers and leaps(game)), (climbing, drivers and climbs(game))), strict=True) if possible}

    def tour(name):
        (folder/name).mkdir()
        try:
            return jobs[name](game, folder/name)
        except (OSError, ValueError, StopIteration, subprocess.SubprocessError) as error:
            # The game works without its film.
            return f"none: {error}"

    with ThreadPoolExecutor(3) as pool:
        return dict(zip(jobs, pool.map(tour, jobs)))
