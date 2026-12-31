# Career

The PC game's Underground mode: 116 events that open one another, prize money,
tournaments, and parts and cars that wins unlock. The menu of [board v22](menu.md)
lists it first if the disc has it. Quick races stay as they are, with every car
and part free.

## Play

| Page | What it is for |
| --- | --- |
| First race | A new career begins with the briefing of its first event. The game lends the player a car for that one, with all the parts, paint, vinyls, decals and lights that the PC game has put on it. It turns in the showroom beside the text. Its engine is a stock one |
| First car | The purse of that race pays for a car. **A** and **D** show those that it is enough for. The one on loan goes back, with everything on it |
| Career | The events that are open now, with their kind and purse, the shop, the [rankings and the magazines](papers.md), and a row that starts the career over |
| Briefing | The story of an event, its map, laps and rivals. Every event can be easy, medium or hard. That changes the purse, the rivals' skill and the time limit |
| Shop | Another car for the difference in price, and three levels for each of the nine parts. **A** and **D** show a level and what it does to the car. **Space** buys it, or fits it if it is already the player's. The last four rows open the [body parts and rims](bodywork.md), the [paints, window tints and neon lights](looks.md), the [vinyls](vinyls.md) and the [decals](decals.md) |
| Result | The places, the points of a tournament, the purse and what is new in the shop, or why the race is lost. It also tells when the event brings a [magazine](papers.md) |
| Prize | What a won event has beside its purse and no shop sells. See [the prizes](#prizes) |

Only a win pays and opens the next events. A lost event can be tried again at
once. The last row of the [pause](menu.md#the-pause) gives the event up. The first race has to be
won, or there is no career. Until then **E** on its page leads back to the quick races.

**Tournaments** have three or four races. A place is worth 8, 6, 4 or 2 points,
the most points win, and the player wins a tie. A race can start again, but
leaving ends the tournament. It only begins once every part that is in the shop
belongs to the player, and some of them ask for a car with
[stars](style.md#play) as well.

**Time trials** have no rivals. The clock at the top right counts down.

**Records.** A lap or a time from the career counts for the records of its course,
but not as a win of the quick race.

**Style points.** Every race pays them, also a lost one, and they unlock
[vinyls](vinyls.md). See [style points](style.md).

**Fame.** Events bring a place in the [rankings](papers.md), and events, parts, looks and
track records bring magazines with the player's car on their covers.

**Movies.** They tell the story: before and after the first race and some others, at the
first visit to the shop, and before the first drag race and the first drift race. Any key
ends one. See [the movies](movies.md).

**Money.** A player who is left with tournaments and cannot pay for the parts or the
looks that they ask for gets a safety race.

### Prizes

Some events give a unique part away, or vinyls. Their briefing names them, and after the
win the page **Prize** opens before the map does. The car wears the one under the cursor.
**Space** keeps it, and with **E** the choice waits until the career opens again. An event
gives one prize, and the choice is for good.

| Prize | What it does |
| --- | --- |
| A unique weight, engine, turbo, nitrous, ECU, gearbox, set of tires or brakes | It comes on top of any level from the shop, now and later. The page shows what the car gains. The bottle of nitrous only adds to one from the shop |
| A unique part of the [body](bodywork.md), or a wide body | The car wears it at once, and it can come off and go on again for nothing. If a car has several, the player picks one of them. For the [stars](style.md#play) it is a fourth level |
| Vinyls | The [vinyls](vinyls.md) that no style points unlock. All of them are open from then on |

Prizes belong to the player and not to the car. The next car gets its own part of the same
kind, or the first one that has such a part does. A career from before 0.28.0 has not
missed anything: the page opens for each of its wins.

In the quick races nobody has to win them. The unique performance parts are the fifth choice
on the page of the garage, and those of the body and the vinyls stand among the others.

## Data

`scripts/career.py` reads the events, prices, purses and texts from the player's
own copy of the game. `courses.py` calls it when the package has all courses, and
`hub.py` puts the result on the disc. A disc without all of the courses, cars and
parts that the events need has no career. The [made-up game](demo.md) has one with
ten events.

The first event names its car, and the PC game keeps that one among the cars of the
rivals, which `scripts/presets.py` reads. For each part of a car it has a key.
`scripts/loan.py` finds the parts with these keys in the lists of the menu's disc and
writes them down as a saved game would, so the guest dresses the car on loan like one
that the player has tuned. `hub.py` prints as `not_on_loan` what the disc has no place
for. The car wears the stock part there.

| Where | Contents |
| --- | --- |
| Disc | The table of events, 11 sectors, and the briefings, 32 sectors |
| `0x1b8000` | The table. It stays in memory. Its last 17 words are the car on loan and what it wears |
| `0x1c4000` | The sector with the briefing on display |
| `0x1b1100` | The event on its way: stage, places and points. It outlives the race programs of its stages |
| `0x1a0000` | The end of the save page: cash, car, parts, colours, and the events that are won |
| `0x1a0400` | Two words near the end of its second part: which events have given their prize, and which kinds of prizes those were |

`src/career.h` has the rules. It touches no hardware, so `tests/career.c` plays 60
random careers with it and compares every step with `scripts/career.py`.
`src/career_race.h` sets up a race and settles it, `src/career_menu.h` draws
the pages, and `src/prize_menu.h` the one with the prizes.

## Races

`src/lineup.h` says who takes part. A quick race has three rivals of one skill,
Club or Pro, and three civilian cars. An event brings one to three rivals or none,
each in [their own car](rivals.md) with a skill from 0 to 9, and up to three civilian cars. Skill 0 drives like a
Club rival and 9 like a Pro one, and the others lie in between. That covers their
top speed, how hard they corner and brake, whether they close the door, how
exactly they shift in a drag race, and their points in a drift event.

Out of 12 races on made-up roads, with the made-up car in stock trim:

| Rivals' skill | Careful driver wins | Average | Good | Strong |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 8 | 12 | 12 | 12 |
| 3 | 2 | 12 | 11 | 12 |
| 6 | 0 | 9 | 11 | 10 |
| 9 | 0 | 4 | 8 | 11 |

The rivals take the performance of the player's car, so parts make the races
faster and not easier.

## Differences from re-nfsu

The rules follow Michael Malura's re-nfsu, `engine/game/career.cpp` and
`career_run.cpp`, and the way through the first race `engine/frontend/career_screens.cpp`.
These points differ.

| re-nfsu | Here |
| --- | --- |
| Who loses the first race sees the main menu, and next time the welcome page again | Its briefing opens again right away. It takes the place of the welcome page too |
| Unique parts have their effect on the car, but no event gives them to the player yet | They are [prizes](#prizes), as in the PC game. A unique suspension changes nothing about a car, so there is none |
| Magazines and rankings | The same, with [some differences on the covers](papers.md#differences-from-re-nfsu) |
| [Style points](style.md) and stars | The same rules on the guest, with [a few limits](style.md#differences-from-re-nfsu) |
| Visual parts | [Body parts, rims](bodywork.md), paint for the car and for [single parts](looks.md#a-part-in-a-colour-of-its-own), window tints, neon lights, [vinyls](vinyls.md) and [decals](decals.md). |
| The player starts first | The player starts last, as in the quick race |
| Up to twelve civilian cars | Up to three, one for each level of traffic |
| Rivals close gaps along a curve | Each event's factor scales how hard they pursue |
| Without nitrous parts there is no nitrous | The same, for the player and for drag rivals |
| The first car stays | Another car costs the difference in price. The performance parts move over, and for each body part the new car gets one of its own of the same level |
