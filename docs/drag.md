# Drag strips

The in-game [menu](menu.md) has all six strips of the game, each in both
directions, for every car and every tune. A v19 folder with the Drag profile also
has **Drag-NSFU-BH.cmd**. It starts the stock RX7 on 14th and Vine
Construction, course 1201. The first car across the finish line wins. The
shift grade affects acceleration. The perfect-shift counter includes the
launch, and it does not decide place.

## Driving the strip

You start in the rightmost of four lanes against three rivals. During the
countdown, watch the RPM bar. Apply throttle late enough to reach
the green band as the countdown ends. Lift if the indicator goes red. First
gear engages automatically at the start. The AUTO GEAR readout shows the NES gearbox suggestion. From there, press and release
**Space** once per upshift. An early shift costs acceleration. Staying at
redline can blow the engine even if the car has stopped gaining speed.

| Action | Keyboard | XInput slot 1 |
| --- | --- | --- |
| Rev or accelerate | W or Up | Right trigger or D-pad up |
| Brake | S or Down | Left trigger or D-pad down |
| Request the next lane | A / D or Left / Right | Stick or D-pad left / right |
| Shift up | Space | B |
| Shift down | Hold brake and tap Space | Hold brake and tap B |
| Use nitrous in gear | Hold throttle and F | Hold throttle and A |
| Pause or resume | E | Start |
| Change the next race's difficulty while paused | F | A |
| Change paint while paused | A / D | D-pad left / right |
| Restart with the selected settings | R | Back |

In the menu package the right trigger works in fine steps, so it can hold the revs in the
green band. The stick asks for the next lane from half way on.

The lower-left strip shows the four lanes, nearby cars, closed lanes, walls
between lanes and the finish. The cyan arrow marks your position. A tap selects
one adjacent lane once the car reaches 2 m/s. Holding the control repeats
every 0.4 s. Allow time to move across. The car refuses a lane behind a wall
that it would reach within three quarters of a second. A closure checks where
the car actually is, even when the requested lane is clear. Space operates the
transmission throughout this event. To recover from a crash, restart with **R**.

## From the PC data to the guest

The strips adapt Michael Malura's [pinned re-nfsu source](https://github.com/maluramichael/re-nfsu/tree/7587ed4545e868df5ebd21ecae57d0c695b1506e/engine)
under [Apache-2.0](../LICENSE). See [NOTICE](../NOTICE) and the
[upstream notes](upstream.md). Source paths in the first column are
relative to that revision's `engine/` directory.

| Upstream | NSFU-BH | What changes on the board |
| --- | --- | --- |
| `assets/track_data.cpp`, `game/route.cpp`, `game/drag_lanes.cpp` | [convert.py](../scripts/convert.py), [strip.py](../scripts/strip.py) | Cut the open path at the start and finish markers of its direction. Follow four lanes of the game's road network from the start places on. The course runs in the middle of them, in 8 m sectors, with quarter and halfway splits. |
| `physics/car_info.cpp`, `physics/vehicle.cpp`, `physics/dynamics_tables.h` | [powertrain.py](../scripts/powertrain.py) | Read the drivetrain and effective torque curve at each tune level. Compute RPM targets and performance class before boot. They are part of the car's [tune image](garage.md). |
| `physics/drag_shift.cpp`, `game/drag_race.cpp` | [drag.h](../src/drag.h), [driving.h](../src/driving.h) | Grade the launch and upshifts, adjust thrust, accumulate heat and check retirement. Club and Pro use the first two human timing scales. |
| `game/drag_race.cpp`, `game/traffic.cpp` | [drag.h](../src/drag.h), [lanes.h](../src/lanes.h), [pack.h](../src/pack.h) | Use four lanes, measured closures and walls, three rivals and three slow cars. Passed traffic stays behind. Finished vehicles leave the visible field. |
| `game/race_simulation.cpp` | [race.c](../src/race.c), [drag_hud.h](../src/drag_hud.h), [profile.h](../src/profile.h) | The ARM60 advances the event and sends the RPM band, lane display, warnings and results to the PS1 GPU. Every strip and direction keeps a best time for Club and one for Pro. |

### Lanes and walls

A strip is an open street with other streets beside it, above it and below it.
`scripts/strip.py` measures what a car can use.

1. The four start places give the four lanes. From there on the converter
   follows the lanes of the road network, each time the ones that go on from the
   last. A lane that the network leaves out runs on beside its neighbour. Where
   one lane ends in another, the lanes on that side move over. Extra lanes that
   begin and end along the street stay unused.
2. The walls of the game's collision data that stand on this road become spans
   across the lanes, one for every 2 m.
3. A lane is closed where a wall leaves too little of it, and wherever a car
   cannot get into it any more. Two lanes are parted where a wall stands between
   them. A car needs 16 m of open road beside a lane to change into it.
4. The walls are coarser than what they stand for. If they leave no way through
   for half a car's width of 0.9 m, the converter tries 0.5 m and then 0.2 m.
5. Where the street is closed from side to side, the outer lanes go around on the
   streets beside it, and the inner ones end at the fence. The converter refuses a
   strip that stays blocked.

The guest projects barricades across closed lanes and concrete between parted
ones, and uses the same ranges for contact. The course images, generated
headers and metadata stay private.

### The dedicated launcher

