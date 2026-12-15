# Static city conversion

[city.py](../scripts/city.py) reads the local PC track stream and selected route.
It returns three PS1 texture pages, three palettes and the scenery records for
that circuit. All output is private, including the quantized textures and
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
Long surfaces split at about 10 m. Repeating UVs fold onto individual atlas
tiles with a limit of six repeats per axis.

At the guest's draw budget, isolated building triangles would leave holes.
The converter samples street-level facades and high rises separately on each
side. Facades use the selected model's material, height and lateral distance,
with adjacent edges joined and textures fitted to one or two sectors.
A street facade can extend up to two sectors from the sample and an upper
story up to four. Foliage uses complete tree silhouettes at sampled branch
locations. Palms combine the original bark and frond textures. The renderer
therefore shows an approximation of the static city. Exact building
footprints, every shop sign, moving crowds, lighting passes and original
vertex colors are outside this conversion.

## Guest format

Each route sector has a fixed 580-byte record. All multi-byte fields are
little-endian. A 32-bit count precedes up to 16 quads of 36 bytes each, with
unused bytes cleared. The converter ranks large and nearby surfaces first,
boosts signs and alternates ranks from opposite sides. The guest can shorten
the list at distance. A missing sector has count zero.

A quad starts with the 32-bit page number from 0 through 2. Its four vertices
follow in PS1 strip order. Each vertex consists of three signed 16-bit
centimeter offsets from the sector sample, then two unsigned 8-bit atlas
coordinates. The axes are right, up and forward along the route tangent.
The order is top edge first, then the corresponding bottom edge.
The packed route must fit 1 MiB.

Each 256 × 256 page uses 8-bit indices into a separate 512-byte BGR555 palette.
Entry zero marks transparency. Opaque black uses `0x8000`. A page holds four
64 × 64 tiles, 24 at 32 × 32 and 96 at 16 × 16. Frequency, visibility and
material type determine tile size. Lower-ranked materials above the 372-tile
limit are omitted. The conversion sharpens the reduced textures and cools
shadows while preserving highlights and sign colors.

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
