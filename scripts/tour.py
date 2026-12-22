# SPDX-License-Identifier: Apache-2.0
"""Write menu.json, a tour of the in-game menu: the garage, a race and the drift track.

Both drives are the ones that the v19 package recorded of itself. The tour
only moves them to the time at which the menu starts the race, so the car
takes the same line. The board's own clock says when that is.
"""
from check_hub import (BOOT, COUNTDOWN, DOWN, DRIFT, FIRST, GAS, LEAD, LEFT, PAUSE, RIGHT, SPACE, UP, Game, Run, dump,
                       moment, recorded, require, schedule, started)
import line

DRIVES = ("race.json", "drift-track.json")
RACE_S, DRIFT_S = 13, 20  # Countdown and drive.


def press(key, times=1, rest=11):
    """Slow enough to follow in a film."""
    return [(key, 3), (0, rest)]*times


GARAGE = (BOOT+[(0, 30)]+press(UP, 3, 6)+press(SPACE, rest=30)+press(RIGHT, 2, 30)+press(LEFT, 2, 20) +
          press(DOWN, 2, 6)+press(SPACE, rest=20)+press(DOWN, 2, 6)+press(RIGHT, 3, 15)+press(PAUSE, rest=15) +
          press(UP)+press(RIGHT, rest=15)+press(DOWN, 2, 6)+press(RIGHT, rest=20)+press(DOWN)+press(SPACE, rest=30) +
          [(SPACE, 3)])
TRACK = "1302"  # Where the drift drive was recorded.


def again(tracks):
    """From the race to the drift track that stands some places behind the first one."""
    return (press(PAUSE, rest=25)+press(SPACE, rest=20)+press(UP, 5, 6)+press(RIGHT, 3, 15)+[(0, 20)]+press(DOWN, rest=6) +
            press(RIGHT, tracks, 15)+press(DOWN, 4, 6)+[(SPACE, 3), (0, 1)])


def write(package, original, folder):
    """Returns the length of the tour in seconds."""
    game = Game(package, original)
    yards = [game.courses[i]["name"] for i in game.forward(DRIFT)]
    require(TRACK in yards, "the tour needs the drift track")

    def run(events, frame, name):
        (folder/name).mkdir()
        result = Run(game.root, "nsfu.images.json", events, moment(frame)+30000, folder/name)
        require(not result.state["fault"] and result.session["magic"], f"the tour stops at its {name}")
        return result

    keys, frame = schedule(GARAGE)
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
    dump(game.root/"menu.json", line.replay([(us/1000, value) for us, value in keys]))
    return round(began/1e6+DRIFT_S, 1)
