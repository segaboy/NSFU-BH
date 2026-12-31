# Paint, windows and light

The menu of [board v22](menu.md) has a page with the colours of the PC game: 120 paints
in three finishes, 18 window tints and 24 neon lights. The spoiler, the rims, the exhaust
and the brake calipers can have a paint of their own. The page opens from the garage and
from the shop of the [career](career.md).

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

Every car keeps its own look. A car that never had one wears one of the four paints of the v19 package.

In the career a win unlocks three levels of paint, tint and light each. Paint is free.
A tint or a light is paid once. The page shows its price and dims what is still locked.

### A part in a colour of its own

The first row of the page says what the colours are for. There **A** and **D** go from the
whole car to one of its parts, and **S** goes down to the colours.

| Part | Its colours | Without one |
| --- | --- | --- |
| Spoiler | All paints of the car, with their finish | The paint of the car |
| Rims | The PC game's paints for rims | As they were made |
| Exhaust | Its paints for mufflers | Bare metal |
| Calipers | Its paints for calipers | Iron |

As in the original, a part that the car came with takes no paint. So the car needs a spoiler,
rims or an exhaust [from the shop](bodywork.md), and better brakes before one sees calipers
at all. The page says what is missing. These colours are free, and in the career each level
comes with the paints of the same level.

![The spoiler, the rims, the exhaust and the calipers change their colours, and the car takes them into a race](images/details.gif)

## Data

`scripts/looks.py` finds the colours in the list of parts and the materials of the
player's own `GLOBALB.BUN`. The list has a brand of paint for each kind of part.
`courses.py` calls the script, and `hub.py` puts the colours on the disc, two
sectors in all. A disc without them has the row with the four paints of the v19 package.

| Where | Contents |
| --- | --- |
| `0x1bd800` | The table with all paints, tints, lights and colours for parts. It is read once and stays in memory |
| `0x1a0000` | The end of the save page: one word for the look of each car, one for the career, and what the player has paid for. In its later part, one more word each with a byte for every part |
| `0x1d0000` | The desk of the rims, 60 KB: the picture as the disc has it, how each texel takes paint, and a table for the mixer |

The original paints each pixel with four things: the paint, the light on it, a highlight
and a reflection of the city. How much of each it takes depends on the angle to the
viewer, and the finish decides between which limits. The port has one small table of light
for the whole car, 16 slopes by 32 directions for each of eight materials. So a paint
becomes four colours: seen from the front, seen from above, its highlight and its
reflection. White gloss paint gets all the light, and every other paint is measured
against it.

The board shows the street where a pixel of a car is black. So every highlight in the
table has the least of green that the picture can hold, 4 of 255, and a black car stays
solid.

## How it works

The table of light used to hold four paints that `scripts/polygons.py` had worked out,
196 KB in every race program. Now it holds one, and `src/looks.h` mixes any other into it
from the weights of each slope. A frame of the menu has time for eleven slopes, so a paint
takes two frames. When a picture with [vinyls](vinyls.md) comes or goes, the paint below it has
to change in the same frame. So the menu mixes that one before, in the time that its frames have
left, and then only copies it. The first paint is still the one from the converter, bit for bit, and the
other three of the v19 package differ from their old tables by one step of 255 at most.

The rims have a material of their own. A rim is one picture on a disc that is nearly flat, so
a strong reflection lies on all of it at once and makes the spokes and the dark between them
look the same. Most of the light only brightens the picture instead, and the reflection adds a
third at most.

The windows have always been a material of their own, so a tint only adds its colour there
and lets less of the glass through. The spoiler and the tip of the exhaust are the other two
materials that change on their own. The spoiler has the weights of the paint, and a painted
exhaust shines in its colour.

A rim is one picture, and the table of light could only paint all of it. The PC game has a
mask for every rim that says how much paint each texel takes. `kits.py` packs it behind the
picture of the rim, four bits for each texel. Four more bits say how much of the paint of the
caliper shows there. re-nfsu draws no brakes, so `kits.py` draws the disc and its caliper
itself, wherever one can look through the spokes.

The board mixes the painted picture. `src/shares.h` turns the two colours into a table once,
and then writes 64 texels at a time. That takes a quarter of a millisecond, and `src/rims.h`
goes on in the time that each frame of the menu has left. New rims come from the disc into the
place that is not on the screen, so nobody sees them without their paint. `tinted()` of
`scripts/shapes.py` is the same mixer in Python, and both agree in every bit.

A page has up to 192 cells for the colours of the whole car. `look_draw_cells()` finds out once
for each group what its cells have in common, and then walks through the colours.

The neon light is drawn by the ARM60 on the finished street: five soft lights along the
edges of the car, and three streaks in the wet. The car lies above them in its own layer.
`src/looks_menu.h` draws the page.

## Checks

| Check | What must hold |
| --- | --- |
| `tests/test_looks.py` | The converter reads a made-up list of parts. The guest's mixer, compiled for the PC, gives the tables of the converter within one step |
| `tests/test_shares.py` | The guest's mixer for the rims, compiled for the PC, writes the pictures of the Python model bit for bit |
| `tests/test_kits.py` | The mask of a made-up rim arrives in its block, and the caliper lies behind the spokes only |
| `tests/test_career.py` | Random careers buy tints and lights by the same rules as in Python |
| `check_hub.py`, paint | The car starts its race with the chosen look, drives the same race as in the v19 package, and wears it again after the next boot. Another car does not |
| `check_hub.py`, neon light | The shop sells a light once, and none that is locked or too expensive |
| `check_hub.py`, part paints | Each part wears its colour in the race, and the picture of the rims is the one of the Python model. The race is the same as in the v19 package. The next boot brings the colours back, another car has none, and parts that a car came with stay plain |
| `check_hub.py`, locked paint | The career refuses a colour whose level it has not reached, and takes no money for the others |

`hub.py` records two tours of the page, `paint.json` for the whole car and `details.json` for
its parts, for a [film](menu.md#build).

## Not there yet

The PC game also sells paint for the engine. Nobody ever sees the engine here, so that paint
is left out. The rivals have the paint of [their own cars](rivals.md), and [vinyls](vinyls.md)
have a page of their own.
