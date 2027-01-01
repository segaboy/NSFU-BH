# NSFU-BH

Race 20 cars on 52 courses, with circuits, sprints, drag and drift, one race at a time or through a career of 116 events, on BootHush's full IDEA-0002 board. The 40 processors on it come from old consoles and run the whole game, from the physics and the rivals to the picture and the sound. This independent, experimental port adapts [Michael Malura's re-nfsu](https://github.com/maluramichael/re-nfsu/tree/7587ed4545e868df5ebd21ecae57d0c695b1506e) to them. Electronic Arts and the upstream authors have not endorsed it. You need your own PC game data. Nothing in this source tree grants rights to retail data.

![A race from the last place to the front, on a wet street at night, beside BootHush's live monitor of processors and memories](docs/images/race.gif)

The pictures on this page show the port with its [made-up city](docs/demo.md) and invented
cars, parts and songs. With your own PC game data you get those of the game.

## Open in BootHush Desktop

Desktop identifies this checkout by [game.json](game.json). The [project
lock](project.lock.json) records the tested v19 engine and board. Cloning
gets you the source and synthetic test inputs. The full game requires your
own verified PC data and the **v19 engine** described below. Desktop
can manage the checkout even when that engine is unavailable.

From a BootHush source checkout with project support, run
`python -B sdk/project.py check <path-to-NSFU-BH>` to check the layout
without running project code. Then follow the [Windows build](#build-on-windows)
from the game directory. The Windows folder includes the dashboard, game
profiles and saved records. A [private cartridge](docs/cartridge.md)
can carry the stock RX7 on Market Street with its board and default race.

## Play 0.33.0

**One menu for the whole garage.** The package for board v22 starts in a menu.
It changes the track, the event, the car, its tune and its paint while the game
runs. A new track loads in under a second. See [the menu](docs/menu.md). The
v19 package with its launchers stays the regular game.

**All tracks of the PC game's quick race.** The menu has eight circuits, eight
sprints, six [drag strips](docs/drag.md) and eight [drift tracks](docs/events.md#drift-tracks).
All but the drift tracks also run in the other direction. That makes 52 courses,
each with its own records, and every car and tune can race on each of them.

**Race by your own rules.** Choose the laps, how many rivals there are and how good they
are, the traffic, and whether those who fall behind may catch up. Each kind of event keeps
its own choices. See [the race page](docs/menu.md#a-race-of-your-own).

**Drive alone.** Free Run has every circuit and every sprint without rivals, to learn the way
or to chase your best lap for as long as you like. See [Free Run](docs/events.md#free-run).

**Change your mind in the middle of a race.** The pause has all options inside: gears,
camera, volumes, keys, and a switch for each of the instruments. The race then goes on as if nothing had
been. See [the pause](docs/menu.md#the-pause).

**See what you have done.** The records end with a page that counts your races, wins, style
points and kilometres. See [the statistics](docs/menu.md#statistics).

| Laps, rivals, skill, traffic: your own race | The options in the middle of a race |
| --- | --- |
| ![The page of the race: four laps, one better rival, less traffic](docs/images/quick.gif) | ![A race stops, the pause opens the instruments, the map goes away, and the race goes on in mph](docs/images/pause.gif) |
| **Free Run: nobody else on the street** | **What you have done so far** |
| ![A sprint without rivals, with the time and the metres to go](docs/images/free-run.png) | ![Starts, wins and style points of each kind of race, and the distance](docs/images/statistics.png) |

**The career.** The menu begins with the PC game's career. Its first race is in a car on
loan that has it all: a wide body, parts, paint, vinyls, decals and neon. Win it, and the purse
pays for a car of your own, as it came from the factory. 115 more events with purses, tournaments
and time trials put parts and cars in the shop. See [the career](docs/career.md).

**Win what nobody sells.** Some events of the career give a unique part away: an engine, a
turbo or a gearbox on top of any level, a hood, a set of rims, a whole wide body, or new
vinyls. The car shows each of them while you choose. See [the prizes](docs/career.md#prizes).

**Get on the cover.** The magazines of the PC game write about you: after certain races, for
parts, looks and stars, and when you beat the record of a track on the hardest level. Your own car
stands on every cover, with the paint, vinyls and decals that it has now. Type your name, and the
rankings put it between those of the city's racers. See [the papers of the career](docs/papers.md).

| Pick a track, an event and a car | Win a career race for its purse and new parts |
| --- | --- |
| ![The page of the race with a map of the course](docs/images/menu.png) | ![The result of a won career race with its purse and what it unlocks](docs/images/career.png) |
| **Begin in a car on loan** | **Buy your own from the first purse** |
| ![The car on loan turns in the showroom beside the page of the first race](docs/images/loan.gif) | ![The first car to buy with its price, your cash and what it can do](docs/images/first-car.png) |
| **Win what nobody sells** | **A wide body, one of the prizes** |
| ![The car shows its new vinyls one after the other, then a unique hood and a unique set of rims, and keeps one of the two](docs/images/prizes.gif) | ![The car changes its exhaust, then gets a wide body, and the wheels stand further out](docs/images/wide-body.gif) |
| **Your own car on the covers** | **Your name in the rankings** |
| ![Three magazines open one after the other, each with the player's car on its cover](docs/images/magazines.gif) | ![Ten racers of the circuits, with the player in the fifth place](docs/images/rankings.png) |

**Share the game.** Up to eight players have a career, cars, records and options of their own. With
more than one, the game begins with the question who is here. See
[the players](docs/menu.md#players).

**Let sparks fly.** A car that rubs along a wall at speed sends a shower of them back from its
nose, its side or its tail, and a hard hit throws a burst. Their light is on the wall and in the wet
road. See [the sparks](docs/handling.md#sparks).

| Another player, another car | A wall at 130 km/h |
| --- | --- |
| ![A player is picked from the list, and their car takes the place of the one before](docs/images/players.gif) | ![The car leans on the wall, and bright sparks fly back along it](docs/images/sparks.gif) |

**Fly.** The streets are as steep as those of the PC game now. A fast car leaves the road over a
crest, and some streets end at a ramp and go on behind a gap. Cameras at the roadside watch the
long jumps in slow motion, and the time in the air pays style points. See [hills and jumps](docs/jumps.md).

| A ramp, a gap and a camera at the roadside | Over the hills of HARBOR LANE |
| --- | --- |
| ![The car takes off from a ramp, and two cameras beside the street follow it across the gap in slow motion](docs/images/jump.gif) | ![The car climbs a steep street, leaves the road over its crest and comes down on the other side](docs/images/hills.gif) |

**Feel the speed.** From about 125 km/h on the city smears past you, and the faster you go, the
more it does. The cars and the end of the street stay sharp. SPEED BLUR in the options
turns it off. See [the blur](docs/city.md#the-blur-at-speed).

**Leave smoke behind.** Tyres smoke at the start, in a slide and under hard brakes, red in the
light of the tail lamps. The exhaust bangs with a flame when the engine comes up again, and the
nitrous hisses out of the hood if you let it off before GO. See [the smoke](docs/handling.md#smoke).

| 230 km/h on a drag strip | The same street with and without the blur |
| --- | --- |
| ![Houses, signs and barriers of a drag strip smear past a sharp blue car](docs/images/blur.gif) | ![A switch of the options makes the city sharp for a moment and blurs it again](docs/images/blur-switch.gif) |
| **A slide with the hand brake** | **Nitrous before GO** |
| ![White and red smoke behind a car that slides through a bend](docs/images/smoke.gif) | ![Two white jets rise from the hood while the countdown runs](docs/images/purge.gif) |

**Change the body.** The garage is a showroom now. The car turns in it and wears every
bumper, skirt, hood, roof scoop, spoiler, light, rim and exhaust that the PC game has
for it, or a wide body in one piece. It keeps them in the race. See [the body parts](docs/bodywork.md).

**Paint your car.** The garage has every paint of the PC game in gloss, metallic and
pearl, its window tints and its neon lights. The spoiler, the rims, the exhaust and the brake
calipers can have a colour of their own. The car wears what you point at. See
[the colours](docs/looks.md).

**Put vinyls on it.** Up to four of the PC game's vinyls lie on top of each other, each in
the colours that you pick, and the car wears them in the race. See
[the vinyls](docs/vinyls.md).

**Wear the names of the makers.** The doors, wings, windows and hood have up to 26 places
for the decals of the PC game's tuning makers, in white or black. See
[the decals](docs/decals.md).

| Paint, windows and neon lights | Bumpers, spoilers, lights and rims |
| --- | --- |
| ![The car on the turntable changes its paint, its windows and its neon light](docs/images/paint.gif) | ![The car on the turntable gets a spoiler, other lights and other rims](docs/images/body.gif) |
| **Vinyls, each in your colours** | **Decals of the makers** |
| ![The car gets stripes, flames and lightning in several colours](docs/images/vinyls.gif) | ![Names of makers on the door and the panel behind it](docs/images/decals.png) |
| **A colour for the rims, the spoiler, the exhaust and the calipers** | **All of it in a race** |
| ![The spoiler, the rims, the exhaust and the calipers change their colours one after the other](docs/images/details.gif) | ![The car with its painted parts on a wet street, seen from behind](docs/images/details.png) |

**Everyone brings their own car.** The rivals drive the cars that they have in the PC
game, with their body parts, paint, vinyls and neon lights, and its taxis, vans and
pickups share the road. Every race has others. See [rivals and traffic](docs/rivals.md).

**Hear the engine.** The Dreamcast's sound chip plays the recordings of the PC game. Every
car has its engine, which follows the pedal and changes with its parts. Tyres, wind, nitrous,
crashes and the cars beside you sound from their side. See [the sounds](docs/sounds.md).

**Play the songs.** All 26 songs of the PC game come from the disc, some in the menu and some
in the races, and each one shows its name. A page of the options says where each song plays
and how loud everything is, or brings back Grid Lights. See [the songs](docs/songs.md).

| Rivals in cars of their own | The list of songs |
| --- | --- |
| ![Three rivals with other bodies, paint and vinyls just after the start](docs/images/rivals.png) | ![Each song plays in the menu, in the races, everywhere or never](docs/images/songs.png) |

**Watch the movies.** The movies of the PC game play when it starts, in the career, and from a
list in the options, where each one can be turned off. The PlayStation's motion decoder draws
them, as it does in the games of its own console. See [the movies](docs/movies.md).

| The view from the bumper | One of the made-up movies |
| --- | --- |
| ![The camera at the bumper passes an orange car on a wet street](docs/images/bumper.gif) | ![A movie with its title fills the picture while the motion decoder leads the monitor beside it](docs/images/movies.gif) |

**Look back.** While **B** is down, the camera turns around and shows who follows you, with
their headlights on and the street behind the car. **Shift** pulls the hand brake for a
tight bend, **C** goes through the three cameras, and **Q** hides the instruments. See
[the keys](docs/menu.md#options) and [the hand brake](docs/handling.md#the-hand-brake).

| A look back at the rivals | Every action on the key that you like |
| --- | --- |
| ![The camera turns around: two rivals with their headlights on follow the player's car](docs/images/look-back.gif) | ![The page with a key for each of the twelve actions of a race](docs/images/controls.png) |

**Steer with a stick.** In a race from the menu a gamepad steers, accelerates and brakes in
fine steps. It shakes with every hit, slide and gear. See
[the handling](docs/handling.md#a-stick-and-two-triggers).

**Drive with style.** Clean sections, close passes, slides and drifts earn style points, as
in the PC game. A page behind the results adds them up, a car with more looks gets more of
them, and in the career they unlock the vinyls. See [style points](docs/style.md).

**Fit every part on its own.** The garage has a level for each of nine parts, from
the engine to the brakes, and shows at once what it does for the car. The
suspension now counts too.

**Options.** Shift by hand, read the speed in mph, follow the car from closer behind
or ride at its bumper, switch any instrument or a gamepad's vibration off,
and give every action the key you like. See [the options page](docs/menu.md#options).

**A barrier no longer steers for you.** A car that leans on it outside a bend
stays there and loses speed until you steer off. Holding the throttle all the
way now seldom wins a Club race.

**Nitrous has a flame.** It is short and bright, with a blue light on the wet
road below it.

**The car has weight and tyres.** Its own weight, tyres, driveline and brakes
decide how it corners, slides and stops. Brake before a bend, turn in early
and get back on the throttle on the way out. Going in too fast ends at the
barrier. A hit now turns the car, and rubbing along costs speed. See
[handling](docs/handling.md).

**Rivals drive your class of car.** A tuned car meets tuned rivals. Club takes
the bends gently. Pro drives close to the limit of the tyres.

**Buildings show their pictures as large as the PC game does.** Bricks, windows and
shop signs beside the street used to be stretched over eight metres or more. Lit
windows and neon tubes now shine on the wall that they belong to. The pictures load
while the car drives, so they have almost four times as many pixels as in 0.17.0, and
rows of bricks stay straight beside the car. See
[the city](docs/city.md#pictures-loaded-on-the-way).

**The street has depth.** Barriers, marker posts and cabinets line the kerb.
Lamps light the road, the pavement and the building fronts. Lane lines stay
straight in the distance.

**Slides last as long as you hold them in the drift events.** Medals in Drift
Attack now take 3,000, 8,000 and 16,000 points.

The game reads the controls on every displayed frame. The
[engineering log](docs/engineering-log.md) has the measurements.

Open **Drag-NSFU-BH.cmd** for the stock RX7 on **14th and Vine Construction**, or
pick any strip, direction and car in the menu of board v22.
Build revs with **W** in the final countdown second. Aim for the green band
at launch. First gear engages automatically. Tap **Space** to shift up,
**S + Space** to shift down and **A** or **D** to move one lane. Hold **F**
with the throttle for nitrous. The right lane closes first. Watch the
lower-left strip and move early. A hard collision or a blown engine ends
the run. **R** retries, **E** pauses and **F** while paused switches between
Club and Pro for the next start. The two presets keep separate best times.
See [Drag](docs/drag.md) for gamepad controls, shift grades and conversion limits.

Nitrous now stretches streetlights and their wet reflections in the
forward view. The ARM60 projects each source using the road camera and
the PS1 GPU blends the trails underneath the PowerVR2 cars.

![A perfect shift on the drag strip, with the shift band at the top and the lanes at the lower left](docs/images/drag.png)

### Drift and Knockout

![A slide through a corner of the drift yard](docs/images/drift.gif)

Open **Drift-Track-NSFU-BH.cmd** to race the stock RX7 on Drift Track 2.
Hold **W** to build speed. Above 80 km/h, hold **S** with **A** or **D** for
about a quarter second, then change to **W** and keep the steering key held.
The slide lasts until you let go. The opposite key swings the car over into
the next one. Keep moving forward and straighten out to bank the slide. The four scoring zones advance the
Focus, Civic and Eclipse scores. On this course the RX7 has the road to itself.
The menu of board v22 has all eight drift tracks for every car.

**Knockout-NSFU-BH.cmd** starts a four-car Lap Knockout. Third across the line
at the end of lap one eliminates fourth. The next lap cuts the field to two.
The first survivor home on lap three wins. **Drift-NSFU-BH.cmd** starts
the port's separate 60-second Drift Attack on Market Street with traffic.

In a circuit or garage race press **E**, then **Space** to cycle between
Circuit, Drift Attack and Lap Knockout. **R** starts the selected event.
**E** resumes the previous run. Drift Track 2 and Drag have dedicated launchers.
See the [event notes](docs/events.md) for scoring and differences from the
PC game. The training fixture runs Circuit only.

### Circuit and instruments

![The race with BootHush's monitor of processors and memories on the right](docs/images/dashboard.png)

Start with **Play-NSFU-BH.cmd** or choose a car, track and tune in **Garage-NSFU-BH.cmd**. The steering strip shows the recent peak and changes color as the car slides. Two small graphs beside it follow driver inputs and chassis loads. Watch the brake and throttle lamps at the ends of the RPM strip and the bend arrows under the course name. Four short tones mark the start.

The [v19 board](docs/board-v19.md) keeps the 640 by 480 Dreamcast output and 16:9 client with its separate monitor. A ten-second drive produced a measured signal for **254 of 254** entries, including memory, helpers and subfunctions. The instrumented 30 Hz guest targets evenly spaced frames. The [engineering log](docs/engineering-log.md) distinguishes guest cadence, host throughput and video capture overhead.

### The v19 package

It holds the quick race, with a launcher for each kind of event. The Windows launchers open a portable `nsfu.bhm` beside the game. The game draws at 640 by 480 with a separate right-hand monitor. Every version stays in its own folder and keeps its own progress.

On Market Street, look for the recessed storefronts and illuminated corners beside the first pedestrian crossing. The Saturn VDP2 scrolls the distant towers independently of the Dreamcast sky. Colored shop lights reflect on the road. Turn into the first bend early at high speed. The car runs wider under power.

Start fourth behind a Skyline, an Eclipse and a Supra. They pick a line, overtake one another and defend gaps. Three civilian Golfs share the road. All seven cars use textured 3D models in the forward view, drawn by the Dreamcast PowerVR2. The mirror uses smaller sprites. Read the [field guide](docs/pack.md) and [model notes](docs/fleet.md). The build uses your PC game data for the car models, road materials, scenery, font, gauges and course map. Start on Market Street in the RX7, then try a different car and track in the garage. The [career](docs/career.md), the shop, the rivals' own cars, the recordings, the songs and the movies belong to the menu package on board v22. The Windows rendering engine is absent.

Open **Play-NSFU-BH.cmd** for a stock RX7. **Garage-NSFU-BH.cmd** selects one of 20 cars, eight circuits and four tune levels before boot. The independent **Start-NSFU-BH.cmd** shortcut can be renamed and moved on the same PC. It points to the installed folder. Keep that folder together. Run either quick-start command with `--check` to boot the actual guest for 300 ms without opening a window.

| Action | Keyboard | XInput slot 1 |
| --- | --- | --- |
| Accelerate / brake, then reverse | W / S or up / down | Right / left trigger or D-pad up / down |
| Steer | A / D or left / right | Stick or D-pad left / right |
| Nitrous while accelerating | F | A |
| Recover outside Drag | Space | B |
| Shift, with the manual gears of the menu's options | Right / left arrow | Right / left shoulder |
| Hand brake, in the menu package | Shift | X |
| Look back, in the menu package | B | Y |
| Next camera, in the menu package | C | Right stick pressed |
| Hide or show the instruments, in the menu package | Q | Left stick pressed |
| Pause or resume | E | Start |
| Choose Club or Pro while paused, then restart | F, then R | A, then Back |
| Change paint while paused | A or D | D-pad left or right |
| Select 1–3 laps for Circuit or Drift Track 2 | W or S while paused | D-pad up or down |
| Cycle road events while paused | Space | B |
| Start the selected event | R | Back |
| Show monitor, resize, change page | F2, F11, Page Up / Down | Keyboard only |

To try a [brake slide](docs/handling.md), turn into a right-hand bend at 100 km/h and hold **S + D** for about half a second. Change to **W + D** to hold the slide, then tap **A** to straighten out. Watch the chase camera and the slip bar. An amber arrow by the mirror indicates a car within 12 m. Red double arrows warn of very close or fast-closing traffic.

Pro raises the rivals' cornering, braking and top speed limits. A barrier on the outside of a bend holds the car and costs speed until you steer off it. The choice takes effect on restart and resets on exit. Once the start message clears, the mirror shows the road and any nearby cars behind you. Pause, results, a missed gate and a wrong-way warning suppress it.

In the races of the menu package the stick and the triggers of a controller work in [fine steps](docs/handling.md#a-stick-and-two-triggers). In menus and in the v19 package they are switches with a threshold. Release a button before pressing it again for a menu action. The game runs a bounded 30-minute guest session. Pause before leaving the window. Focus loss clears controls. The automated tests never poll a physical pad.

## Eight-circuit challenge

The records build keeps paint, selected lap count, wins and a best lap for each circuit in **Circuit.sav** beside Play. Close the game normally to save. Win on any course for a third paint option and win four different circuits for a fourth. The pause and result screens show eight boxes in track order. The underline marks the current track. Each box fills after a win in any car at any tune. This is an original quick-race challenge. It is apart from the career and does not import saves of the PC game. The one-kilobyte RAM slice and checksum are private to the package. All native game launchers share the save. The two drift modes store their own high scores. Each drift track keeps separate records for one, two and three laps, and each drag strip one time for Club and one for Pro. Checks and replays use clean RAM. If the battery file is damaged the emulator refuses to load it. Preserve a copy before moving it out of the folder for a fresh profile.

## What runs

The ARM60 runs 60 Hz fixed-point simulation. Every 1/30 second it polls the controls, takes two steps and requests a frame. The board workers and rival plans run on every second live frame. The SNES ST018 projects the road, scenery, three racing rivals and traffic. It fills six additional PowerVR2 lists while the ARM60 prepares the player. The ARM60 transforms and lights the player mesh, submits textured triangle strips to the Dreamcast tile accelerator and places Saturn VDP1 lights and exhaust at the projected mounts. The PS1 GPU draws the city, road, shadows, light streaks and HUD. PVR2 combines a scrolling RGB565 sky with a separate Saturn city plane, the keyed PS1 foreground, a depth-tested car layer and the VDP1 effects at **640x480**. The v17 renderer implements a limited polygon path and custom board compositing. See [the render pipeline](docs/ta.md). The ARM60 renders a second view while the ST018 projects the forward road. The Sega 32X VDP reads one of two 128 KiB framebuffer banks each racing frame. A board-specific keyed crop doubles the 128×28 mirror to 256×56 native pixels. It occupies the game image without changing the projection. Other graphics processors compute data consumed by the scene and HUD. The [RSP and TOM](docs/road-jobs.md) evaluate grades and bends to control headlight intensity and building visibility. They also provide closing warnings and traffic adjustments. COP2 processes bend lighting. BootHush schedules instructions, models devices and presents guest output. No host game engine computes live race results.

The default client and capture are **16:9**. The game occupies the left 75% at **4:3**. At 1920×1080 it uses 1440×1080 while the panel uses 480×1080. The overview pins the race CPU, scene CPU and Genesis bridge, ranks the remaining slots by measured recent activity, and reports active processors outside the visible page. CHG counts sampled changes, CMD counts commands. Memory bars measure distinct bytes loaded or written since boot. These are neither heap statistics nor CPU utilization. Host rates are unavailable in offline frames. Use the other pages for jobs, traffic and individual device information.

The original meshes, road, marker and vehicle parameters are reduced offline. Near scenery uses reduced textured panels positioned along the route. The distant skyline rearranges materials from the disc. See the [mesh notes](docs/mesh.md) and [city renderer](docs/city.md) for limitations and the CPU and GPU division of work. Three rivals and three recycling traffic vehicles share a route-relative road model. Contact uses the shortest gap around the circuit, with unwrapped progress for standings. Tight side-by-side contact is approximate. The original game's full physics, world geometry, speech and multiplayer remain incomplete. Its body parts, rivals, traffic, recordings, songs and movies are in the menu package only, and the career has [its differences](docs/career.md#differences-from-re-nfsu). The sound of the v19 package is guest synthesis. All 40 processor interfaces are present. All 254 entries showed activity in the recorded drive. Some models implement only the operations needed for these jobs. See the [v19 wiring audit](docs/board-v19.md) and [processor evidence](docs/processors.md).

## Build on Windows

Use CPython 3.11 or newer with lzma, zlib, NumPy and Pillow. Building guest firmware also requires Clang and LLD with an ARM target. Set BOOTHUSH_ARM_LLVM_BIN to LLVM-MinGW's bin directory if needed. Use fresh output directories outside the source tree.

### The v19 board

The port uses the v19 board in the main BootHush repository, checked out beside this one. It needs a revision that contains `9a9e5f70499e228ff438e6c9b896f7dcd221ed47`, and the board generator and runtime must come from the same checkout. The 0.13.0 to 0.15.0 packages were built from that revision itself, 0.16.0 and 0.17.0 from `c7f60d4`, which also has the media drive of board v20, 0.22.0 from `e9409c3`, which has board v21 and needs less of the host's time for the same results, and 0.23.0 from `03d7f9e`, which has board v22 and the motion decoder. Use the game's own packaged executable for play. Builds with no explicit revision continue to select v17 for compatibility with the published SDK. The following commands use the isolated Windows build and a fresh private destination.

```powershell
$workspace = (Get-Item ..)
if ($workspace.Name -eq 'Projects') { $workspace = $workspace.Parent }
$bh = (Resolve-Path "$workspace\boothush").Path
$exe = "$bh\out\windows\boothush.exe"
$local = "$workspace\Builds\org.segaboy.nsfu-bh"
$pkg = "$local\v19-training-01"
python -B -m unittest tests.test_machine.Packaging
python -B scripts/build.py --v19 --crew --ensemble --fixture --boothush $bh --exe $exe --out $pkg
python -B scripts/check_machine.py $pkg --boothush $bh
```

`--demo --records` in place of `--fixture` builds the complete four-car program with a [made-up city](docs/demo.md). It needs no game data either.

For the local eight-course build, use a new destination and the trusted 0.7 package with its converted art cache.

```powershell
$old = "$local\NSFU-BH-0.7.0"
$pkg = "$local\v19-game-01"
# Set $data to the verified PC data directory. It supplies the weight, tyres
# and brakes of each car, the streets, Drift Track 2 and Drag.
python -B scripts/build.py --v19 --crew --ensemble --records --reuse $old --chassis $data --scenery $data --boothush $bh --exe $exe --out $pkg
python -B scripts/garage.py --reuse $old --chassis $data --scenery $data --package $pkg --boothush $bh
python -B scripts/drift_course.py --package $pkg --data $data --boothush $bh
python -B scripts/drag_course.py --package $pkg --data $data --boothush $bh
python -B scripts/check_track.py $pkg
python -B scripts/check_input.py $pkg
python -B scripts/check_drag.py $pkg
python -B scripts/check_drag.py $pkg --case heat
python -B scripts/check_drag.py $pkg --case barrier
python -B scripts/check_machine.py $pkg --boothush $bh
python -B scripts/qualify.py $pkg "$local\verify-v19" --launch-only
```

A fresh build can replace `--reuse $old --chassis $data --scenery $data` with `--data $data` in both commands. The v19 revision recompiles the race program for each course. `scripts/upgrade.py` preserves an existing v17 guest and cannot add the new display operations.

### The v22 board

Board v20 added a media drive, v21 a sample player, the Dreamcast's sound chip with its 64 channels in stereo, and v22 a movie player, the PlayStation's motion decoder with its direct memory access. `scripts/hub.py` turns a finished v19 package with its garage into one game with an [in-game menu](docs/menu.md) for every track, event, car and tune. `scripts/courses.py` adds the sprints, the other drag strips and drift tracks, the other direction of every track that has one, and the [career](docs/career.md). `scripts/kits.py` adds the [body parts and rims](docs/bodywork.md) of every car, `scripts/rivals.py` the [rivals and the traffic](docs/rivals.md), `scripts/vinyls.py` and `scripts/decals.py` the [vinyls](docs/vinyls.md) and the [decals](docs/decals.md), `scripts/sounds.py` the [recordings](docs/sounds.md), `scripts/songs.py` the [songs](docs/songs.md), and `scripts/movies.py` the [movies](docs/movies.md), for which it needs FFmpeg. The v19 package stays the regular game. Board v22 needs BootHush revision `03d7f9e` or newer. See its [wiring audit](docs/board-v22.md).

```powershell
python -B scripts/courses.py --package $pkg --data $data --boothush $bh
python -B scripts/kits.py --package $pkg --data $data
python -B scripts/rivals.py --package $pkg --data $data
python -B scripts/vinyls.py --package $pkg --data $data
python -B scripts/decals.py --package $pkg --data $data
python -B scripts/sounds.py --package $pkg --data $data
python -B scripts/songs.py --package $pkg --data $data
python -B scripts/movies.py --package $pkg --data $data
python -B scripts/papers.py --package $pkg --data $data
python -B scripts/hub.py --package $pkg --out "$local\menu-01" --boothush $bh --exe $exe
python -B scripts/check_hub.py "$local\menu-01" --original $pkg
python -B scripts/check_courses.py $pkg --menu "$local\menu-01" --jobs 4
```

`build.py --v20 --fixture` makes a smaller test program with a main menu and three [training courses](docs/disc.md).

### Historical v17 builds

Use the [BootHush source](https://github.com/segaboy/boothush) at revision `85d4fb19daec3a563374f2035815dc0c0e6ef8f9` or the corresponding Windows developer package. The package must include `bin/boothush.exe`, `sdk/boothush.py`, `boards` and third-party notices. The old port branch is no longer required. Run from this checkout. In these examples the extracted SDK is under the sibling BootHush checkout. Set `$sdk` to your own extracted directory if different.

```powershell
$workspace = (Get-Item ..)
if ($workspace.Name -eq 'Projects') { $workspace = $workspace.Parent }
$bh = (Resolve-Path "$workspace\boothush").Path
$sdk = "$bh\out\boothush-native-win64"
$local = "$workspace\Builds\org.segaboy.nsfu-bh"
$pkg = "$local\NSFU-BH-build-01"
```

### Upgrade a trusted local v17 build

This path reuses the existing converted guest programs, graphics, controls and garage. It checks the source inventory and each garage profile, generates new launchers and binds the same guest data through the SDK. It leaves the previous `Circuit.sav` in its original folder. The new package starts a separate profile. No compiler or disc access is required.

```powershell
$old = "$local\NSFU-BH-0.8.0"
python -B scripts/upgrade.py --package $old --boothush $sdk --out $pkg
python -B scripts/check_machine.py $pkg --boothush $sdk --previous $old
python -B scripts/qualify.py $pkg "$local\launch-01" --launch-only
```

### Build from source

The default guest is v17 with the full crew and ensemble. Use `--v11` for the old default. V10 to v16 builds need their historical locks and generated contracts from the source checkout. To use a compiled source tree, pass `--boothush $bh --exe "$bh\out\windows\boothush.exe"` to the builder and `--boothush $bh` to the garage. `BOOTHUSH_ROOT` and `NSFU_EXE` set the dependency and CLI defaults. The [machine notes](docs/machine.md) cover the SDK, command-line player and embedded C host.

```powershell
python -B scripts/build.py --fixture --boothush $sdk --out "$local\training-01"
python -B scripts/check_machine.py "$local\training-01" --boothush $sdk
```

For your own verified PC game data, use the following commands with a new `$pkg`.

```powershell
python -B scripts/import_media.py --iso ..\NFSUNDERGROUND.ISO --cache "$local\media"
python -B scripts/build.py --boothush $sdk --records --data "$local\media\data" --out $pkg
python -B scripts/garage.py --boothush $sdk --crew --data "$local\media\data" --package $pkg
python -B scripts/garage.py --package $pkg --audit
python -B scripts/check_machine.py $pkg --boothush $sdk
python -B scripts/qualify.py $pkg "$local\verify-01" --launch-only
```

The importer accepts the [verified ISO or an explicit existing data folder](docs/media.md). Keep installers, extracts, generated headers, populated packages, profiles, captures, evidence, logs and diagnostics private. No installer or bundled executable runs. The [garage](docs/garage.md) is optional. For the faster build run `python -B scripts/optimize.py --version 17 --data "$local\media\data" --out "$local\opt-01"` after building BootHush. Add `--exe "$local\opt-01\build\boothush.exe"` to the package build. Keep the whole package together and leave earlier versions in place. This requires LLVM-MinGW's profile runtime and llvm-profdata. With the data option, training uses a short private race. Omitting the data option trains on the original synthetic fixture, which intentionally omits the retail artwork and live mesh. For original synthetic data omit `--records` and replace the build's `--data PATH` with `--fixture` and skip both import and garage.

## Incremental build

The 0.8.0 build reused a trusted 0.7 garage and its converted headers. For this path replace the data argument to both build.py and garage.py with --reuse followed by the existing 0.7 package directory, and --chassis followed by the PC data directory. Without --chassis every car drives on the synthetic chassis. With --scenery and the PC data directory, the streets of all eight circuits are converted again. The previous package and its saved profile stay untouched. Without --scenery the streets come from the art-cache beside the old package, as an older converter left them. It must contain a unique converted skyline and city matching the old sector counts and instrument page. If a circuit has no such cache, its old textures and combined panorama remain in use with guest-generated building depth.

## Reproduce the tests

Use fresh private destinations. The race test adds a full win and loss. The duel drives one Pro win and needs the same ARM compiler as a build. The benchmark alternates activity collection on and off. Film requires FFmpeg and FFprobe on PATH. Every capture larger than 19,800,000 bytes also produces NSFU-BH-19.8MB.mp4 with the same frame count, resolution and AAC stream. A saved film uses the guest timeline and cannot establish interactive performance.

```powershell
$env:BOOTHUSH_ROOT = $bh
$env:NSFU_EXE = (Resolve-Path "$sdk/bin/boothush.exe").Path
$env:NSFU_TEST_V16 = $pkg
$env:NSFU_TEST_PACK = $pkg
$env:NSFU_ROAD_BOARD = "17"
$env:NSFU_TEST_GARAGE = $pkg
$env:NSFU_TEST_GARAGE_SAMPLE = "1"
$env:NSFU_TEST_DATA = "$local\media\data"
python -B -m unittest discover -s tests -v
python -B scripts/qualify.py $pkg "$local\race-01" --race --duel
python -B scripts/records.py $pkg --finish
python -B scripts/mirror.py --package $pkg --out "$local\rear-01"
python -B scripts/replay.py $pkg "$local\bench-01" --seconds 7.63 --benchmark 3
python -B scripts/replay.py $pkg "$local\capture-01" --film --seconds 15 --fps 30
python -B scripts/participation.py $pkg "$local\capture-01"
python -B scripts/layers.py $pkg "$local\layer-test-01"
```

Read the [engineering log](docs/engineering-log.md), [upstream map](docs/upstream.md), [conversion notes](docs/conversion.md), [worker protocols](docs/workers.md), [RSP evidence](docs/rsp.md) and [sound implementation](docs/music.md). The port changes the asset readers, simulation, AI, rendering, firmware, instrumentation and build process. Retain the upstream [LICENSE](LICENSE) and [NOTICE](NOTICE). BootHush, its bundled dependencies and all user-provided assets have separate terms. No Tideworks source, commercial game assets or compiled emulator binaries are distributed in this repository.
