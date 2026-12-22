# SPDX-License-Identifier: Apache-2.0
"""Write menu.json, a tour of the in-game menu: the garage, a race and the drift track.

Both drives are the ones that the v19 package recorded of itself. The tour
only moves them to the time at which the menu starts the race, so the car
takes the same line. The board's own clock says when that is.
"""
import json

from check_hub import (BOOT, COUNTDOWN, DOWN, DRIFT, FIRST, GAS, LEAD, LEFT, PAUSE, RIGHT, SPACE, UP, Game, Run, dump,
                       moment, require, schedule, started)
import line

DRIVES = ("race.json", "drift-track.json")
RACE_S, DRIFT_S = 13, 20  # Countdown and drive.


def press(key, times=1, rest=11):
    """Slow enough to follow in a film."""
    return [(key, 3), (0, rest)]*times


GARAGE = (BOOT+[(0, 30)]+press(DOWN)+press(SPACE, rest=30)+press(RIGHT, 2, 30)+press(LEFT, 2, 20) +
          press(DOWN, 2)+press(RIGHT, rest=25)+press(DOWN)+press(SPACE, rest=30)+[(SPACE, 3)])
AGAIN = (press(PAUSE, rest=25)+press(SPACE, rest=20)+press(UP, 4, 6)+press(RIGHT, 3, 15)+[(0, 20)]+press(DOWN, 4, 6) +
         [(SPACE, 3), (0, 1)])


def drive(path, began, seconds):
    """A recorded drive as it runs in a race that began at another time."""
    events = [(began+event["time_ns"]/1000-FIRST, event["value"]) for event in json.loads(path.read_bytes())["events"]]
    return [(us, value) for us, value in events if us < began+seconds*1e6]


def write(package, original, folder):
    """Returns the length of the tour in seconds."""
    game = Game(package, original)
    require(any(row["event"] == DRIFT for row in game.courses), "the tour needs the drift track")

    def run(events, frame, name):
        (folder/name).mkdir()
        result = Run(game.root, "nsfu.images.json", events, moment(frame)+30000, folder/name)
        require(not result.state["fault"] and result.session["magic"], f"the tour stops at its {name}")
        return result

    keys, frame = schedule(GARAGE)
    # The race must run before it tells when it began.
    _, began = started(run([*keys, (moment(frame)-15000, GAS)], frame+COUNTDOWN+15, "race"))
    keys += drive(game.original/DRIVES[0], began, RACE_S)
    frame = round((began+RACE_S*1e6-FIRST)*3/1e5)+1
    more, frame = schedule(AGAIN, frame)
    keys += more
    # The first picture of the new race program tells when it started.
    stop = frame+40
    result = run(keys, stop, "drift track")
    require(result.session["boots"] == 1 and result.state["phase"] == 1, "the drift track did not load")
    began = result.stamps[0]-LEAD
    keys += drive(game.original/DRIVES[1], began, DRIFT_S)
    dump(game.root/"menu.json", line.replay([(us/1000, value) for us, value in keys]))
    return round(began/1e6+DRIFT_S, 1)
