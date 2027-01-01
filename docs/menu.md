# In-game menu

The v19 game picks its car, circuit and event with a launcher, before the
board boots. On board v22 one boot holds the whole garage. The menu changes
the track, the event, the car, its tune and its paint while the game runs.
The v19 package and its launchers stay as they are.

## Play

The game starts in the menu. The player's own car cruises along the course
in memory behind it.

| Page | Choices |
| --- | --- |
| [Career](career.md) | The open events with their briefings, the shop, the [rankings and the magazines](papers.md). The first row of the menu, if the disc has a career |
| Race | Circuit, Drift Attack, Lap Knockout, Drift Track, Drag, [Sprint](events.md#sprint) or [Free Run](events.md#free-run), then the track, its direction and [the race itself](#a-race-of-your-own): laps, rivals and traffic. It shows the course map, its length, the player's best and the [record of the PC game](papers.md#play). The route leaves its start in gold |
| Garage | Car, tune and [colours](looks.md), with the measured top speed, acceleration, grip and stopping distance of that choice. The car turns in a showroom |
| Body and rims | Eleven kinds of [body parts](bodywork.md), from bumpers to a whole wide body. The car wears the one on display |
| Vinyls | Four layers of [vinyls](vinyls.md) in the colours of the player's choice |
| Decals | The names of makers on the windows, doors, panels and hood. See [the decals](decals.md) |
| Parts | A level from stock to 3 for the weight, suspension, engine, turbo, nitrous, ECU, gearbox, tires and brakes, and for all but the suspension a unique part on top. The four bars answer to each step. The garage then shows MY PARTS as the car's tune, and every car keeps its own |
| [Style points](style.md) | What a race paid for how it was driven. This page comes behind the results |
| Records | Best laps and times, drift scores and drag times. **A** and **D** turn the pages: circuits, sprints and [drag strips](drag.md), each forward and in reverse, and the drift tracks. The last page has the [statistics](#statistics) |
| Options | Manual gears, mph, three cameras, and a switch for each of the instruments. The [songs](songs.md), the volumes, the [movies](movies.md), the [players](#players) and the credits. See [below](#options) |

**W** and **S** pick a row, **A** and **D** change it, **Space** confirms and
**E** goes back. In a race **E** [pauses](#the-pause). Every car and tune races on every track. The drift
tracks have no other direction, because the game has no start line for it.

Records, looks, laps, the last car and all parts of each car are kept in **Circuit.sav** beside the
launcher, for each [player](#players). The file is larger than the one of a v19 package or of a menu before 0.31.0.
`saves.py` [carries an old one over](vinyls.md#memory), with its records and its career.

### A race of your own

As in the PC game each kind of event keeps its own choices. The save file has them, and a
race that nobody has changed is the one of the v19 package.

| Row | Choices | Not in |
| --- | --- | --- |
| Laps | 1 to 9 on a circuit, 1 to 3 on a drift track | Lap Knockout, which takes three, sprints, drag strips and Drift Attack, which lasts 60 seconds |
| Rivals | Three, two, one or none. A track only counts as won against three. Best times always count | Lap Knockout, which needs all three |
| Skill | Club, Semi Pro or Pro. Over two laps the best of three Semi Pro rivals is 5 percent faster than one of the Club, and a Pro 11 percent | |
| Traffic | None, light, medium or heavy, which are up to three civilian cars at a time | Drift tracks, which have none |
| Catch up | Rivals who fall behind drive harder, and those far ahead wait. Without it everyone drives as well as they can | Drag strips and drift tracks |

Drift Attack is a race against the clock beside three cars that do not score, and has no choices.
A free run has only the traffic, and begins without any.

### The pause

**E** stops a race. The menu there goes on with it, starts it again, opens the [options](#options)
or leaves the race. Starting again and leaving ask for a second **Space**. **E** goes on as well, and
**R** starts again at any time.

All options are there, and what they change holds at once: gears, camera, instruments, keys and
volumes. Only the list of movies has to wait for the main menu. The car moves to the right of these
pages, and the race goes on afterwards as if nothing had been.

### Statistics

The last page of the records counts every race that came to its end: starts, wins and
[style points](style.md) of circuits, sprints, drag and drift races, then all together, with the
share of wins and the cars that were totalled in drag races. A Lap Knockout is one of the circuits and a time
trial one of the sprints, as in the PC game. Drift Attack is an event of this port and does not
count, and a free run has nothing to win. The distance in kilometres or miles has all of them, and
also the races that the player has left.

## Build

The menu package is made from a finished v19 package with its garage. Drift
Track 2 and drag strip 1201 come from the profiles that have a launcher of their
own. Add them first if they should be in the menu.

`courses.py` adds 42 more courses: the eight sprints, the other direction of the
circuits and sprints, the other five drag strips, all six strips in reverse and
the other seven drift tracks. It reads the game data and draws their scenery,
so it takes a while. `--courses 1102 2001` picks some of them. `career.json` gets
the events, prices and texts of the [career](career.md). It needs every course.
`looks.json` gets the paints, window tints and neon lights of the [garage](looks.md),
and `style.json` the tables of the [style points](style.md).
`kits.py` then converts the [body parts and rims](bodywork.md) of all cars, `rivals.py`
the [cars of the rivals and the traffic](rivals.md), `vinyls.py` and `decals.py` the
[vinyls](vinyls.md) and the [decals](decals.md) for the player's car, `sounds.py` the
[recordings](sounds.md) for the sound chip, `songs.py` the [songs](songs.md),
`movies.py` the [movies](movies.md), and `papers.py` the [rankings, magazines and credits](papers.md).

It also records four drives of the test driver in `src/line.h`: `sprint.json` along
the shortest sprint, `lap.json`, a lap of the shortest circuit in reverse,
`strip.json`, the drag strip with the most closed lanes, and `slides.json`, a lap of
the shortest drift track.

`hub.py` copies converted images. It reads no game data.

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
```

`$bh` must be a BootHush revision with board v22, `03d7f9e` or newer.
A v19 package from before this menu has to be built again first.

`hub.py` also records 25 tours and prints how many seconds each one takes.

| Tour | What it shows |
| --- | --- |
| `menu` | The garage, 13 seconds of a race, the pause menu and 20 seconds of the drift track |
| `options` | Manual gears, mph, the close camera, the leader board off and the page with the keys, then a race with all that |
| `camera` | A race from the bumper, with a pause for each of the other two cameras |
| `controls` | The page with the keys, then a race with the last four: a look back, the three cameras, no instruments, a bend with the hand brake |
| `quick` | A race with other choices, with a pause whose options bring mph and take the map away. Then a free run on the last sprint and the statistics |
| `paint` | Paints of all three finishes, window tints and neon lights, then the race of the first tour with them |
| `body` | A part of each kind for the body, the car turned to each of them, then the same race with them |
| `details` | Another spoiler, other rims and another exhaust, then a paint of their own for each of them and for the calipers, and a race with all that |
| `vinyls` | A vinyl of each kind, other colours, four layers that change places, then the same race with them |
| `decals` | Decals in every zone of the car, then the same race with them |
| `rivals` | The beginning of a race four times, each time against [other cars](rivals.md) |
| `sounds` | The same race in two cars with different [engines](sounds.md) |
| `music` | The page for the sound, the list of the [songs](songs.md), and a race on another course with one of them |
| `movies` | The page of the [movies](movies.md) with one from its list, then the one of a career's shop |
| `prologue` | The first event of the [career](career.md) in the car on loan: its briefing, its movie and its race. If that ends within 47 seconds, also the purse, the movie for a win and the first cars |
| `new-career` | What comes next: the first car, the first event on the map and the beginning of its race |
| `career-race` | A drag race of a career that is under way, its purse, its style points and new parts from the shop |
| `prizes` | The unique parts that three events of a career have: one that drives the car, a part of its body and new vinyls. Then a race with them |
| `papers` | The records of three courses, a name for the player and the credits. Then the [rankings](papers.md) of a career that is under way, its magazines, and some of their covers |
| `players` | The question who is here, the car and the career of a second [player](#players), and a new one who starts from the beginning |
| `sparks` | A free run in which the car leans on both walls, at last from the close camera |
| `smoke` | A race with a purge before GO, [smoke](handling.md#smoke) behind the wheels of all cars at the start, and two slides with the hand brake, one of them with a look back |
| `blur` | The first drag strip, with the [blur of the city](city.md#the-blur-at-speed) at the speed of a long gear. A pause turns it off and on again |
| `jump` | The test driver on a course with a [gap](jumps.md), with the camera at the roadside. If that race is long, its film should begin shortly before the first jump |
| `hills` | The test driver on the circuit or sprint whose steep [hill](jumps.md) comes first, among those with the steepest ones |

The drives of the first tour are the ones in `race.json` and `drift-track.json` of
the v19 package, moved to the time at which the menu starts each race. `paint`, `body`,
`vinyls`, `decals` and `rivals` take their races from there too. In the others
the test driver races in a copy of the package first, and the tour repeats its
buttons. `hub.py` then plays the whole tour once more on the finished package.
`career-race` has to end with the right cash and parts on the save page, and `prizes` with
the right prizes on the car. The tours from `movies` to `players` and `quick`
begin with a saved game, which lies beside them and has their name. A v19 package that
was built with `--skip-drives` gets no tours. This films one with the dashboard:

```powershell
python -B scripts/replay.py "$local\menu-01" "$local\career-film" --input career-race --film --seconds 55 --fps 30
```

### Options

| Row | Choices |
| --- | --- |
| Gears | The car shifts, or you do with the right and left arrow keys (the shoulder buttons of a pad). The arrow keys then no longer steer. A lower gear waits until the engine can take it |
| Speed | km/h or mph, on the dial, in the garage and after a drag race |
| Camera | Far, close, which is 1.3 m nearer to the car and 0.5 m lower, or bumper, which looks from the car itself |
| Vibration | A gamepad with motors shakes with hits, the barrier, slides, the hand brake, nitrous and every gear, or stays still |
| Instruments | A page with [a switch for each of them](#instruments) |
| Sound | Songs, Grid Lights or no music, the list of the songs and five volumes. See [the songs](songs.md#play) |
| Movies | The list of all movies. Each one plays from here, and can be turned off. See [the movies](movies.md#play) |
| Controls | A key for each of the twelve actions of a race |
| Players | The list of [all players](#players), and a keyboard for their names |
| Credits | Who made all this |

On the controls page an action takes a key from another one, which gets the old
key in its place. So no action is ever without a key. **E** and **R** always
pause and start again, and the menus always read the usual keys. The [stick and the
triggers](handling.md#a-stick-and-two-triggers) of a gamepad belong to the usual keys for
steering, throttle and brake, so they go with these to another action.

The last four are as in the PC game. Only the board of this package has buttons for them:

| Action | Key | Gamepad | What it does |
| --- | --- | --- | --- |
| Hand brake | Shift | X | Locks the rear wheels. See [the handling](handling.md#the-hand-brake) |
| Look back | B | Y | Turns the camera around while the key is down. See [the city](city.md#the-look-back) |
| Camera | C | Right stick pressed | The next one of the three cameras, as in the options |
| Instruments | Q | Left stick pressed | Hides everything that lies over the picture of the race, or shows it again |

### Instruments

All but the last are switches of the PC game's pause menu. **Q** hides the instruments at once, and shows them again.

| Row | What goes away |
| --- | --- |
| Gauges | The dial with speed, gear and nitrous, the lamps and bars below the car, the brakes' heat, the display of a slide, and on a drag strip the scale for the gears and the engine's heat |
| Map | The course, or the lanes of a drag strip |
| Mirror | The view back above the road |
| Position | The player's place, and the skill of the rivals |
| Leader board | The names of all four with their distances, or their points on a drift track |
| Lap info | Laps or metres to go, the clock, the course's name with the bar below it, and the last and the best lap of a free run. The clock of a time trial stays |
| Splits | The gates and the time to the next one |
| Style points | Their sum and the news. They count all the same |
| Speed blur | The [blur of the city](city.md#the-blur-at-speed) at high speed. **Q** does not change that |
| Jump camera | The [camera at the roadside](jumps.md#play) for long jumps. It has four choices: off, rare, usual and often |

Warnings always come: a bend, the traffic, damage, the wrong way and a hot engine. So do the points
of a drift race, which are the race itself.

### Players

Up to eight people can share the game. Each has a career, cars, records, options and
[magazines](papers.md) of their own. The page lists them with the events that they have won:

| Row | **A** and **D** choose what **Space** does |
| --- | --- |
| The one who plays, in gold | Goes back to the menu, or opens a keyboard for the [name](papers.md#play) |
| Anybody else | Lets them play, or deletes them. That takes a second press |
| New player | Opens the keyboard. Nobody can have the name of somebody else |

As soon as there is a second player, the game begins with this page. The cursor is on the one who
played last, so one press of **Space** goes on.

### Where they are kept

The options are kept with the records. The v19 package has no page for them, but
it follows those in its save file, which is the first KiB of the one here. It does not
have the last four keys. If one of the first eight actions has such a key, it takes
the usual keys for all of them.

## How it works

Every garage, drift and drag race program contains the menu, `src/front.h`.
It is phase 0 of the race and uses the race's own renderer. Without a session
in RAM, as on v19, a program goes straight to its race.

`src/hub.h` describes everything that the programs, the loader and the disc
share.

| ARM60 RAM | Contents |
| --- | --- |
| `0x198000` | The save pages of all [players](#players), 4 KiB for each |
| `0x1a0000` | Save page of the one who plays. Its first KiB is the one of v19. The drive writes this page and those of the others to one file |
| `0x1a1000` | The mixer for the [vinyls](vinyls.md#memory) |
| `0x1a4800` | The table of the [style points](style.md#data) |
| `0x1a5800` | The makers of the [decals](decals.md#memory) |
| `0x1a9000` | The list of the vinyls for the car on display |
| `0x1b0000` | Loader, `src/loader.c` |
| `0x1b1000` | Session: the player's choices and what is in memory |
| `0x1b2000` | Catalogue of the disc |
| `0x1b8000`, `0x1bd800` | The tables of the [career](career.md#data) and of the [colours](looks.md#data) |
| `0x1be800` | The list of [body parts](bodywork.md#memory) of the car on display |
| `0x1bf800` | The list of the [rivals and the traffic](rivals.md#memory) |
| `0x1c0000` | Body and tunes of the car being fitted |
| `0x1c3000` | Two sectors of the car's table of parts |
| `0x1c5000`, `0x1c5800`, `0x1c6000` | The lists of the [sounds](sounds.md#memory), of the [songs](songs.md#memory) and of the [movies](movies.md#memory) |
| `0x1c7000` | Both programs of the ST018, for the street ahead and for the [look back](city.md#the-look-back) |
| `0x1d0000` | The rims of the player's car without their [paint](looks.md#data) |
| `0x1e0000`, `0x1e3000` | The [papers of the career](papers.md#memory) and the credits |

`NSFU-BH.disc` starts with the catalogue. Behind it lie whole sectors of 2 KiB
for each image. Equal images share their sectors.

**Another track** needs six parts: the race program, the sky, the road and
wall textures, the city geometry, the skyline and the
[pictures of the walls](city.md#pictures-loaded-on-the-way). The race program says that
it is loading and jumps to the loader. The loader skips the parts that are
already in memory, clears the race state and starts the new program. On the
made-up garage this takes 0.4 seconds between two pictures. After three failed
reads of a part it brings the old track back, and the menu shows the error. The
street program changes the wall textures while the car drives and keeps notes of
that beside the pictures, so these two parts always load together.

**Another player** needs the loader too. All programs know only the save page of the one who
plays. Those of the others rest in front of it. When somebody else takes over, the two pages change
places, and the race program starts once more. It reads the new page as if the power had just come
on, while everything else stays in memory. `src/players.h` has the rules.

**Another car** loads while the menu goes on. Its [blocks](bodywork.md#memory), or the
mesh of a car without them, go to the places in the PowerVR2's memory that the
current car does not use, and the menu then switches between
two pictures. Body and tune are copied to the addresses that every race
program reads. The gearbox job on the NES reads the shift points of the car
from its mapper RAM, so its ROM is the same for all cars.

**Other rivals** load while the page of a race is open, in the place of the six cars
that are in memory. See [their document](rivals.md).

**Parts.** Nine parts with four levels each make 262,144 tunes for one car, and the
unique parts on top of them 67 million, far too many for the disc. But a tune is a table
of words, and the parts change it in two groups that share only the weight.
`scripts/parts.py` stores one row for each of the 32,768 mixes of weight, engine, turbo,
ECU and gearbox, and one for each of the 2,048 mixes of weight, suspension, tires and
brakes. That is 16 MiB for each car. What a unique bottle adds stands in every row of the
first group. `src/parts.h` reads the two sectors with the rows it needs and puts
the tune together. With all parts at one level it equals the garage's tune of
that level, word for word. The smallest bottle of nitrous is always on board, as
in the PC game's quick race.

**Options.** Three words of the save page hold them, `src/options.h`, and three more those of the sound. The first is a
set of switches. The others have four bits for each action of a race, one word for the
first eight and one for the last four, which v19 does not have. Zero means
the game as it comes, so a save file from before changes nothing. The keys are
exchanged in one place, before the race reads them.

**Vibration.** `src/shake.h` writes one word for both motors in every picture in which they
turn: the heavy one for hits and the barrier, the light one for the rest. The board stops them
a quarter of a second after the last word. When which one turns is this port's choice.

`src/view.h` describes the cameras: height, distance and the few sizes that
the shadows, the spray and the light in front of the car take from them. The
choice travels with each frame, so the ST018, which draws the street and the other
cars, and the ARM60 always use the same one. The close camera is lower by the same
ratio as it is nearer. The wheels of the player's car then stay on their row.

The camera at the bumper is 1 m above the road and 0.6 m ahead of the middle of the
car, so the car in front is still 1.6 m away when the two touch. It turns with the car,
by seven pixels for each degree, while the others keep looking along the road. The
player's car, its shadow and its spray are not drawn, but its headlights are. As the
road begins much nearer to this lens, its strips are a metre long there, and half its width takes eight
tiles. The lamps fade within their last eight metres, because the GPU takes no corner
far outside the picture. The menu, the showroom and the results always show the car. The
v19 package does not have this camera. It takes the far or close one, whichever its save file names.

After the finish the camera falls back to 9.5 m behind the car and 3.7 m above the
road. The PowerVR2 draws the cars above every letter, and from there even a tall
roof stays below the last line of the results. The v19 package keeps its camera,
because its results end higher up.

A disc without a valid catalogue leaves the first race playable, without a
menu.

## Checks

`scripts/check_courses.py` lets the test driver race each course of the v19 package
to its finish line. The builders keep a race program with the driver for every one in
the folder `drivers`. No frame may come late. The place, the time and the hits show
whether a course can be driven at all.

```powershell
python -B scripts/check_courses.py $pkg --jobs 4 --courses 1202 1206 1207 1303
```

With `--menu` and the menu package it races each course again. The test driver goes through
the menu this time, and the race has the rivals, the traffic, the sounds and the songs of the
disc. It has to be the same race as in the v19 package, in its place, time, hits and points, and the
car has to [leave the road](jumps.md) equally often, at least once for each gap. Again no frame may come late. The last column shows how long the slowest frame took, and
which time 95 of 100 frames keep.

`scripts/check_hub.py` boots the package headlessly, replays keys and compares
the memories with the disc.

| Case | What must hold |
| --- | --- |
| another circuit, back again | All images of the chosen course are in memory, the field races, no picture is missing and none is late. In every case the wall textures are those that the street program has noted |
| another car | Mesh, body, tune and shift points belong to the car |
| drift attack, knockout, drift track, drag | The right event runs on the right course |
| last drift track, last drag | The same at the other end of the list, and for a strip in reverse |
| sprint, reverse | The same for an open street and for a circuit in the other direction |
| a lap, finish line | A finish changes the best time of its own course only, and the save file has it. These are the recorded drives of `courses.py`, so they need `--original` |
| own parts | A mix set by hand, with unique parts among them, arrives in the car. All parts at level 2 drive the same race as tune 2 of the v19 package |
| save file | The next boot brings back the car and its tune |
| paint, part paints, locked paint, neon light | See [the colours](looks.md#checks) |
| body parts, wide body, body shop | See [the body parts](bodywork.md#checks) |
| unique parts | Every prize of a small career ends on the car, in its tune and in the save file, and the race drives with it. The choice can wait, an event gives only one, and the next car has its own. A car without such a part gets none |
| vinyls | See [the vinyls](vinyls.md#checks) |
| decals, locked decals | See [the decals](decals.md#checks) |
| other cars | See [the rivals and the traffic](rivals.md#checks) |
| sounds | See [the sounds](sounds.md#checks) |
| music, sound page | See [the songs](songs.md#checks) |
| movies, story movies | See [the movies](movies.md#checks) |
| stick | A gamepad whose stick and triggers go all the way drives the same race as the keys, value by value. A part of the way takes the car less far |
| race options | One rival and one civilian car start on a circuit of five laps, and nobody catches up. A sprint has its own choices. A rival gets farther with every skill, and the save file has it all |
| free run | The test driver is alone on the street and drives over the line. The lap has its time, the street goes on, and the statistics get the road and nothing else. It needs `--original` |
| pause | A race goes on behind a pause as if nothing had been, value by value. A gear lever from there works at once, a volume and mph reach the save file, and a race only starts again when the player is sure |
| instruments | Each switch takes its instrument away, in two races with half of them each: there the picture is the one without any instrument, and elsewhere it is as usual. The race stays the same |
| options | All switches and other keys for the throttle and the hand brake reach the race, which shifts only when told to, has no mirror and leaves a gamepad still. The save file keeps them, and the v19 package drives the same race with that file |
| camera | A race from the bumper is the same as one from behind, value by value. A pause changes the camera, and the save file keeps it |
| hand brake | In a bend it at least doubles the slip of the car, costs speed and shakes a gamepad. The keys for the camera and the instruments do what they say, and the race stays the same |
| sparks | A car that leans on a wall sends [sparks](handling.md#sparks) back along it, and they are in the picture. Without a wall there are none. The race is the same one from the bumper and with a look back |
| smoke | Before GO the nitrous makes the street lighter on both sides of the hood and nothing darker. Tyres [smoke](handling.md#smoke) at the start and in a slide, and not on a straight. Some of the smoke lies on the car, but not from the bumper, and the race is the same one. The engine bangs when it comes up again |
| speed blur | The picture is the same with and without the [blur](city.md#the-blur-at-speed) while the car is slow. At speed the sides of the street lose their edges, but not their light, and the far end and the sky stay as they are. The race never changes |
| jump | The test driver flies over a [gap](jumps.md#checks). The camera at the roadside watches it or not, as chosen, the time runs slowly only then, and the race stays the same, value by value. Who rolls into the gap goes on behind it |
| look back | The ST018 has its other program while the key is down, and the first one again behind it. Then no wall ahead is dark, and the race is the one of the v19 package |
| car on loan | A new career begins with its first event. The car on loan has every part, colour, vinyl and sticker that the disc names, down to the pictures in memory, whatever stands in the garage. Who gives up can start again, and the quick races keep their own car, also when a career starts over |
| first car | The win of that event pays its purse and plays its movie. The borrowed looks are gone. Only cars that the purse pays for are on offer, also behind the next boot |
| first event | The first event on the map has its course, laps, rivals and parts, and the player's car |
| prize money, lost event | A win pays once and the save file has it. A blown engine pays nothing, and the event can start again |
| tournament | The points of the first race count, and the second one starts on its own course |
| style points, stars, locked vinyl | See [the style points](style.md#checks) |
| players | A second player starts without anything, and the first one finds everything again. The game then begins with the question who is here. Nobody gets the name of somebody else, and whoever is deleted leaves the save file |
| your name, rankings, magazines, covers, credits, track record | See [the papers](papers.md#checks) |
| damaged disc | An unreadable track or car leads back to the menu with the old one. Without a readable career the menu starts with the quick races, and without readable colors the garage has the four paints of the v19 package. A car goes without a body part, a vinyl or a decal that cannot be read, and a race without style points. Without readable papers the career has no rankings and no magazines |

With `--original` the same drive also runs in the dedicated v19 build. Every
value of the race must be equal, except clock readings and the wind streaks,
whose generator runs freely from power on, and the counters of what is drawn if
the menu has other cars. Both runs end between two frames,
because the memory holds parts of two while the board works on one.

First car, prize money, lost event, tournament and style points put a small career of
their own on a copy of the disc.

`tests/test_hub.py` checks the disc layout against `src/hub.h` and runs 36 of
these cases on the [made-up garage](demo.md). A real garage takes longer to draw than that one.
Run the cases of the garage on the [heavy one](demo.md#a-heavy-garage) as well after a change of
the menu's pages or of the way that the car is drawn.
