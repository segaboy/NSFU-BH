# Drag on 14th and Vine Construction

Open **Drag-NSFU-BH.cmd** in a native v19 folder with the Drag profile.
The stock RX7 starts in the rightmost lane against three rivals. The first
car across the forward finish line wins. The shift grade affects acceleration.
The perfect-shift counter includes the launch, and it does not decide place.

## Driving the strip

During the countdown, watch the RPM bar. Apply throttle late enough to reach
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

The lower-left strip shows the four lanes, nearby cars, closed lanes and
the finish. The cyan arrow marks your position. A tap selects one adjacent
lane once the car reaches 2 m/s. Holding the control repeats every 0.4 s.
Allow time to move across. A closure checks where the car actually is,
even when the requested lane is clear. Space operates the transmission
throughout this event. To recover from a crash, restart with **R**.

## From the PC data to the guest

This profile adapts Michael Malura's [pinned re-nfsu source](https://github.com/maluramichael/re-nfsu/tree/7587ed4545e868df5ebd21ecae57d0c695b1506e/engine)
under [Apache-2.0](../LICENSE). See [NOTICE](../NOTICE) and the
[upstream notes](upstream.md). Source paths in the first column are
relative to that revision's `engine/` directory.

| Upstream | NSFU-BH | What changes on the board |
| --- | --- | --- |
| `assets/track_data.cpp`, `game/route.cpp` | [convert.py](../scripts/convert.py), [drag_course.py](../scripts/drag_course.py) | Validate the open 1201 path and its forward gates. Exclude staging and runoff. Project the straight strip onto 8 m sectors and use quarter and halfway splits. The timed distance rounds to a whole sector. |
| `physics/car_info.cpp`, `physics/vehicle.cpp`, `physics/dynamics_tables.h` | [powertrain.py](../scripts/powertrain.py), [drag_tuning.py](../scripts/drag_tuning.py) | Read the stock drivetrain and effective torque curve. Compute RPM targets and performance class before boot. Pass integer RPM and fixed-point wheel force to the guest. |
| `physics/drag_shift.cpp`, `game/drag_race.cpp` | [drag.h](../src/drag.h), [driving.h](../src/driving.h) | Grade the launch and upshifts, adjust thrust, accumulate heat and check retirement. Club and Pro use the first two human timing scales. |
| `game/drag_race.cpp`, `game/traffic.cpp` | [drag.h](../src/drag.h), [pack.h](../src/pack.h) | Use four fixed lanes, two measured closure intervals, three rivals and three moving civilian cars. Passed traffic stays behind. Finished vehicles leave the visible field. |
| `game/race_simulation.cpp` | [race.c](../src/race.c), [drag_hud.h](../src/drag_hud.h), [profile.h](../src/profile.h) | The ARM60 advances the event and sends the RPM band, lane display, barrier warnings and results to the PS1 GPU. Records-enabled packages keep separate Club and Pro best times. |

The converter reads the owner's PC track, collision polygons, city stream,
materials, car geometry and global car table. It checks the stock RX7
selection and shared source hashes against the base package. Two distinct
outer-lane barrier faces become distance ranges and lane masks. The guest
projects barricades onto the road and uses those same ranges for contact.
The course images, generated headers and tuning metadata stay private.

For a fresh stock RX7 v19 native build under `Builds/org.segaboy.nsfu-bh/`,
set `$pkg` to the package folder, `$data` to the original game data directory
and `$bh` to the compatible BootHush checkout. Run from the game source
directory. The first command checks conversion in temporary storage. The
second adds the profile to a build that does not already contain it.

~~~powershell
python -B scripts/drag_course.py --package $pkg --data $data --boothush $bh --convert-only
python -B scripts/drag_course.py --package $pkg --data $data --boothush $bh
~~~

The profile uses `DragCourse.images.json`. A Windows build with the Play
launcher also gets the Drag launcher. `DragCourse/course.json` records
conversion details. The separate `drag.json` replay supplies switch changes.
The guest calculates the race outcome.

## Timing and limits

Each 15 Hz input poll feeds four 60 Hz simulation steps. Only a new press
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
Rivals check adjacent lanes and braking room at 10 Hz. Their acceleration
and line choices use a simplified controller. They lack the full upstream
clutch, heat, nitrous and driver skill simulation. The guest starts three civilian
cars at fixed speeds, beginning 500 m down the road. The PC profile can
request up to ten. The board retains the six existing field drawing slots. The
strip has four continuous lane centres and a straight road projection.
It omits the extra left lane that ends near 800 m. The 1,609 m marker
interval becomes 201 sectors of 8 m, or 1,608 m. The full road
graph, free-body crashes, reverse courses, career events and other Drag
cars and tunes remain outside this profile.

## Verification

The tuning pass scans wheel torque in 50 RPM steps from halfway between
idle and redline. A taller gear must give strictly more wheel torque.
Without a crossing it uses redline minus 100 RPM. Top gear ends at redline.
The launch uses the transmission fraction and drive split. Performance
class comes from the net acceleration integral after resampling the
75-point acceleration table to 64 points and subtracting aerodynamic drag.

For all **20 stock cars**, a separate in-memory calculation using
single-precision arithmetic matched the converter's rounded launch RPM,
all gear targets and performance class. The four synthetic tuning tests
also passed. This comparison covers the offline calculations. It does
not measure wheel slip, elapsed race times, input latency or visual parity
with the PC game. The playable profile selects only the stock RX7.

Run the synthetic checks without game media from the game source directory.

~~~powershell
python -B -m unittest discover -s tests -p "test_drag*.py" -v
~~~

The course cases check open-path direction, marker bounds and barrier
selection. The C harness exercises shift edges, heat, nitrous, traffic
sensors, lane repeat, impacts and finish records on a synthetic strip.
It needs a host C compiler. The barrier tests need the art converter's
Python dependencies. Check the test output for skips.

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
