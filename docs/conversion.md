# Building the road, city and vehicle

Run these commands in the project directory after [importing your copy](media.md). Set
`$data` to the folder containing `Cars`, `Global` and `Tracks`. Keep the generated
header, surface tile, manifests and programs that include them private.

```powershell
$data = (Resolve-Path ../.nsfu-bh-local/media/data).Path
python -B scripts/convert.py --data $data --track 1001 --car RX7 --out ../.nsfu-bh-local/check/course.h
python -B scripts/convert.py --data $data --track 1008 --car SKYLINE --out ../.nsfu-bh-local/check/alternate.h
python -B scripts/convert.py --fixture --out ../.nsfu-bh-local/check/training.h
python -B tests/test_convert.py
$env:NSFU_TEST_DATA = $data
python -B tests/test_convert.py
Remove-Item Env:NSFU_TEST_DATA
```

The first run of the tests uses original synthetic data, including a square course,
a box mesh, markers for roadside objects and a four-color DXT3 test pattern.
The environment variable enables one additional local test of all supported circuit
and car conversions. The original training course and car require `--fixture`.
The importer rejects missing real assets instead of inserting training geometry.

## Provenance and conversion boundaries

The format reference is Michael Malura's [re-nfsu at 7587ed4](https://github.com/maluramichael/re-nfsu/tree/7587ed4545e868df5ebd21ecae57d0c695b1506e).
See [NOTICE](../NOTICE) for attribution. The C++ readers and spatial algorithms
have been adapted into bounded, standard-library Python for offline conversion.
The tool reads files only from the supplied directory. No upstream binaries run.
The anvil utilities used by upstream are unnecessary for these readers.

| Upstream source under `engine/` | NSFU-BH implementation | Limits |
| --- | --- | --- |
| `assets/chunk.cpp`, `assets/jdlz.cpp` | `convert.unpack`, `convert.chunks` | 128 MiB per file and decoded stream. At most 500,000 chunks and 20 levels per walk. |
| `assets/track_data.cpp`, `game/route.cpp` | `convert.centreline`, `convert.sprint_line`, `markers.race_gates`, `markers.sprint_gates` | First forward route of a track, driven either way. Alternate branches and zone logic omitted. |
| `assets/collision.cpp`, `physics/track_collision.cpp` | `convert.ground_and_walls`, `hills.survey` | One height of the road for each metre, its gaps, and a symmetric barrier distance. The full polygon soup and obstacle meshes are omitted. |
| `assets/scenery.cpp`, `assets/solid.cpp`, `core/hash.h` | `convert.scenery_flags`, `convert.car_shell` | Per-side lamp and building proxies. The stock shell is reduced to ten sections for a rear chase camera. |
| `assets/texture_pack.cpp`, `scene/city.cpp` | `surfaces.bake` | One native 64 × 64 road mip. Shared across these circuits, independent of original per-face UVs. |

Every call recomputes the header instead of trusting an old cache. A sibling
`*.manifest.json` records SHA-256 of the three source files, the converter and
gate code, the generated header, the selected IDs and the conversion counts.
Validation runs before writing. Each output replaces its previous version from
a temporary directory on the same volume. A damaged source leaves the last
successful header intact. Use an ignored `out/` path or a private sibling folder.

## Geometry on the board

The converter locates the original start and split markers on the forward path
and rotates the samples to start at the line. It follows the route's distances
and a 16-step Catmull–Rom arc-length table per span. The nearest whole number of
8 m sectors limits lap length error to 4 m. Two split fractions use Q24 units.
The guest sees an eight-byte record for each sector.

| Field | Meaning |
| --- | --- |
| `bend` | Signed change in heading, in milliradians. Right is positive. |
| `slope` | Rise in centimetres from the start of this sector to the next. At most 400, and 55 on a drag strip. |
| `width` | Distance in centimetres from the spline to the nearest qualifying side wall. |
| `scenery` | Bits 0–1 mark left/right lamps, 2–3 left/right buildings, 4–8 and 9–13 building heights in 3 m units, 14–15 lamps taller than 8 m. |

