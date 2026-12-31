# Papers of the career

What the PC game writes about its player: four rankings, 23 magazines with the player's own
car on their covers, and the records of the tracks. They need the menu of [board v22](menu.md),
and most of them a [career](career.md). The player's name and the credits have their pages in
the options.

## Play

| Page | What it is for |
| --- | --- |
| Rankings, below the shop on the map of the career | Ten places each for circuits, sprints, drag strips and drift tracks. Some events bring the player a place. Everybody else stands where the last event that was won has put them. **A** and **D** turn the pages, and **Space** opens the page for the name |
| Magazines, below that | A line for each one, with a text and whether it is new, or how to get it. **Space** opens one with its cover, and there **A** and **D** turn to the others that the player has |
| Your name, in the options | Up to eight letters. They stand in the rankings, on the leader board and in the results. Without a name it says YOU |
| Credits, in the options | Who made this port, what it is built on, and the lines of the PC game. **S** rolls them faster and **W** back |

A magazine comes for each of these:

| Magazines | For |
| --- | --- |
| 1 to 11 | A win of a certain event |
| 12, 13 and 14 | All nine parts of level 1, 2 and 3 |
| 15 | The first of the [stars](style.md#play) for a car's looks |
| 16 to 19 | A car with a new look from bumper to bumper, one with everything of level 2, one of level 3, and one with a unique hood, spoiler, rims and vinyls |
| 20 to 23 | The first record of a drag strip, a circuit, a drift track and a sprint |

They come when the map of the career opens, and those for a record right behind the race. A new
career starts without any.

**Records.** The PC game has a time for each course, or points for a lap of a drift track. The
page of a race shows it below the player's own best. Beating one only counts on the hardest
level: hard in the career, or against Pro rivals in a quick race. The results then say
TRACK RECORD BEATEN.

## Build

`papers.py` converts them from the player's own copy of the game. Run it on the v19 package
before `hub.py`. Without it the pages do not open, and everything else goes on as before.

```powershell
python -B scripts/papers.py --package $pkg --data $data --pictures "$local\covers"
```

`--pictures` makes a picture of each cover, with a box in the place of the car. The covers make
the disc 26 MB larger. If the program cannot read them, it says why, and the magazines come
without covers.

`scripts/demo_papers.py` and `scripts/demo_covers.py` invent racers, magazines and credits for
the [made-up game](demo.md).

## From the PC game to the board

| What | Where it comes from |
| --- | --- |
| Rankings | A table with 64 racers. For each event it has four lists of ten |
| Places and magazines of an event | They stand with its rewards in the table of the [events](career.md#data) |
| Titles, texts and credits | The English texts. Accents go, because the guest's letters have none |
| Records | The list of the tracks: a time for each direction, or points |
| Covers | Two screens of the PC game's menu, one behind the car and one in front of it, their textures, and tables that say which name, photo, background and camera a magazine may have |

`scripts/screens.py` reads such a screen, a tree of pictures with scripts that move them, and paints
it as it stands behind its first script. `scripts/covers.py` picks a look for each magazine, so
that as few as possible have something in common, and turns its camera into twelve numbers for
the guest.

## A cover on the board

The PC game draws the background, then the car, and then the frame, the name and the photo over
both. On the board the car is always in front of the PowerVR2's picture. So everything but the
car goes into this one picture, 640 by 480, together with a soft shadow on the ground. A mask of
512 by 512 bits says where something hides the car. The guest draws it over the whole screen,
nearer than the car and in black, and black is clear on this layer. The picture shows through.

The car is the one of the showroom, block by block, with its parts, paint, vinyls and decals.
Only its camera is another one. The showroom turns a car on a level plate, but a photographer may
kneel and lean. `shape_aim()` in `src/shape.h` places every point with a whole matrix, which the
ARM60 only has to do once for each cover.

The drive brings the picture and the mask in a sixth of a second. The screen is dark for that long.
The mask takes the places of four of the [other cars](rivals.md#memory), which come back behind the
page. If nobody can read the mask, the car is in front of everything.

## Memory

| Where | Contents |
| --- | --- |
| ARM60 `0x1e0000` | The table, 11,700 bytes: racers, lists, what the events bring, records, titles and texts, and for each cover its place on the disc, its camera and its light |
| ARM60 `0x1e3000` | The credits, up to 48 KiB. They load with their page |
| PowerVR2 `0x380000` | The mask of the cover on display |
| Save page `0x1a0400`, last words | The name, a bit for each magazine, and another one for each that is new |

`src/papers.h` has the rules and `src/name.h` the keyboard. Both touch no hardware.
`src/papers_menu.h` has the pages.

## Checks

| Check | What must hold |
| --- | --- |
| `tests/test_papers.py` | Made-up papers go through files like those of the PC game and come back the same. For 600 random careers the guest finds the places and magazines that the rules in Python find. A damaged name is gone |
| `tests/test_covers.py` | The same for screens, textures and tables of covers. The camera sees a car from all sides as it should. The mask hides what it has to and nothing else |
| `tests/test_shapes.py` | `shape_aim()` shows every point where the converter does, also outside the screen and far away |
| `check_hub.py`, your name | Typing, erasing, spaces and the save file |
| `check_hub.py`, rankings | The letters on the screen are the names of the right list, with the player in the right place |
| `check_hub.py`, magazines | Events, parts, a star and looks bring what they should. The list opens at the first new one, and one that has been seen is no longer new |
| `check_hub.py`, covers | Picture and mask are those of the disc, and the car is within a pixel of its place. A magazine that is missing stays shut. The rivals are back for the next event |
| `check_hub.py`, credits | All lines roll by and begin again. Without them the page is empty |
| `check_hub.py`, track record | The test driver beats a record by one tick and gets the magazine, and does not get it for one that nobody can beat |

## Differences from re-nfsu

The rules, the formats and the order in which a cover is painted follow Michael Malura's re-nfsu.
The files are named in the head of each script.

| re-nfsu | Here |
| --- | --- |
| Four more magazines for races on the internet | Left out |
| A magazine throws dice for its look when it comes, and keeps the car as it was then | Each one always has the same look and shows the present car. The save file has no room for a car on every cover |
| The game's own shadow below the car | A soft one of this port |
| A thin shade in front of the car darkens it a bit | It darkens the picture around the car but not the car itself |
| Several players, each with a name | One player |
