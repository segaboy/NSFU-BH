# Rival cars and traffic

These are the six cars of the v19 package. The menu of board v21 replaces them with the
[rivals and the traffic of the PC game](rivals.md), which are made and drawn in the same
way but look different in every race.

The private 0.8 build converts four stock assemblies into reduced exterior
meshes for the road ahead. The player uses the separate [chase mesh](mesh.md).
The following numbers are per model. A model outside the current view can be
omitted from the list.

| Slot | Car | Paint | Positions | Triangles |
| --- | --- | --- | ---: | ---: |
| Rival 1 | Skyline | Silver with blue stripes | 83 | 124 |
| Rival 2 | Eclipse | Lime | 83 | 124 |
| Rival 3 | Supra | Orange | 83 | 124 |
| Traffic 1 | Golf | Slate | 73 | 114 |
| Traffic 2 | Golf | Cranberry modulation | 73 | 114 |
| Traffic 3 | Golf | Teal modulation | 73 | 114 |

## What comes from the disc

`scripts/fleet.py` uses the stock assembly reader in `scripts/car_art.py`.
It measures the front and rear bumpers, body width, roof height, wheel
mounts, tire dimensions and spoiler bounds. Seven cross sections fitted
to each model's profile form the shell. Wheel contact patches and spoiler
supports have their own positions. The shell closes underneath the car so
the road cannot show through during a pass.

The converter transfers material detail onto separate surfaces for the
rear fascia, rear glass and deck, side panels, roof and bonnet. In each
chart, sample ownership comes from the perpendicular distance to the
original stock surfaces. The compiler interpolates their UVs and normals,
samples lamp lenses, plates, badges, tire walls and window decals, and
uses the available blurred wheel maps. Each car occupies one quadrant of
a shared 512 by 512 linear ARGB1555 texture. The paint choices, stripes
and simplified highlights are specific to this port.

## What runs on the board

`scripts/grid.py` places the atlas at Dreamcast VRAM offset 0x380000.
Four 64 KiB slots beginning at 0x400000 hold centimetre coordinates,
corner references and PowerVR command templates. Templates start with
zero screen positions and depths. The ST018 projects visible vehicles
using the live position, grade, curve and lane for each car. The same
model point can be shared across several UV seams. PowerVR rasterizes
the resulting textured triangles with the player's depth buffer.

The distant models favor a rear chase camera. The opposite doors share
a texture chart. Rims, highlight strips and lamp emission are static.
The wheels and body lack detailed undercarriage geometry, and the front
cap has a dark material. Sharp turns can expose these compromises.

## Verification

Run `python -B -m unittest discover -s tests -p test_fleet.py -v`.
Synthetic checks cover centimetre rounding, wheel mount rejection, chart
isolation, material ownership and triangle budgets. Set `NSFU_TEST_DATA`
to the unpacked data directory to check all four source assemblies,
their atlas and the JSON counts. Keep the atlas, geometry and private
previews outside Git.
