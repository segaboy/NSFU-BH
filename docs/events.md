# Race events on IDEA-0002 v19

| Native launcher | Start |
| --- | --- |
| Play-NSFU-BH.cmd | RX7 Circuit on Market Street |
| Garage-NSFU-BH.cmd | Selected car, route and tune |
| Knockout-NSFU-BH.cmd | Lap Knockout |
| Drift-NSFU-BH.cmd | Drift Attack |
| Drift-Track-NSFU-BH.cmd | RX7 on Drift Track 2 |

This is the pause of the v19 package. The menu of board v22 has [its own](menu.md#the-pause).

Pause with E, cycle road events with Space and start with R. E resumes
the current race. While driving, Space still recovers the car. In setup,
F changes difficulty, A/D selects paint, and W/S adjusts the lap count
for Circuit or Drift Track 2. The XInput equivalents are Start, B, Back,
A and the D-pad. Launchers support a hidden `--check` boot.

## Lap Knockout

The rule follows Michael Malura's pinned [Race implementation](https://github.com/maluramichael/re-nfsu/blob/7587ed4545e868df5ebd21ecae57d0c695b1506e/engine/game/race.cpp).
The four starters race three laps. At each lap boundary the next-to-last
survivor eliminates the last. Unwrapped progress sets the running order.
A retired rival keeps the final place, immediately loses collision and AI
interaction, blinks for two seconds, then vanishes. The local player sees
results immediately on elimination. Upstream can continue simulating
the rest of the field. A win counts toward the course challenge.

## Sprint

Four cars race from one end of a street to the other. The event is in the
[menu](menu.md) of board v22, and `scripts/courses.py` adds its courses. They
are the tracks 1102 to 1109 of the game, 2.9 to 8.2 km long, in both
directions. A chequered line crosses the road at the start and at the finish.
The display shows the metres to the finish instead of the laps, and the best
time of each sprint is kept.

The first car over the line wins, as on a circuit, and the race ends when the
player or all three rivals have finished. A rival behind the line slows down
and stops. Two splits at a third and two thirds of the way stand in for the
circuits' gates where a track has no markers of its own.

## Free Run

Every circuit and every sprint can be driven alone, to learn the way. The PC game has this
event too. The street is empty unless the player asks for [traffic](menu.md#a-race-of-your-own).

On a circuit the run has no end. Behind the line the street begins again, and the display
shows the number of the lap, the time in it, the last lap and the best one. A lap here counts for
the records of its circuit like any other. A sprint ends at its finish line with a time. There is no place, there
are no style points, and nobody wins.

## Reversed tracks

Circuits, Drift Attack, Lap Knockout and sprints also run in the other
direction. A reversed track is a course of its own, with its own number, best
lap and drift score: 2001 is 1001 backwards. The road, its walls, the lamps and
the buildings are converted once more for the drive in that direction.

## Drift tracks

The [menu](menu.md) has all eight drift tracks of the game, 1301 to 1308, for
every car. They are closed courses of 240 m to 1.2 km. Drift Track 2, number
1302, also has a launcher of its own with the stock RX7. The best score of
each track is kept for one, two and three laps.

The private converter reads the player's PC route, city stream, map, unmarked
pavement and the forward type-6 scoring polygons, two to four on each track. A
route uses its actual start line and two fallback split gates. The tracks have
no start line for the other direction, so they only run forward. Opponents score
when the player reaches the projected centre of each
zone. Reverse travel cannot farm points. The PC zone values vary with lap.
Three deterministic Club or Pro weights replace the full event, vehicle
and skill tables. Polygons are reduced to distances along the local road.
The skyline combines shared materials and the course texture set.

The ARM60 uses a fixed-point adaptation of the [upstream scorer](https://github.com/maluramichael/re-nfsu/blob/7587ed4545e868df5ebd21ecae57d0c695b1506e/engine/game/drift_scoring.cpp)
with class 0 for every car. Start a slide above 55 km/h at more than five
degrees of slip, on new forward ground. Sustain it above 45 km/h. Earn
more than 50 raw points over more than 0.1 seconds for a valid slide.
The raw rate follows speed squared and absolute slip. The multiplier can
rise to five. Straighten for just over 0.3 seconds to bank points. A wall
strike or recovery breaks the slide. Finishing settles a valid slide.
The [driving model](handling.md) uses looser tyres here. A quarter of a second
of brake and steering starts a slide of 10 to 20 degrees, and it lasts while
the key is held. The opposite key swings the car over and links two slides.
Per-wheel surface bonuses and original wheel-contact physics remain open.

## Drift Attack

An original 60-second side event uses the eight existing circuit profiles.
It uses the same looser tyres as the drift tracks. Brake and turn to break
traction and hold the key to keep sliding. Link slides by switching sides or
briefly regaining grip. The countdown and pause consume no time. Straighten for
1.2 seconds to bank, or finish the event with the chain intact. Touching
a barrier, colliding with traffic or recovering costs the pending chain.
Bronze, silver and gold require 3,000, 8,000 and 16,000 banked points. Up to
0.14.0 gold took 3,000, which nearly every drive reached. On made-up city
roads a modelled beginner now earns bronze on every second run, an average
driver bronze or silver and a strong one silver or gold.

## Engineering notes

All gameplay runs in guest firmware. The stock launch override at
`0x18f000` selects either timed Drift Attack or Knockout. The Track 2
profile carries its own program and geometry. The 164-word RaceBus keeps
its layout. The event inspection block lives at `0x187000`. The generated
`diagnostics/events.json` lists fields and mode IDs. Negative opponent
speed marks a hidden scene slot. The append-only 1 KiB battery page keeps
the previous 56 bytes of Circuit fields followed by eight timed scores and
three Track 2 scores. Existing installations and saves stay in their folders.

`race.json`, `drift.json` and `drift-track.json` hold one drive each as button
presses: the first minute of a Club race, a whole Drift Attack and a lap of
Drift Track 2. The builders record them on the finished package with the test
driver in `src/line.h`, which presses the same keys as a player. Fixed
presses would miss the bends after every handling change. `build.py
--skip-drives` leaves out the first two.

Run these checks from the game source directory with a private native build
in `$pkg` and a fresh output root in `$out`.

~~~powershell
python -B scripts/check_track.py $pkg
python -B scripts/check_drift.py $pkg
python -B scripts/replay.py $pkg "$out/track" --input drift-track --seconds 30 --film --fps 30
python -B scripts/participation.py $pkg "$out/track"
python -B scripts/replay.py $pkg "$out/knockout" --input knockout --seconds 10
~~~
