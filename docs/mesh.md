# Live car geometry

`scripts/mesh.py` builds an indexed 3D exterior from the stock PC assets for a
live chase camera. The output contains model-space positions, triangle indices,
surface coordinates, normal vectors, material labels, light and exhaust anchors,
and a PowerVR texture atlas. The hardware-side renderer supplies the camera
transform, current light and paint colour when submitting the triangles.

## Inputs and limits

Use the imported private files and Python dependencies described in
[Player car artwork](car-art.md). The mesh compiler shares its stock LOD A
assembly reader, including the four mounted wheels, actual bumper attachments,
plate, lamps and available stock wing. The compiler starts from the original
indexed triangles for each car. It does not read a sprite bank or a captured
image. Preserve the licenses and attribution in [NOTICE](../NOTICE). Keep
converted geometry, textures, diagnostics and builds using game content private.

The mesh is designed for yaw up to 24 degrees either side of a rear chase
camera. Conversion samples a slightly wider rear arc and several heights,
retaining the visible faces plus surfaces behind cutouts. This step computes
depth and triangle IDs only. The reduced mesh omits occluded surfaces, so a
front-facing or free-orbit garage camera needs a different visibility pass.

The compiler welds duplicate positions at panel seams while retaining separate
UVs and corner normals. Each reduction step compares the geometric error of
collapsing an edge toward either endpoint, weighted by the neighbouring planes
and material boundaries. High-detail areas around the trunk, plate, exhaust,
lights and badges receive extra weight. Edge removal preserves the original
endpoints and rejects folds. Small depth offsets keep the badge and plate
surfaces clear of the reduced bumper.

The local 20-car conversion yielded 641 to 668 positions and 867 to 1,027
triangles per car. The RX7 started with 6,261 triangles and produced 661
positions and 933 triangles. Thin features such as wheel spokes and mirror
stems lose detail in the reduction. Where supplied, the wheel blur texture
covers the rim in axle coordinates. It does not animate wheel rotation.

## Output contract

`mesh.bake(data, car)` returns a five-element tuple. The first three elements
are NumPy arrays. Coordinates are in metres with +X forward, +Y left and +Z up.

| Element | Representation |
| --- | --- |
| `positions` | N by 3 floating-point model coordinates |
| `faces` | T by 3 integer indices into positions, starting at zero |
| `uv` | T by 3 by 2 normalized coordinates, ordered like the face corners |
| `atlas` | 2,097,152 bytes of row-major 1024 by 1024 little-endian ARGB1555 |
| `metadata` | JSON-compatible counts, assembly information, anchors, normals and material roles |

The atlas uses bit 15 for opacity and bits 14 through 10, 9 through 5 and
4 through 0 for red, green and blue. Zero texels represent transparent cutouts.
The texture consumer must honor alpha testing. Each triangle receives a
separate chart sized by surface area and detail, with a sampling guard. Atlas
generation samples source UVs in barycentric surface space. Neutral paint keeps
the door seams, panel shoulders and darker lower lips available for live colour
modulation. Glass, manufacturer decal, lamp, wheel, badge, underbody and
plate colours come from the corresponding materials and texture records.

`metadata["normals"]` is N by 3. `metadata["corner_normals"]` is T by 3 by 3
and preserves the hard edges at material seams. `metadata["materials"]`
contains one of `paint`, `glass`, `metal`, `lamp`, `tire` or `other` per
triangle. `lights` and `exhaust` contain the two brake clusters and one or two
exhaust mounts in model space. `ground_z` is the stock tire contact height.
Project the anchor coordinates using the same live transform as the vertices.

## Tests

From the repository root in PowerShell, run the synthetic checks and then
the private fleet verification.

```powershell
python -B tests/test_mesh.py -v
$env:NSFU_TEST_DATA = (Resolve-Path ../.nsfu-bh-local/media/data).Path
$env:NSFU_TEST_CARS_FULL = '1'
python -B tests/test_mesh.py -v
Remove-Item Env:NSFU_TEST_CARS_FULL
Remove-Item Env:NSFU_TEST_DATA
```

The synthetic tests cover occlusion and transparent layers, geometry reduction,
UV preservation, colour packing, atlas limits and malformed input. The fleet
run also checks each car's topology, coordinates, triangle budget, unit normals,
material roles, atlas bounds and attachment counts. It repeats the RX7 build
and compares the complete result. Omitting `NSFU_TEST_CARS_FULL` limits the
private check to the RX7.
