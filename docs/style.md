# Style points

The menu of [board v22](menu.md) counts style points, as the PC game does. A race pays
for how it was driven. In the career the points unlock [vinyls](vinyls.md), and a car with
more looks earns more.

## Play

The sum of the race stands below the clock, and under it the latest news: what it was
for, its points and its level. What costs points is red. A message stays for a second, or
for half of one if others wait. The options have [a switch](menu.md#instruments) for this display.
The points count all the same.

| News | What it is for |
| --- | --- |
| Victory | First place |
| Clean section, clean lap, clean race | No hard hit between two gates, in a lap, or in the whole race |
| Lead lap | First place at the end of a lap |
| Head start | First place one second after the start |
| Near miss | A quick pass at less than 1.5 m without a touch |
| Drafting | Driving in the slipstream of another car |
| Powerslide | More than 5 degrees across at more than 25 m/s |
| Hang time | Time in the air, more than 0.75 m above the road. Nothing for a car that ends in the gap |
| Nitrous purge | **F** in the countdown of a circuit race or a sprint |
| Time bonus | Seconds left on the clock of a time trial |
| Long drift, chained drift | On a drift track: a drift with many points, and one that swings over to the other side |
| Wall hit, hit traffic | They cost points |
| Totalled, blown engine | They take everything away |

Most news has levels. A second clean section in a row counts more than the first one, and
after a hit it begins again. The table of the PC game decides in which kinds of race each
of them counts, and how much it pays.

**Space** opens the page of the points behind the results of a race. It adds up what each
kind of news has paid. Then the stars of the car multiply the sum, and the account grows.
**Space** shows all of the page at once, and once more leaves it. The points count when the
race is over, also for one that is lost. A race that is given up or started again pays
nothing, and a sum below zero takes nothing from the account.

**Stars.** Every level of paint, window tint, neon light, rims and body parts is worth
something, and a car has up to five stars for all of it together. A unique part counts as a
fourth level, and a wide body as both bumpers and the skirts of that level. The garage, the shop and
the pages for its looks show them. Every whole star counts: a car with three stars gets
three times the points.

**In the career**, some tournaments ask for a car with stars. Their page says how many.
Vinyls wait for a number of points, and the page of the vinyls shows it. The account
stays when a new career begins. In quick races all vinyls are open.

## Data

`scripts/style.py` reads the tables from the player's own copy of the game: what 31 kinds
of news pay, which points unlock a vinyl, and what the looks are worth. `courses.py` calls
it and writes `style.json`. `vinyls.py` gives each vinyl its points, and `hub.py` puts it
all on the disc, two sectors. A disc without them has no points, no stars and no page.

| Where | Contents |
| --- | --- |
| `0x1a4800` | The table: the news, up to 120 prizes, what a star takes, and what each event asks for |
| `0x1a0400` | The second part of the save page. Word 101 has the player's points |

## How it works

`src/style.h` has the rules. They get one small record for each step of 1/60 s: speed,
drift angle, gate, lap, place, the hardest hit and the places of the other six cars.
`src/style_race.h` fills it behind everything else in a step, so nothing in the race
depends on the points. `src/style_menu.h` draws the news and the page.

Points are kept in 1/4096 and strengths in 1/256. The ARM60 has no divider, so the few
ratios take eight steps of a long division. All of it, with its part of the display, costs
0.3 ms in a frame.

A tournament never asks for more stars than a player can have. `style.py` follows the
events back to what everyone has won who gets there, and `hub.py` knows the levels that
every car finds in the shop. If only such a tournament is left and the next look is too
expensive, the career offers a [safety race](career.md#play).

## Checks

| Check | What must hold |
| --- | --- |
| `tests/test_style.py` | The guest's rules, compiled for the PC, and the original ones in floating point agree in 48 made-up races of 3,000 steps with made-up tables. The slipstream, close passes, stars and prizes, the tables in files like those of the PC game, and what must be refused |
| `tests/test_career.py` | Random careers with events that ask for stars take the same course on the guest and in Python |
| `check_hub.py`, style points | A recorded sprint pays, a car with stars gets as many times more for the same race, and the next boot finds the points |
| `check_hub.py`, locked vinyl | One point less than it needs, and the vinyl does not stay on the car |
| `check_hub.py`, stars | An event that asks for stars starts once the car has them, and not before |
| `check_hub.py`, damaged disc | Without the table, the quick races go on and pay nothing |

`hub.py` records the page in the tour `career-race`, for a [film](menu.md#build).

## Differences from re-nfsu

The rules follow Michael Malura's re-nfsu, `engine/game/style_points.cpp` and
`car_reputation.cpp`. These points differ.

| re-nfsu | Here |
| --- | --- |
| A hit counts by the impulse of two bodies | By the change of the car's speed, which is worth 1.93 as much |
| A near miss needs a large difference in speed, for example to oncoming traffic | Half of it, for all cars drive in the player's direction |
| A chained drift swings from 23 degrees over to 15 on the other side | Two thirds of that, because the cars here turn 24 degrees at most |
| The simulation knows the slipstream | It is worked out from the places of the cars, with the same limits |
| Full spins, shortcuts and bonus zones pay | The courses have none of them |
| No Drift Attack | It counts like a circuit race without a winner |
| Free Run is a race like the others | It pays nothing, because it can go on for hours |
| A tournament asks for a fixed number of stars | Never for more than the looks bring that are open by then |
| Without stars and money, the career can end for good | The player gets a safety race |
| The vinyls of the quick race open with the points too | All of them are open |
| Some prizes are the cars of sponsors | Left out |
