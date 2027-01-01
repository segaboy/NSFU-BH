# Static city conversion

[city.py](../scripts/city.py) reads the local PC track stream and selected route.
It returns three PS1 texture pages, their palettes, the scenery records for
that circuit and, for v19, a [store of wall pictures](#pictures-loaded-on-the-way).
All output is private, including the quantized textures and
positions. No media files are included in the source tree.

The converter requires NumPy and Pillow. The synthetic tests run without game
data. Set `NSFU_TEST_DATA` to include a conversion of the imported 1001 circuit.

```powershell
python -B tests/test_city.py
$env:NSFU_TEST_DATA = (Resolve-Path ../.nsfu-bh-local/media/data).Path
python -B tests/test_city.py
Remove-Item Env:NSFU_TEST_DATA
```

## Source geometry

The format reference is Michael Malura's [re-nfsu at 7587ed4](https://github.com/maluramichael/re-nfsu/tree/7587ed4545e868df5ebd21ecae57d0c695b1506e),
specifically `engine/assets/scenery.cpp` and `engine/assets/solid.cpp`. See
[NOTICE](../NOTICE). The Python reader uses the following records from
`Tracks/STREAML1RA.BUN`.

| Record | Fields used |
| --- | --- |
| `0x34102` | Each 72-byte model slot holds up to six solid hashes. Buildings prefer the third slot's simpler silhouette when present. |
| `0x34103` | A 48-byte instance holds bounds, slot, three translation floats at offset 16 and a row-vector 3 × 3 signed matrix at offset 28. Divide matrix values by 8192 before applying translation. |
| `0x134011`, `0x134012` | Solid name hash, name, texture count and the trailing hash/pointer pairs in the texture table. |
| `0x134900`, `0x134b01` | Vertex count and 128-byte-aligned data. A static vertex contains XYZ, color and UV. The converter uses XYZ and UV. It skips the 60-byte skinned format. |
| `0x134b02`, `0x134b03` | A 60-byte draw group supplies the index count, texture slot and first index. Each triangle uses three 16-bit indices. |

The route uses the same start-line rotation, centerline samples and height
queries as [road conversion](conversion.md). The converter filters duplicate
placements and selects large, nearly vertical triangles near the track. It fits
upright rectangles from their long diagonals. Detail geometry such as signs
and railings keeps the source UV orientation and cropping where possible.
Long surfaces split at about 10 m. For the boards before v19, repeating UVs
fold onto individual atlas tiles with a limit of six repeats per axis. On v19
a [texture window](#pictures-that-repeat) repeats them.

At the guest's draw budget, isolated building triangles would leave holes.
The converter samples street-level facades and high rises separately on each
side. Facades use the selected model's material, height and lateral distance,
with adjacent edges joined and textures fitted to one or two sectors. On v19
they keep the size that the picture has in the source.
A street facade can extend up to two sectors from the sample and an upper
story up to four. Foliage uses complete tree silhouettes at sampled branch
locations. Palms combine the original bark and frond textures. The renderer
therefore shows an approximation of the static city. Exact building
footprints, every shop sign, moving crowds, lighting passes and original
vertex colors are outside this conversion.

The source draws both sides of a polygon, so letters read backwards from
behind. Most signs hide that with a plate at their back. The converter works
out what a driver sees before a sign, in the direction of the course. That is
24 m before a sign beside the street. A sign farther away leaves the picture
earlier, so the driver looks at it from twice its distance to the route. The
converter keeps the plate if the driver comes from behind and the letters if
not. The picture of a sign without a plate is turned around. So is the writing
on shop fronts, notices, buses and crates, which `WRITING` in `scripts/city.py`
finds by name. Arrows and chevrons have to go on pointing the same way.

Railings and beams more than 2 m above the street are kept only if they cross
it from side to side. One beam in two halves then stands for all of them, on a
post at either side of the street. The upright cards of a viaduct along the
street would hang in the air.

## Guest format

Each route sector has a fixed 580-byte record. All multi-byte fields are
little-endian. A 32-bit count precedes up to 16 quads of 36 bytes each, with
unused bytes cleared. The converter ranks large and nearby surfaces first,
boosts signs and alternates ranks from opposite sides. The guest can shorten
the list at distance. A missing sector has count zero.

A quad starts with the 32-bit page number from 0 through 2, or on v19 with a
[texture window](#pictures-that-repeat). There a sector has no more than ten quads,
and [the words behind them](#a-palette-for-each-picture) name the page and the palette. Its four vertices
follow in PS1 strip order. Each vertex consists of three signed 16-bit
centimeter offsets from the sector sample, then two unsigned 8-bit atlas
coordinates. The axes are right, up and forward along the route tangent.
The order is top edge first, then the corresponding bottom edge.
The packed route must fit 1 MiB.

Each 256 × 256 page uses 8-bit indices into a separate 512-byte BGR555 palette.
Entry zero marks transparency. Opaque black uses `0x8000`. A page holds four
64 × 64 tiles, 24 at 32 × 32 and 96 at 16 × 16. Frequency, visibility and
material type determine tile size. Lower-ranked materials above the 372-tile
limit are omitted. This is the layout before v19. The conversion sharpens the reduced textures and cools
shadows while preserving highlights and sign colors.

## V17 skyline and streets

The ST018 projects the city from a 2.60 m eye height and a 6.70 m trail before camera motion, or from 2.10 m and 5.40 m with the [close camera](menu.md#options). The ground pass chooses crossings from width, curvature and sample spacing. Their widened asphalt and striped approaches are visual detail only. The guest keeps collision widths from the course. It queues colored shop highlights and lamp reflections until the road has been drawn, then projects vehicles with a shared 400 px lens. The grade and bend replies are described in [road jobs](road-jobs.md).

The new VDP2 bitmap is 1024 by 256, one little-endian direct-color word per pixel. Bit 15 selects opaque color. The ST018 writes a wrapped heading offset and a small vertical camera offset into the Saturn registers. A slower Dreamcast plane supplies the clouds and moon. In the incremental package the eighth course uses a transparent Saturn plane, its previous panorama and guest-side wall depth.

## v16 road rendering

Use `city.bake(data, track, ta=True)` with `NSFU_TA` on the ST018. The
256 × 256 texture pages and 580-byte sector layout remain unchanged. The
default converter and compiler settings retain the v15 path.

The converter rejects low detail hidden by a street-level facade, distant
slivers and unsupported wall fragments. Adjacent billboard rows rejoin
where the geometry and UVs meet. If the circuit leaves enough atlas space,
64 small slots become four 64 × 64 tiles per spare row. Billboard lettering
gets priority in these larger tiles. The converter lifts shadow colors and orders
the visible surfaces within three distance groups. The guest draws up to
three panels in the distance, six in the middle and ten nearby. It reverses
the chosen prefix so that a sign in front of a facade can cover it. This
approximation can still produce overlap errors at sharp turns.

The guest interpolates the current grade and bend at the camera position.
It continues the preceding road sector through the bottom of the frame,
subdivides the nearest road to one-meter intervals and clips its texture
coordinates along with its position. The center stripes use a narrow
separate strip in the foreground. Road widths still come from the collision
samples. Lamp reflections are queued until all asphalt strips have been
drawn. Three subtractive patches form the contact shadow under the player.
The rear axle moves about 1.75 screen pixels per degree of steering. The
front beams follow the nose, while the tail reflections and skid marks trail
the rear axle.

## Street blocks in 0.8

The four-car build calls city.bake with ta=True and urban=True. Older
conversions keep the previous format and shading. The compiler groups
adjacent street faces by source material, roof height and setback. A break
in the run exposes a textured side wall. The frontage follows the sampled
street alignment with clearance outside the racing surface. An upper tier
sits at least 2 m behind the lower wall at the sector center. The finished
street blocks retain the selected source facade materials and approximate
the footprint. The shop bays, trim and perpendicular walls are fitted
geometry. The conversion lifts existing bright window and sign texels
before palette quantization and preserves transparent cutouts.

The sector stride stays at 580 bytes.
Ordinary details, signs and foliage retain the four original vertices.
For a street block, the top two vertices give the leading and trailing
outer corners. The lower pair supplies the two recessed glass X positions
and floor heights. The two depth words that previously repeated the top
pair instead carry a marker and the outer return X coordinate in cm.
The marker is -30000 through -29993 and selects one of eight trim colors.
All four UV pairs keep the source mapping.

ST018 transforms the side wall and storefront into camera space independently
of the front plane. Below the 3.6 m lintel the glass steps back 85 to 130 cm.
The PS1 draws the glass, piers, underside and luminous lip near the camera,
then the street pass can project the corresponding wet reflection. Return
walls use a cooler, darker material and stop at 98 m. The closer 82 m and
58 m limits control parapets and shop details. Farther away, one wall
covers the whole elevation. Like the original city pass these are ordered
PS1 polygons. Overlap on tight curves and sudden detail changes remain
possible. The layout does not reconstruct the complete PC building mesh.

## Pictures that repeat

The source repeats a small picture along a wall: bricks, windows, a fence. Until
0.16 a facade showed one copy in every one or two sectors, however large the
picture is in the source. With `urban=True` the first word of a quad is now the
texture window command of the PS1 GPU.

| Bits | Meaning |
| --- | --- |
| 31 to 20 | `0xe20`, the command |
| 19 to 15, 14 to 10 | Where the tile begins, V and U, in steps of 8 pixels |
| 9 to 5, 4 to 0 | Which coordinate bits come from there, V and U. A tile of S pixels has 32 − S / 8. Zero turns the window off for this direction. |

The coordinates of such a quad count from the first copy and end at 255. A
picture that repeats often can therefore only have a small tile. None repeats
more than eight times on a panel. Smaller patterns become larger. The [street program](../src/architecture.h)
sends the window before each wall and turns it off after the last one. A window
needs its tile at a multiple of the tile's own size, and `_places` looks only
there. The edges of a tile are scaled together with the opposite ones, which hides
the seam.

`_fronts` lays the picture of a facade out along the whole of it, at the source's
metres per repetition. A front ends with a whole copy. With less than three of
them it may end after a half, and with less than one after a quarter. Writing is
never cut. The upper and lower storeys keep the part of the picture
that they show in the source. Pictures that lie on their side are turned in the
atlas, because the guest lights a wall by the height in its picture.

The game adds lit windows and neon tubes to the wall behind them. The texture
record says so in its blend byte, and the wall has the same name without the
ending. The converter adds the two pictures. Glows around lamps are left out.
Fences and guard rails over the street do not count as a bridge.

A tile is 32, 64 or 128 pixels wide and 32, 64 or 128 high. It has one size on the
whole course. `_views` looks at every panel from seven places along the real course, with
the lens and the drawing limits of the street program. `_shapes` then gives the
memory out in steps, each to the picture that gains the most from it. What
counts is the area on the screen, how far the tile is from the picture, and how
large its pixels become. Pictures with writing count twice.

The GPU draws without perspective, so a picture bends along a wall that comes
close to the camera. `wall` in `src/architecture.h` therefore draws the far half of
such a wall by itself, then half of the rest, and so on, until both ends of a piece
are about as far away. The corners in between lie where perspective puts them. The
GPU also draws every panel as two triangles, and a picture bends where they meet. So
a piece with one end much taller on the screen than the other is cut into two or
four strips. House fronts, shop windows, side walls and signs all go this way.

## A palette for each picture

Until 0.17 all the pictures of a page shared 255 colours, up to 150 pictures on one
page. Now each picture has a palette of its own with 16 or with 256 colours. With 16
a pixel takes half the memory, so a tile can have twice as many of them. Bricks,
windows and leaves lose nothing by it. Signs with many colours and walls with a
soft light on them get 256.

The street program finds page and palette behind the quads of a sector:

| Offset | Content |
| --- | --- |
| 0 | How many quads there are, at most ten |
| 4 | The quads, 36 bytes each |
| 364 | A word for each quad, as a polygon of the PS1 has them: the palette in bits 16 to 30, X / 16 + 64 Y, and the texture page in bits 0 to 8 |
| 404 | Unused, 176 bytes |

The palettes lie below the visible picture, in the first 640 halfwords of rows 480
to 499. A row has room for two large palettes and seven small ones. Columns 512 to
527 stay free, for [spray.h](../src/spray.h) has the mask of the spray there. That is
enough for 780 pictures, 40 of them with 256 colours. The road, the lights and the
instruments keep their palettes in rows 500, 504 and 511.

`_losses` finds out what a picture loses with each size and what it loses with 16
colours. `_shapes` compares what a step brings with the bytes that it takes. A
picture that repeats more than four times across a panel can only be 32 pixels wide.
It gets 256 colours, because a cell with 16 is 64 pixels wide.

[converted.py](../scripts/converted.py) adds the words to the scenery of an older
package. There each page still has one palette, in rows 501 to 503.

## Pictures loaded on the way

The GPU's memory has room for 192 cells of the walls. A cell takes 1 KiB, 16 halfwords in
each of 32 rows. That is 64 × 32 pixels with 16 colours and 32 × 32 with 256. Until
0.17 all walls of a course had to share this room. Now it holds what stands around
the car. The rest waits in Dreamcast main RAM. The ST018 has a window of 1 MiB there,
and the disc drive of the later boards can fill it.

`pictures.bin` starts 64 KiB into the window and has up to 960 KiB:

| Part | Content |
| --- | --- |
| First cell | The byte where the plan begins. The last sector that has all of its pictures. Then the number of the cell that lies in each of 16 × 16 places of the GPU's memory, from x = 768 on |
| Other cells | 1 KiB each, and the first one has the number 1. The cells of a picture follow row by row |
| Plan | Ten words for each sector, one for a panel: the first cell of its picture in bits 0 to 9, its place in bits 10 to 17, its width and height in cells in bits 18 to 20 and 21 to 23 |

[pictures.h](../src/pictures.h) runs before the street is drawn. It looks 18 sectors
ahead, two more than the street has, and sends the GPU each cell that is not in its
place. There is nothing to do until the car reaches another sector. If that is the
next one, only the ten panels that have just come into view can lack anything. Once
a frame has sent eight cells it starts no other picture. On all 52 courses six
would do at 96 m/s, and at 24 m/s backwards.

When a race starts again, the car jumps. The next four sectors then get everything at
once, and the walls behind them follow within a few frames. A frame has time for
about 80 cells, so `_loaded` leaves the first four sectors of a course no more than 72.

The notes in the first cell say what is in the pages, so it does not matter how the
car got there. But they have to be right. The [loader](menu.md#how-it-works)
therefore reads the pages and the store together or leaves both alone.

`_stays` finds out for each picture where the car can be while it has to be in
memory. `_shapes` sees to it that there is room for all that is needed at any
one place. `_places` gives each picture a place for every stretch of the road that needs
it, the large ones first. It never moves during one. If one of them finds no place
that is large enough, `_shapes` has to make do with less on that stretch.

## Hills

Each sector of the road climbs or falls by its own slope, and the camera [tips with the road](jumps.md#what-the-picture-shows).
`JOB->tilt` says how much of every slope it takes along, so a long hill looks like a level road from there, and the
place where the picture vanishes stays on the same row. What belongs to the far distance moves instead: the clouds,
the towers and the dark ground. `sky_step()` in `src/motion.h` works out where, and the ST018 writes it to three chips.

The street program draws from the far end to the near one, so a crest covers the street behind it by itself. Not so
the lights, which are added at the end. `crest()` keeps the highest row that the nearer road has reached, and
no lamp, no pool of light and no light of a car below it is drawn if it lies farther away. In a
[gap](jumps.md#the-flight) the program leaves out the road with its kerbs, barriers and rails, and the sides of the street go on.

Both programs are nearly full: the one ahead has 15,512 of its 15,616 bytes, and the one for the look back 15,588.
The rows of the road lie in the ARM60's memory behind the lights for that reason.

## The look back

While the key for it is down, the camera stands in front of the player's car and looks
at what comes from behind. The street behind the car is as large a job as the one ahead, so
the ST018 draws it the same way. But its program fills the 16 KiB of its own memory. So there
is a second program, made from the same source with `NSFU_BACK`, in which the road runs the
other way and left and right change places. Both wait in the ARM60's memory at `0x1c7000`,
with 15,616 bytes for each. The last 32 bytes of the ST018 have the routine that copies one of
them over the other, [swap.c](../src/swap.c). That takes 0.55 ms, once when the key goes down and
once when it comes up. The stack lies between the two, 736 bytes for the 592 that it needs.
The camera at the roadside for [long jumps](jumps.md) uses the second program, too.

The second program does more than turn the coordinates:

| Part | Behind the car |
| --- | --- |
| Walls | A panel has its ends the other way round. A board across the street does not, or its writing would be mirrored: `city.py` marks it with a bit behind the words of its sector |
| Return walls, shop windows, barriers, kerbs, crossings | They belong to the same sector as in the view ahead, so nothing moves when the player looks around |
| Pictures of the walls | They are the ones of the last 16 sectors. The plan has room for what a car sees ahead of it, so two of them may want the same place. The nearer one gets it, and the wall of the other one stays dark, like a house without a lit window. A frame loads up to 40 cells |
| Skyline | The other half of the same picture |
| Other cars | They turn their front to the camera, with the [headlights](rivals.md) on |

Afterwards the pictures ahead come back within five frames, the four nearest sectors at once.

The ARM60 draws everything else for the turned camera, the player's car from the front with
its headlights first of all. The mirror and the arrows for cars beside the player rest
meanwhile, and so do spray, light trails and flames. A car that is on the left of the picture
sounds from the left. The race itself never knows where the player looks.

## The blur at speed

From about 125 km/h on, the city smears away from the point that the car drives to, and the more the
faster it is. The cars, the instruments and the barriers of a drag strip stay sharp, and so does
the far end of the street. How strong the blur gets follows the PC game, as re-nfsu reads it in
`speed_blur.cpp`: it grows from 90 km/h on, and the edge of the picture smears over 23 of its 320
pixels at most.

The PC game mixes sixteen places of the picture for every pixel. The PS1 GPU cannot do that, but
its picture lies in the same memory as its textures, and it can mix two colors half and half. So it
draws the finished street once more over itself, a little larger. Each time the way of a pixel
doubles, and one to three times make two to eight places. The ARM60 asks for this in
[blur.h](../src/blur.h) as soon as the ST018 has drawn the street, and before anything else goes
on top of it. The other cars, the player's car and the sky come from other chips.

| What was in the way | What the guest does |
| --- | --- |
| The chip mixes a texture only where its pixels have a mark | The ST018 turns the mark on in front of the street, and behind the pictures of the walls that it sends. The word for that comes from the ARM60 |
| The chip draws from the top down and reads what it has just drawn. Over the sky a trail would never end, and it hid the skyline | Above the middle of the picture, each pixel comes from a line below that is still to be drawn. On the road the trails may get longer |
| Beside the far end of the street, which stays sharp, a bridge broke: its ends moved up and its middle did not | Only the 126 lines above the middle of the picture stay sharp there. Higher up all columns move by the same number of lines |
| Black pixels of a wall are see-through, and the sky behind them gives the city its color. With the mark they are black | Before the blur, two tables of colors go over the picture. They turn black into the color of the night sky |
| An average drops a half at every other pixel, so the road got darker with each layer | The same tables add what the layers will drop |

At speed this takes 0.7 to 1 ms of a frame, and 1.8 ms at most. On the PC it costs nothing that
can be measured since BootHush `59b7884`, which draws such layers in whole lines. Older revisions
make the same pictures and take about 18 percent longer for a fast race. The switch is called SPEED BLUR and
stands below the [instruments](menu.md#instruments) in the options. The v19 package has no options,
so the blur is always on in the races of its garage and its courses. Its first race comes from the
small program without a menu, which has no blur, no smoke and no sparks. `tests/test_blur.py` has a
small model of the chip and follows every pixel of every layer. The case `speed blur` of [`check_hub.py`](menu.md#checks) compares two races
with and without it.

## Roadside

[roadside.h](../src/roadside.h) adds barriers, posts and cabinets behind the
kerb on v19. The sector number picks them, so they never move. A barrier is
drawn with each strip of road and shares its kerb vertices. The game's wall
is unchanged. A rail behind the pavement is chosen from the course alone and
slopes down over 8 m where it starts or ends. The light of a shop falls on
the road at a distance set by the road's width, in front of any rail.
[foreground.h](../src/foreground.h) holds the effects around
the player's car, which the ARM60 draws. `tests/test_street.py` runs the
complete street pass on a synthetic road and reads the GPU packets.

Run the following synthetic checks from the source root. The command test
compiles the guest header against a counting harness when a C compiler is
available. It checks projection, a lit shop corner, distance reduction
and offscreen rejection. The other tests cover both sides of the street,
upper-tier setback, material alpha and the packed field offsets. They also step
through every coordinate of a repeating wall the way the GPU does, and check that
no two tiles share a pixel.

~~~powershell
python -B -m unittest discover -s tests -p 'test_city*.py' -v
~~~

## Look at all streets

No check says whether a street looks right. `scripts/survey.py` lets the [test driver](menu.md#checks) race the
courses of a finished v19 package and puts a picture of every fourth second on one sheet for each course:

```powershell
python -B scripts/survey.py $pkg "$local\sheets" --jobs 4
```

A sheet of a two-minute race has thirty pictures, each with the second of its race. `--courses` takes the numbers of
some courses, and `--every` another number of seconds. Sheets of the real game show its streets, so keep them on
your PC.

`scripts/grounds.py` looks down on the original itself, up to 40 m to both sides of a course. It says how much room there
is between the pavement and the first wall, what lies there by the names of its pictures, with its colour and height, how
much of it has no floor at all, and which surfaces the road has. The last line adds up all courses: what lies how many
metres beside the middle. `--pictures` also draws each course from above with its bends taken out:

```powershell
python -B scripts/grounds.py --data $data --courses 1001 1102 --pictures "$local\grounds"
```