For a fresh stock RX7 v19 native build under `Builds/org.segaboy.nsfu-bh/`,
set `$pkg` to the package folder, `$data` to the original game data directory
and `$bh` to the compatible BootHush checkout. Run from the game source
directory. The first command checks conversion in temporary storage. The
second adds the profile to a build that does not already contain it.
`scripts/courses.py` adds the other strips for the menu.

~~~powershell
python -B scripts/drag_course.py --package $pkg --data $data --boothush $bh --convert-only
python -B scripts/drag_course.py --package $pkg --data $data --boothush $bh
~~~

The profile uses `DragCourse.images.json`. A Windows build with the Play
launcher also gets the Drag launcher. `DragCourse/course.json` records
conversion details. The separate `drag.json` replay supplies switch changes.
The guest calculates the race outcome.

## Rivals and traffic

The rivals drive your own car with its tune, under your own rules. They have
its gearbox, its shift bonus and two seconds of nitrous, which they use from third
gear on. They give 96% throttle and shift up to 1,200 RPM early on Club and
up to 300 RPM early on Pro. Your launch decides how the dice fall, so the
same start brings the same race.

Ten times a second each rival looks 240 m ahead in its lane and in the lanes
beside it. It takes the one with more room and brakes for a car that it cannot
pass. Where a lane ends, the car behind lifts and lets the other one in. You go
first in a tie. Three slow cars roll along at 14, 16 and 18 m/s from 500, 825 and
1,150 m on, each in a lane that stays open until everybody has passed. Where racers
catch up with it, one of the lanes beside it is open too, with no wall in between.
If there is no such place, the slow car starts up to 300 m earlier or stays away.

`scripts/race_lab.py --event drag` races modelled drivers against them on
every strip. Each driver reacts and shifts as late or early as people of its kind do.

## Timing and limits

Each 30 Hz input poll feeds two 60 Hz simulation steps. Only a new press
can shift. The 30 Hz display target is independent of host throughput.
Club triples the class and gear window. Pro uses 1.5 times that window.
The green band starts 47.5% of a window before the target and ends 5%
after it. The guest grades these shifts as follows.

| RPM relative to target | Grade | Effect |
| --- | --- | --- |
| At least 95% of a window early | Short | No extra thrust |
| Less than 95% and more than 47.5% early | Good | Partial bonus |
| From 47.5% early through the target | Perfect | Strong bonus |
| Above target by less than 5% of the window | Perfect | Largest bonus |
| At least 5% late | Over rev | Reduced thrust after a late upshift beyond first |

The shift bonus runs down over half a second. Downshifting cancels it.
At or above redline, heat rises by 35 percentage points per second in
gear, with a brief exception for a successful launch. It falls by 10
points per second below redline. Above 70% the engine loses thrust.
More than one continuous second at or above 95% ends the run with
**BLOWN ENGINE**. Entering a closed lane or contacting a car with a
longitudinal speed difference of at least 35 m/s gives **TOTALLED**.
Either failure records a DNF and leaves the best time intact. Any completed
run can improve the time for its difficulty, even if a rival wins.

The collision test approximates the upstream impulse with relative speed.
Rivals know no heat. In the [career](career.md) their skill lies between Club and
Pro, and there can be fewer of them. The PC game can
request up to ten slow cars. The board retains the six existing field drawing
slots. The length of a strip rounds to whole sectors of 8 m, so 1,609 m become
1,608 m. Free-body crashes are not part of this event.

## Verification

The tuning pass scans wheel torque in 50 RPM steps from halfway between
idle and redline. A taller gear must give strictly more wheel torque.
Without a crossing it uses redline minus 100 RPM. Top gear ends at redline.
The launch uses the transmission fraction and drive split. Performance
class comes from the net acceleration integral after resampling the
75-point acceleration table to 64 points and subtracting aerodynamic drag.

For all **20 stock cars**, a separate in-memory calculation using
single-precision arithmetic matched the converter's rounded launch RPM,
all gear targets and performance class. This comparison covers the offline
calculations. It does not measure wheel slip, elapsed race times, input
latency or visual parity with the PC game.

Run the synthetic checks without game media from the game source directory.

~~~powershell
python -B -m unittest tests.test_strip tests.test_drag tests.test_drag_tuning -v
~~~

The strip cases convert a made-up street with bends, a lane that ends, an island,
closed lanes and a way around a closed street. The C harness exercises shift edges, heat, nitrous, rivals,
traffic, lane repeat, impacts and finish records on a synthetic strip.
It needs a host C compiler. Check the test output for skips.

For a private native replay, choose a fresh output folder in `$out`.

~~~powershell
python -B scripts/check_drag.py $pkg
python -B scripts/check_drag.py $pkg --case heat
python -B scripts/check_drag.py $pkg --case barrier
python -B scripts/replay.py $pkg "$out/drag" --input drag --seconds 40
~~~

The 160-byte event block at `0x187000` uses mode 4 for Drag.
`diagnostics/events.json` gives the word order. Words 25 through 39
report RPM, shift grade and counts, heat in units of 1/1200, consecutive
critical steps, retirement, top speed, lane and change count, launch
grade, cleared closures, best time, first rival finish and shift quality.
Time fields use 60 Hz steps. Lane indices start at zero in memory and
at one on the display. See the [engineering log](engineering-log.md)
for packaged runs and their limits.
