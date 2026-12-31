# Vinyls

The menu of [board v22](menu.md) puts the vinyls of the PC game on the player's car: up to
four on top of each other, each in up to three colours. The car wears them in the
showroom, in the garage and in the race.

## Play

Pick **Vinyls** in the garage or in the shop of the [career](career.md).

| Row | What it does |
| --- | --- |
| Layer | Which of the four layers the other rows change. Layer 1 lies on top. **Space** moves it one down |
| Kind | Tears, stripes, splashes, flames, flags and so on, or none. A few kinds are for the hood, and the plate turns to it |
| Vinyl | The next one of that kind |
| Color 1 to 3 | As many as the vinyl takes. **A** and **D** take the next colour. **Space** opens the whole table, where **W**, **A**, **S** and **D** pick one and **Space** closes it |

Every change is on the car in less than half a second, and it stays there. A vinyl can
only be in one layer. In the quick races every car keeps its own four, and all of them
are open. The career has one car, whose vinyls cost nothing, but it takes
[style points](style.md) to unlock them. The page still shows the locked ones with the
points that they need, except for the single pieces and the names of makers, and leaving
the row takes a locked one off again. Some single pieces need no points. They are a
[prize](career.md#prizes). A vinyl stays on the car when the player trades it
for another one, if that one can have it too.

## Build

`vinyls.py` converts the vinyls of all cars from the player's own copy of the game. Run it
after `kits.py` and before `hub.py`. The cars need their [body parts](bodywork.md), because
only those have two sets of places for the paint. A package without vinyls has no page for
them.

```powershell
python -B scripts/vinyls.py --package $pkg --data $data --pictures "$local\vinyls"
```

`--pictures` draws two sheets for each car: the car with the first and the last vinyl of
every kind, and all of its vinyls laid flat. For each car the tool prints how many there
are, how large the largest one is, how far the packed colours are from the original ones
on average and at worst, and which vinyls have no picture for this car.

`scripts/demo_vinyls.py` paints 22 vinyls in 14 kinds for both cars of the
[made-up game](demo.md).

## From the PC game to the board

| Step | What happens |
| --- | --- |
| Offers | The list of parts has one entry for each vinyl, the same for all cars. A car gets those that have a picture for it, and up to five that are made for its shape. The single pieces of other drivers stay out, as in the original's shop |
| Picture | A vinyl is as large as the car's skin, 512 × 512 texels. It has colours of its own, or the shares of up to three colours that the player picks. A second picture says how much of the paint it covers |
| Corner | One corner of the skin belongs to parts with a paint of their own, such as the calipers. Vinyls stay out of it |
| Packing | A layer keeps 16 entries: nothing, and 15 colours with their cover. It lies in 1,024 tiles of 16 × 16 texels. A tile is empty, has one entry, or has four bits for each texel. The largest one may have 66 sectors |
| Doors | The lines of the doors are one more layer, which lies on top of all. A [wide body](bodywork.md) can bring its own |

The guest mixes the paint, the four layers and the lines of the doors into one picture,
`src/skin.h`. It takes one tile after the other and only touches those that a layer
covers. The lowest layer covers the paint in fine steps. One that lies on another has
three: nothing, half of each, or all of it.

| Work | Time on the ARM60 |
| --- | ---: |
| Open a layer: tables for its 256 pairs of texels | at most 1.44 ms |
| Mix a tile | at most 0.29 ms |
| The first vinyl on the car after the key | 0.17 s |

The menu does this in the time that its frames have left, so none of them gets longer.
When the picture is complete, the car changes to it between two frames. A race has nothing
to mix, and a car with four vinyls takes it no longer than a plain one.

### Paint with a picture

A car without vinyls keeps the paint of the [paint shop](looks.md): each block has a small
texture of its own, and the [table of light](looks.md#data) has the colour. With vinyls the
picture has the colour, and the table is white with the shine of the finish. The colour
that a pearl shows at its edges comes on top as added light. A matt paint makes the vinyls
on it matt as well.

Each block stores both sets of places for its paint, one on its small texture and one on
the skin of the car. `src/shape.h` exchanges them when the first vinyl comes or the last
one goes.

## Memory

| Where | Contents |
| --- | --- |
| Disc | Every layer once, and for each car nine sectors with the list of its vinyls |
| `0x1a1000` | The tables of the mixer, and what the picture on display is made of |
| `0x1a9000` | The list for the car on display: name, number, place, colours and kind of up to 512 vinyls |
| PowerVR2, `0x2de000` and `0x77e000` | Two pictures of 512 KiB, one on the screen and one in work |
| PowerVR2, `0x4a6000` and `0x4c8000` | Two desks for the files of the layers. One arrives while the other is mixed |
| `0x1a0400` | The second part of the save page: four words for each car and four for the career. Behind them are the player's [style points](style.md) and the [decals](decals.md) |

A layer in the save page is one word, with the number of its vinyl and three colours. A
vinyl has the same number on every car. The car goes without a layer that cannot be read,
and the menu shows the error.

The save page has grown from 1 KiB to 4 KiB for this, and the file has one for each
[player](menu.md#players) since 0.31.0. The board refuses a file of another size, so `saves.py`
carries an old one over:

```powershell
python -B scripts/saves.py "$old\Circuit.sav" --package "$local\menu-01"
```

It also takes the file of a v19 package, and it never replaces a save file that is there.

## Checks

| Check | What must hold |
| --- | --- |
| `tests/test_vinyls.py` | Vinyls in the PC game's own file formats go through the whole converter. The shop offers what the car has, the masks and the corner count, and the picture on the car is close to the original |
| `tests/test_skins.py` | The guest's mixer, compiled for the PC, gives the picture of the converter's model to the last bit, for random layers, colours and finishes. The page never offers a vinyl twice |
| `tests/test_shapes.py` | A block has the right places for its paint with and without a picture |
| `tests/test_saves.py` | The records, looks and parts of a save file arrive in the larger one |
| `check_hub.py`, vinyls | Four layers arrive in the memory of the PowerVR2, texel for texel, in the race too. They are there again after the next boot, and a layer that cannot be read is left out |

`hub.py` records a tour of the page as `vinyls.json`, for a [film](menu.md#build).

## Differences from the PC game

| PC game | Here |
| --- | --- |
| Each texel has its own colour and cover | 16 entries for each vinyl. The tool prints the difference |
| Every layer covers the one below in fine steps | Three steps on top of another vinyl, fine ones on paint |
| The list shows a small picture of each vinyl | The car wears the one under the cursor |
| [Decals](decals.md) lie on their own models above the vinyls | They go on top of them in the same picture |