The offline collision sampler reconstructs the fixed-point coordinates of
triangles and quads. It intersects the route with upward ground faces, for every
metre and up to 12 m to both sides, and `scripts/hills.py` follows the road through
the heights that it finds. [Hills and jumps](jumps.md#where-the-heights-come-from)
tells how. Drag strips have a [search of their own](drag.md#lanes-and-walls). A
perpendicular ray across the road selects the closest wall from 2.5 to 24 m.
Where no suitable wall is found the proxy defaults to 12 m on each side.
The guest handles steering, collisions, visible sectors, projection, camera
offsets and draw commands. It can limit the intensity of sharp bends in the
reduced perspective.

A course with a sector steeper than 55 cm gets `COURSE_HILLS`, and one with gaps
`COURSE_JUMPS` and the table `course_jumps`: the sectors where each ramp begins,
where the road ends, and where it goes on. Both are compiled into its race program.
`drivers/jumps.json` of a package has the gaps of its courses for the checks. With
`--reuse` the roads of the circuits come from the old cache, without hills, unless
`--scenery` names the game data.

For city placement, the converter resolves the first nonzero level-of-detail
hash of each instance's slot against the shared stream's solids. It assigns
lamp and building bounds to the nearest sector within 32 m and 80 m respectively.
One instance per type and side survives, with the greatest height on overlaps.
The skyline and facade styling are original guest graphics.

The stock car uses the original base, body, roof, hood, trunk where present,
skirt, bumpers and lamps. Their indexed triangles are sliced from nose to tail.
Widths, shoulder lines and roof extents are quantized to centimetres with an
approximate 17 cm origin height. Ten sections feed a 254–298 triangle shell,
depending on the stock wing and lamp style. The renderer uses a rear bumper
sampled across the car, a simplified wheel envelope based on the wheel solid,
glazing, and simplified lights and wings fitted to the named stock parts.
The paint palettes, trim, plate and exhaust details are original. The reduction
omits the original liveries, decals, complete chassis, cockpit, damage and
upgrade shapes. The shell faces are ordered for the rear view and use positive
X right, Y up and Z forward. The synthetic training car has 68 triangles.

## Road surface

`surfaces.bake(data, track, out)` reads the shared `Tracks/STREAML1RA.BUN` TRACK
texture pack. The square `RDP_INTERSECTMIDTILE` appeared in the material slots
of 10,803 source triangles across the supplied city stream, including road
meshes. The selection covers a common pavement material. It does not reproduce
individual strips, wet reflections or light maps. The converter verifies the
pack key, name hash, GPU entry and full mip range. It reads mip index 3 of the
512 × 512 DXT3 texture, skips alpha and reduces colors to 5 bits per channel.
The 8,192-byte little-endian tile uses red in the low five bits and preserves
opaque black with the PS1 mask bit. The returned metadata includes the source
and output digests. Only a fixture build uses generated asphalt.

## More courses and the other direction

`scripts/courses.py` converts more than the eight circuits. Tracks 1102 to 1109
are sprints. 1201, 1202, 1206, 1207, 1210 and 1214 are drag strips, and 1301 to
1308 are drift tracks. A course number from 2000 on is a track in the other
direction: 2001 is 1001 backwards. The strips and drift tracks lie in other parts
of the city, each with its own stream file and textures.

A drift track is a loop like a circuit. A strip has [lanes and walls](drag.md#lanes-and-walls)
on top of what a sprint has.

A sprint or a strip starts at its own start line and ends at its finish line. The
guest treats every course as a loop of sectors, so such a street is stored in
three pieces.

| Sectors | Street |
| --- | --- |
| 0 to `COURSE_FINISH` | The race |
| `COURSE_FINISH` to `COURSE_SEAM` | What lies behind the finish line, 18 to 40 sectors. Finished rivals stop there |
| `COURSE_SEAM` to the end | What lies before the start line, 18 to 24 sectors. The mirror shows it |

The renderer looks 17 sectors ahead and the mirror 16 back, so the player never
sees the seam. Where a route ends within that distance, it goes on straight.
The road does not bend or rise from one side of the seam to the other.

A reversed circuit starts at the track's `BackwardStartLine` marker and passes
its splits in the opposite order. A track without markers starts at 5% of its
route, as upstream. Its splits lie at 33% and 66%. A sprint without a finish
marker ends 95% behind its start.

## Conversion checks on the supplied edition

All eight circuits supplied the three expected gates. Direct ground counts
are polygon hits before gap handling. Bridged counts include rejected samples
where a jump crossed another road. Each circuit had distinct sector data. This is
the count of the sampler up to 0.32.0, which looked once in every sector.

| Circuit | Length (m) | Nodes | Sectors | Direct ground | Nearby edge | Bridged | Wall hits | Lamp sectors | Building sectors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1001 | 4410.57 | 99 | 551 | 520 | 17 | 26 | 521 | 149 | 244 |
| 1002 | 3965.66 | 30 | 496 | 467 | 29 | 24 | 480 | 176 | 267 |
| 1003 | 3318.27 | 30 | 415 | 365 | 50 | 0 | 392 | 232 | 122 |
| 1004 | 3138.59 | 35 | 392 | 346 | 38 | 24 | 337 | 151 | 91 |
| 1005 | 3117.03 | 33 | 390 | 340 | 41 | 17 | 366 | 132 | 157 |
| 1006 | 2910.50 | 37 | 364 | 273 | 67 | 40 | 297 | 139 | 170 |
| 1007 | 3127.59 | 27 | 391 | 314 | 30 | 50 | 340 | 73 | 185 |
| 1008 | 3121.39 | 21 | 390 | 287 | 52 | 59 | 328 | 79 | 165 |

The RX7 file matched upstream's 399-solid count. Ten selected parts supplied
3,113 vertices and 2,919 triangles. A further 514 wheel vertices and 144
spoiler vertices informed the envelopes. The route reader decoded 12,253 collision
polygons for 1001 and inspected 21,461 shared placements. Repeated complete
1001/RX7 and 1008/SKYLINE conversions matched byte-for-byte within the same
environment. The independent private test found 20 distinct converted shells.
These are asset-reader checks. Gameplay qualification is separate.

Supported car IDs follow the game's own directory names, including `PEUGOT`.

```text
240SX 350Z CELICA CIVIC ECLIPSE FOCUS GOLF IMPREZA INTEGRA LANCER
MIATA NEON PEUGOT RSX RX7 S2000 SENTRA SKYLINE SUPRA TIBURON
```
