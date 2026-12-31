# Decals

The menu of [board v22](menu.md) puts the names of tuning makers on the player's car, as in
the PC game: on both windows, the doors, the wings and the hood. The car wears them in the
showroom, in the garage and in the race.

## Play

Pick **Decals** in the garage or in the shop of the [career](career.md).

| Row | What it does |
| --- | --- |
| Zone | One of the two windows, the doors, the panels behind them or the hood. The car turns to it |
| Places | A panel has one large place or two small ones, the hood four large or eight small ones. A door has six places and a window one |
| Place | Which of them the other rows change. An empty one shows a yellow frame on the car |
| Maker | The next maker, or none. A rear window has the name of the car as well, which it comes with |
| Color | The white or the black decal of that maker. The next place starts with the same colour |

A decal is on the car in less than half a second, and it stays there. Up to 26 fit on one
car. When a zone changes its places, every decal keeps its number: from eight small ones on
the hood the first four become the large ones, and the others come back with the small
places.

In the quick races every car keeps its own decals, and all makers and zones are open. In
the career decals cost nothing, but it opens them as it goes on, by the rules of the PC game:

| What | When |
| --- | --- |
| Both windows | From the start |
| Doors and panels, then the hood | Each with the win of one event. Before that the page shows how a decal would look there |
| Eleven makers, and the one that built the car | From the start |
| All other makers | After the last event. Until then the page does not list them |

Only the hood that the car comes with takes decals. They wait while the car has
[another one](bodywork.md). When the player trades the career's car for the next one, its
decals move over.

## Build

`decals.py` converts the makers and their places on every car from the player's own copy
of the game. Run it after `vinyls.py` and before `hub.py`. The cars need their
[vinyls](vinyls.md), because decals on the paint become part of the same picture. A
package without decals has no page for them.

```powershell
python -B scripts/decals.py --package $pkg --data $data --pictures "$local\decals"
```

`--pictures` draws `makers.png` with the decals of all makers, and a sheet for each car:
first with a frame on every place, then with some makers on them. For each car the tool
prints how many places it has, the smallest and the largest one in texels, how many lie on
two ends of the skin, and how much of the worst one shows up on another side of the car
too, because both have the same part of the skin. Behind the cars it prints the makers
without any picture, the ones that lack one, and the cars that no maker has built.

`scripts/demo_decals.py` draws seven makers and the places on both cars of the
[made-up game](demo.md).

## From the PC game to the board

| Step | What happens |
| --- | --- |
| Places | The PC game has a flat model above the paint for every place. For each texel of the car's skin below it, the converter looks for the spot of the decal that lies above. A place ends with its decal, and it can cross the edge between two parts. A [wide body](bodywork.md) has models of its own for its sides, so a decal there moves with the body |
| Makers | Each has a square, a wide and a very wide decal in white, and the same in black. The converter cuts the right one for every place, with four samples along each side of a texel |
| Packing | A decal has four bits for each texel. One of a single colour, as most are, needs them for how much of the paint a texel covers, and white and black then share their pictures. One with more colours has the 15 that lose least |
| Windows | The car's body has a thin patch over each window. Both show a field of 256 × 32 texels at the end of the body's own texture |

The guest puts the decals of doors, panels and hood on top of the mixed
[picture of the car](vinyls.md#from-the-pc-game-to-the-board), `src/sticker.h`. This happens
once for each change and in the time that the frames of the menu have left. In a race the
car has 12 more triangles, those of the patch on its rear window, with or without decals.

A window needs no mixing. Its decal goes line by line into the texture of the body,
`src/panes.h`. Each texel is there or not, and the glass shows between them.

## Memory

| Where | Contents |
| --- | --- |
| Disc | For each car one file with the pictures for all of its places. The pictures for the windows are there once for all cars |
| `0x1a9000` | The places of the car on display, behind the list of its [vinyls](vinyls.md#memory) |
| `0x1a5800` | The makers: name, colours, and the cars that they have built. Up to 96 |
| PowerVR2, `0x4c7000` | The desk for the picture of a window |
| `0x1a0400` | In the second part of the save page, behind the [style points](style.md): 28 bytes for each car and 28 for the career |

A decal in the save page is one byte, with the number of its maker and a bit for black.
The car goes without a decal that cannot be read, and the menu shows the error. A save
file from a menu before the decals has zeros there, which is a car without any.

## Checks

| Check | What must hold |
| --- | --- |
| `tests/test_decals.py` | Makers and places in the PC game's own file formats go through the whole converter. A decal lies where its model is, and the shop of the career offers the right makers |
| `tests/test_stickers.py` | The guest's code, compiled for the PC, gives the picture of the converter's model to the last bit, on the paint and on the windows. The way over the page reaches every place |
| `tests/test_career.py` | Random careers open the zones by the same rules as in Python |
| `check_hub.py`, decals | Decals in all seven zones, in white and black and in both layouts, arrive in the memory of the PowerVR2 texel for texel, in the race too. They are there again after the next boot, and one that cannot be read is left out |
| `check_hub.py`, locked decals | A zone of the career stays bare until its event is won, and the page leaves out the makers that the career does not have yet |

`hub.py` records a tour of the page as `decals.json`, for a [film](menu.md#build).

## Differences from the PC game

| PC game | Here |
| --- | --- |
| Decals are models that float above the paint | They are a part of its picture, with its light and its sharpness. The small places of the hood have few texels, so long names are hard to read there |
| Other places for a zone take all of its decals off, after a question | They stay with their numbers |
| The list has a picture of each decal | The car wears the one under the cursor |
| The edge of a decal on a window is smooth | It ends with a texel |
