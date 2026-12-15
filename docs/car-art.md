# Player car artwork

`scripts/car_art.py` converts an installed PC car into a bank of 11 transparent
VDP1 sprites. Each sprite contains the car alone. The host converter runs offline.
The guest chooses an angle, places the car and draws the effects during the race.
The conversion contains no captured frames, course backdrop or race telemetry.

## Private inputs

Point `data` at the imported directory containing `Cars` and `Global`. The
converter reads five files from the player's own installation.

| File | Content used |
| --- | --- |
| `Cars/<car>/GEOMETRY.BIN` | Stock LOD A solids, indexed triangles, normals, UVs, material tables and attachment matrices |
| `Cars/<car>/TEXTURES.BIN` | Body detail, badges, tire tread and lit brake reflectors |
| `Cars/PLATES/GEOMETRY.BIN` | License plate geometry |
| `Cars/TEXTURES.BIN` | Rear window manufacturer decal |
| `Global/GLOBALB.BUN` | Four wheel mounts, underbody and license plate textures |

Keep the source media, resulting sprite banks, rendered previews and builds that
contain game artwork private. The source repository includes the compiler and
original synthetic tests. The game's assets and trademarks remain with their owners.

## Conversion and layout

From the repository root, `from scripts.car_art import bake` exposes
`pixels, metadata = bake(data, "RX7")`. A car name must be one of the 20
identifiers accepted by `scripts.convert`. The conversion was tested with
Python 3.12.14, NumPy 2.3.5 and Pillow 13.0.0.

The compiler identifies stock solids by the full name hash and the stored
name prefix. It resolves material groups against 16-bit index buffers and
36-byte vertices. The aligned car type table in chunk `0x34600` supplies
the four wheel positions at offset 288 in each 3,216-byte record. Each wheel
uses its own bearing marker to meet the axle. The bumper's plate and exhaust
transforms place their corresponding solids. Cars with an integrated trunk
or no stock spoiler retain that configuration.

The camera sits 7.8 metres behind the origin and 2.8 metres above the tire
contact plane. The converter fits one lens to all 11 angles of the same car.
Scanline rasterization resolves depth per sample and uses perspective-correct
UVs and normals. The shader uses blue metallic paint, tinted windows, analytic
night reflections and the source textures. The rear window uses the original
manufacturer banner. Three cars use a remapped window chart to handle mirrored
or split texture coordinates. A 3 by 3 sample grid resolves into each output
pixel before the one-bit coverage threshold.

| Value | Meaning |
| --- | --- |
| `pixels` | 402,688 bytes, 11 consecutive row-major views of 176 by 104 pixels |
| Per-view stride | 36,608 bytes, aligned to 8 bytes |
| Pixel word | Little-endian. Zero is transparent. Bit 15 marks opaque RGB, with red in bits 0 through 4, green in bits 5 through 9 and blue in bits 10 through 14 |
| `metadata["views"][i]["yaw"]` | Degrees from -15 through +15 in increments of 3. View 5 faces straight ahead. A positive angle moves the nose right |
| `lights` | Two local pixel positions in left-to-right order, averaged within each lamp cluster |
| `exhaust` | One or two local pixel positions following the car's exhaust markers |
| `parts`, `vertices`, `triangles` | Source part names and assembled mesh counts before clear-lens exclusion and depth testing |

All local positions use the upper-left corner of the sprite as the origin.
The caller should disable end-code detection for direct RGB data because
`0xffff` is a valid white pixel.

The bank covers a fixed chase view. Wheel rotation, body motion, fully
dynamic reflections, damage, arbitrary camera positions and arbitrary
aftermarket parts are outside this compiler's current scope. The lighting
is an original approximation. The converter omits clear outer lamp covers
so the illuminated reflector texture remains visible.

## Verification

Run in PowerShell from the repository root.

```powershell
python -B tests/test_car_art.py -v
$env:NSFU_TEST_DATA = (Resolve-Path ../.nsfu-bh-local/media/data).Path
$env:NSFU_TEST_CARS_FULL = '1'
python -B tests/test_car_art.py -v
Remove-Item Env:NSFU_TEST_CARS_FULL
Remove-Item Env:NSFU_TEST_DATA
```

The first run covers source bounds, indexed geometry, depth and cutouts,
perspective interpolation, shared-edge ownership and pixel encoding.
The second also checks all 20 cars, both illuminated brake clusters,
220 views, attachment bounds, transparent margins and repeatable RX7 output.
Omitting `NSFU_TEST_CARS_FULL` limits the multi-angle check to the RX7.

The format readers extend the project's [conversion code](conversion.md)
and use its texture reader. See the [notice](../NOTICE) for attribution to
Michael Malura's Apache-2.0 re-nfsu project.
