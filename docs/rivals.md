# Rivals and traffic of the PC game

The menu of [board v22](menu.md) brings other cars to every race: the ones that the
rivals of the PC game drive, with their parts, paint, vinyls, stickers, window tints and
neon lights, and its traffic in all of its colours. Board v19 keeps its
[six cars](fleet.md).

## Play

Each visit to the page of a race draws three rivals and three cars of the traffic. The
rivals drive three different models, none of them the player's, and the traffic is of
three different types. A restart keeps them all. The standings call a rival of a quick
race by the name of its car.
The mark on the map, the bar in the standings and the silhouette in the mirror have the
colour that most of its paint shows.

In the [career](career.md) every rival has a car of their own, as the PC game says, and
keeps it through all stages of a tournament.

Which car it is changes nothing but the looks. All rivals still have the performance of
the player's car, and all of the traffic is one length for a crash.

## Build

`rivals.py` converts the cars from the player's own copy of the game. Run it between
`kits.py` and `hub.py`. Without it the menu has the six cars of the v19 package.

```powershell
python -B scripts/rivals.py --package $pkg --data $data --pictures "$local\rivals"
```

`--pictures` draws a sheet for each model, with every car from behind and from its side
and its mark in the corner. The tool prints how many cars it made of each model. It
leaves out a car that it cannot trace and prints the reason. Someone in the career who
should have it then gets any other one. A car takes about a second, and the sheets show
whether it looks right.

`scripts/demo_cast.py` has eight rivals and a traffic of taxis, vans and pickups for the
[made-up game](demo.md).

## From the PC game to the board

| Step | What happens |
| --- | --- |
| Who | `FrontB.lzc` has a row for each rival: a key, the model and what they have chosen for up to 120 slots. The list of car types has the traffic with its skins and how often each type comes |
| Parts | The chosen parts replace those of the stock car. A wide body replaces both bumpers, the sides and the skirts. Exhausts and the plate go to the places that the body has marked for them |
| Paint | The paint colour, then up to four vinyls on it. Some of them take three colours, and the picture has the share of each. A mask says where a vinyl covers what is below it |
| Details | Stickers on doors, windows and wings, a rim and a spoiler in a colour of their own, tinted windows, lit lamps |
| Shape | A program measures how wide the car is at each height and how high at each distance from its middle, in 80 slices. It then looks for the seven cuts with four corners each that follow those slices best. The arches are closed, and the four wheels, the wing and the ends are added |
| Page | Five pictures of the car, from behind, from above, from the side, from the front and along its rear window, go to one page of 256 × 256 texels. They have the light of the street in them, and all lamps are lit. No texel is black, because the board would show the street there |

A rival has up to 88 points and 145 triangles, like the cars of v19. The player sees most
of them from behind at a distance of some metres or more, so most of the page belongs to
the tail. Those that follow show their front to a player who [looks back](city.md).

`scripts/rivals.py` has the converter, and `scripts/cast.py` keeps the cars in the folder
`rivals` of the package, each one once.

## Memory

| Where | Contents |
| --- | --- |
| Disc | 75 sectors for each car: its page, then its points with their corners and the commands for the tile accelerator |
| `0x1bf800` | The list of up to 253 cars: first sector, number of the model in the garage, colour of the mark, and how often one of the traffic comes |
| PowerVR2, `0x380000` to `0x4a5800` | Six cars, in the place of the six of the first images. The tables for the projection stay between the fifth and the sixth |

`src/riders.h` chooses the cars and `src/field.h` knows their places. The drive loads all
six while the page of the race is open, last of everything, in about 0.2 seconds. The
street behind the menu is empty, so nobody sees it. A race waits until they are there,
and the menu goes on with the next one of the list if a car cannot be read three times.

The ST018 draws them as it draws the cars of v19. Their list has two more words: the
colour of the neon light, which shines on the street below the car and in the wet, and a
number that tells the ST018 to compute all corners again.

## Checks

| Check | What must hold |
| --- | --- |
| `tests/test_rivals.py` | Three rivals and a van in three colours, written in the PC game's own file formats, go through the whole converter. They have the size of their cars and wear what their drivers chose. The shells of five made-up cars stay within 3 cm of them on average |
| `tests/test_hub.py` | The list on the disc has the layout of `src/hub.h`, and every car lies there once |
| `tests/test_career.py` | The table of the career names the right car for each rival |
| `check_hub.py`, other cars | The six cars of a race are in memory. The next visit to the page brings others, and a restart does not. The next one of the list replaces a car that cannot be read |
| `check_hub.py`, first event | The rivals of the event have their own cars |

The races of the menu still have to be equal to those of the v19 package, but for the
counters of what is drawn.

## Differences from the PC game

| PC game | Here |
| --- | --- |
| Rivals have the model of the player's car with fewer details | About 120 triangles and one page of pictures for each |
| Wheels turn and steer | They are part of the pictures, and the rims are half blurred |
| Up to twelve civilian cars on both sides of the street | Three, and all drive in the direction of the race |
| Lights and paint reflect the street | The light of one lamp above the street, painted on the page |
