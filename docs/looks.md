# Paint, windows and light

The menu of [board v20](menu.md) has a page with the colours of the PC game: 120 paints
in three finishes, 18 window tints and 24 neon lights. It opens from the garage and from
the shop of the [career](career.md).

## Play

Pick **Paint and lights** in the garage. **W**, **A**, **S** and **D** move over the
colours, and a key that is held moves on. The car behind the page always wears the one
under the cursor. **Space** keeps it, and **E** goes back with what was kept.

| Group | What it does |
| --- | --- |
| Gloss | Plain paint, as bright from every side |
| Metallic | Brighter highlights and darker flanks |
| Pearl | The faces that look up turn into a second colour |
| Windows | A colour over the glass. The first cell is clear glass |
| Neon | A light below the car that swings between its two colours. It lies on the road and shows in the wet behind the car. The first cell is off |

Every car keeps its own look. A car that never had one wears the paint of the v19 package,
which **A** and **D** still change in a pause.

In the career a win unlocks three levels of paint, tint and light each. Paint is free.
A tint or a light is paid once. The page shows its price and dims what is still locked.

## Data

`scripts/looks.py` finds the colours in the list of parts and the materials of the
player's own `GLOBALB.BUN`. `courses.py` calls it, and `hub.py` puts them on the disc, two
sectors in all. A disc without them has the row with the four paints of the v19 package.

| Where | Contents |
| --- | --- |
| `0x1bd800` | The table with all paints, tints and lights. It is read once and stays in memory |
| `0x1a0000` | The end of the save page: one word for the look of each car, one for the career, and what the player has paid for |

The original paints each pixel with four things: the paint, the light on it, a highlight
and a reflection of the city. How much of each it takes depends on the angle to the
viewer, and the finish decides between which limits. The port has one small table of light
for the whole car, 16 slopes by 32 directions for each of six materials. So a paint
becomes four colours: seen from the front, seen from above, its highlight and its
reflection. White gloss paint gets all the light, and every other paint is measured
against it.

## How it works

The table of light used to hold four paints that `scripts/polygons.py` had worked out,
196 KB in every race program. Now it holds one, and `src/looks.h` mixes any other into it
from the weights of each slope. That takes one frame for the paint and one for the glass.
The first paint is still the one from the converter, bit for bit, and the other three of
the v19 package differ from their old tables by one step of 255 at most.

The windows have always been a material of their own, so a tint only adds its colour there
and lets less of the glass through.

The neon light is drawn by the ARM60 on the finished street: five soft lights along the
edges of the car, and three streaks in the wet. The car lies above them in its own layer.
`src/looks_menu.h` draws the page.

## Checks

| Check | What must hold |
| --- | --- |
| `tests/test_looks.py` | The converter reads a made-up list of parts. The guest's mixer, compiled for the PC, gives the tables of the converter within one step |
| `tests/test_career.py` | Random careers buy tints and lights by the same rules as in Python |
| `check_hub.py`, paint | The car starts its race with the chosen look, drives the same race as in the v19 package, and wears it again after the next boot. Another car does not |
| `check_hub.py`, neon light | The shop sells a light once, and none that is locked or too expensive |

`hub.py` records a tour of the page as `paint.json`, for a [film](menu.md#build).

## Not there yet

Rims, exhausts and engines cannot be painted. The rivals have the paint of
[their own cars](rivals.md), and [vinyls](vinyls.md) have a page of their own.
