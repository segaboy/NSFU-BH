# Body parts and rims

The menu of [board v22](menu.md) has the body parts of the PC game's shop: bumpers,
skirts, hoods, roof scoops, spoilers, lights, rims and exhausts. It has the wide bodies
too. The car turns in a showroom and wears the part on display. It wears it in the race
too.

## Play

Pick **Body and rims** in the garage. **W** and **S** choose a kind of part, and **A** and
**D** show the next one. The plate turns to where one sees that kind best. In the garage
the part is on the car at once. **E** goes back.

**WIDE BODY** at the end of the list is one piece for both sides, both bumpers and the
skirts, and under it the wheels stand further out. As in the PC game, the car gives up
those three parts for it. They are locked as long as it wears one, and they come back
when it goes.

In the [career](career.md) the same page belongs to the shop. A win unlocks a level of a
kind of part, as in the PC game. **Space** pays a part once and fits it, and from then on
it can be fitted again for nothing. Trying one on costs nothing either, but leaving the
page takes it off again.

The shop never sells a wide body or a **unique** part. They are [prizes](career.md#prizes) of
some events. In the garage they are open like all others.

Every car keeps its own parts, and the career has a car of its own. No part fits another
car. Whoever trades the car in the career gets, for each kind, the first part of the same
level for the new one, or of the best level below it.

## Build

`kits.py` converts the parts of all cars from the player's own copy of the game. Run it
between `courses.py` and `hub.py`. A package without them has the one mesh of each car, no
page for its parts and no showroom.

```powershell
python -B scripts/kits.py --package $pkg --data $data --pictures "$local\parts"
```

`--pictures` draws a sheet for every car, with each part on it. The tool also prints how
many points the car can have, how many corners of triangles, and how far the simplified
parts are from the original ones.

Each of the two cars in the [made-up game](demo.md) has 28 parts to exchange. Two of them
are wide bodies, and a hood, a spoiler and a set of rims are unique.

## From the PC game to the board

A car of the PC game has several thousand triangles, and each part is a model of its own
with several textures. The ARM60 of the board turns the player's car on its own, next to
everything else that it does in the 33 ms of a frame. So `kits.py` packs each part as a
small block.

| Step | What happens |
| --- | --- |
| Offers | The list of parts names the slot, the level, the maker and the model of each one. A car gets those that carry its own name, all rims of its size and all exhausts |
| Visible | A camera looks at the car from all sides, with every choice of the other parts. A face that never shows is left out. What the chase camera of a race can see is marked |
| Simplify | Edges collapse until the part is within its budget. The line along which two parts meet stays where it is, or one could look through the car there. A piece that touches nothing else, such as a third brake light, would vanish first. It comes back with four corners, as long as all such pieces of a part take no more than half of its budget |
| Lamps | A light names the lit or the dark picture of its lamps. What surrounds them often names the same one with a dark material, and that stays dark |
| Texture | The faces are laid out on one small page. Materials, badges, grilles and lamps are painted on it, and paint stays white. The colour comes from the [table of light](looks.md#data). Paint has a second set of places, on the skin of the original car, for [vinyls](vinyls.md#paint-with-a-picture) |
| Rims | The spokes of a rim would take thousands of triangles. A rim becomes a picture on four rings of 14 corners. In a race it is a blur, and the sharp one lies on it in the showroom. The original's mask for the paint comes along behind the picture, see [the colours](looks.md#how-it-works). The black disc that closes the arch behind the original's wheels is larger than the tyre, so it does not count |
| Strips | Triangles become strips, because a corner that two of them share costs its time only once |

| Block | Points | Faces | Texture |
| --- | ---: | ---: | ---: |
| Shell with its windows, doors and mirrors | 510 | 860 | 1024 × 512 |
| The same with a wide body, which has the bumpers and the skirts in it | 816 | 1364 | 1024 × 512 |
| Front or rear bumper | 125 | 210 | 256 × 128 |
| Skirts | 56 | 84 | 256 × 64 |
| Hood | 64 | 96 | 256 × 128 |
| Roof scoop | 40 | 60 | 128 × 128 |
| Spoiler | 72 | 114 | 128 × 128 |
| Headlights or taillights | 30 | 38 | 256 × 64 |
| Four rims with their tyres | 224 | 592 | 128 × 128, and as many shares for paint |
| Exhaust | 26 | 44 | 64 × 64 |

The table has what the simplification may leave. A corner on a seam, or between two materials,
is stored once for each side, and pieces that touch nothing else come on top. So a finished
block can have more points than its line says. The [time of a frame](#showroom) decides.

The roof of some cars has its pillars too, which belong to the shell on others. So the
shell gives the roof a part of its points and faces, by the size of both. Together they
never have more than in the table.

`scripts/shapes.py` packs a block and `src/shape.h` draws it. Behind its head a block has
two lists of points, one for the race and one with every detail for the showroom. Each
point comes with its uses: which corner of a strip it is, and how the light falls on it
there. So the ARM60 computes a point once and writes it wherever it is needed.

| What | Time on the ARM60 |
| --- | ---: |
| A point: turn it, project it and look up its light | 8 µs |
| One more corner of a strip | 2 µs |
| The same for a corner that keeps its light | 0.8 µs |
| A car in a race, about 1,200 points and 2,200 corners | 14 ms |
| The same car when it keeps its light | 11.5 ms |
| The same car in the showroom, about 1,300 and 2,900 | 16 ms |

In a race the ST018 works on the street during that time, so the more detailed car costs
nothing there.

Every second picture of a race also posts the work for the [other processors](workers.md) and
waits for their answers, which takes up to 5 ms. In those pictures the car keeps the light of
the picture before. So it moves 30 times a second, and the shine on it 15 times. A new color, a new
part or another camera changes the light at once, and the showroom never leaves it out.

## Memory

The PowerVR2 has two rows of places, one place in each for every kind of block. A new part
loads into the place that is not on the screen, and the car changes between two pictures.
A wide body lies in the place of the shell. Two numbers in it say how much further out the
wheels of each axle stand.
The [rivals and the traffic](rivals.md) have one simple mesh each.

| Where | Contents |
| --- | --- |
| Disc | Every block once, and for each car two sectors with the list of its parts |
| `0x1be800` | That list for the car on display: place, level and maker of up to 484 parts |
| `0x1a0000` | The end of the save page: two words with the parts of each car, and 19 for the career with what the player has paid for |

A block that cannot be read is left out. The car goes without that part, and the menu
shows the error.

## Showroom

On the garage pages the car stands on a round plate in a hall with light tubes. The
street behind the menu rests as long. `scripts/showroom.py` computes three pictures of the
hall from a few walls and lamps, one for each camera of `src/room.h`: beside the list of
the garage, close for the body parts, and from above for the paints. The PowerVR2 shows
the picture in the place of the sky. The PS1 GPU draws the plate, the car's shadow and
the neon light, which turn with the car.

Every frame of the menu does one long job at most: read a part, mix a paint, fit a tune
or measure the car. That keeps the car turning at 30 frames a second. The slowest frame
of the garage takes 23.4 ms with a converted car, and the slowest one of a race 25.7 ms.

## Checks

| Check | What must hold |
| --- | --- |
| `tests/test_kits.py` | A made-up car in the PC game's own file formats goes through the whole converter. Its shop offers the right parts, no part is too large, seams stay closed, and pipes, lights and plate are in their places |
| `tests/test_shapes.py` | The guest's code, compiled for the PC, puts every point where the converter's model of it does, in the race and in the showroom |
| `tests/test_bodywork.py` | The save page keeps every number, and the trade of a car follows the rule above |
| `tests/test_career.py` | Random careers buy parts by the same rules as in Python |
| `check_hub.py`, body parts | A part of each kind arrives in the car and in the race, and the next boot brings it back. Another car does not have it |
| `check_hub.py`, wide body | It takes the place of the bumpers and the skirts, and those stay as they are until it is gone. A vinyl, the lines of the doors and the decals lie on it. The wheels stand further out, and the race stays the same |
| `check_hub.py`, body shop | The shop sells a part once, and none that is locked or too expensive. The next car has parts of the same levels |
| `check_hub.py`, damaged disc | The car goes without a part that cannot be read |

`hub.py` records a tour of the page as `body.json`, for a [film](menu.md#build).

## Differences from the PC game

| PC game | Here |
| --- | --- |
| The car rolls through a tunnel | It turns in a hall |
| Headlights are full of small pieces | The largest ones, up to half of the budget. The others are left out |
| Paint for the engine | Left out, because nobody ever sees the engine here |
| Wheels turn, and calipers show through the spokes | A blur in the race. The converter draws the disc and the caliper behind the spokes |
