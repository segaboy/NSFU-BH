# Live chase model on v17

## Division of work

| Device | Work in 0.8 | How to check |
| --- | --- | --- |
| ARM60 | Simulation, camera, transforms, color and list submission | Compare VRAM command records at two steering angles |
| Dreamcast PVR2 | 32 by 32 tile bins, texture mapping, depth, RGB565 target and composite | Render, FIFO, DMA, tile, texture and visible pixel counters |
| ST018 and PS1 GPU | ST018 transforms six other cars into PVR2 lists. PS1 draws the road, panels, shadows, wet reflections and HUD | GP0 command traffic and controlled surface mask |
| Saturn VDP2 | Independent 1024 by 256 skyline behind the road | Separate preload mask, scanout and scroll checks |
| Saturn VDP1 | Place brake, reverse and boost sprites on projected mounts | Lamp sheet mask and visible sprite counters |
| Sega 32X VDP | Mirror scanout on alternating banks | Byte and pixel checks with scripts/mirror.py |

## From mesh to frame

The offline [mesh compiler](mesh.md) builds a reduced exterior, materials and a 1024 by 1024 surface atlas. The converter stores Q10 metre coordinates, the UV seams attached to each position and an index into the material response table for each corner. The atlas contains texture charts. The preloaded TA list contains strip flags and UVs, with all positions, depths and colors zeroed. No rendered player views are stored. The [rivals and traffic](fleet.md) share a separate atlas compiled by scripts/grid.py. The ST018 builds each visible car's pose from its own road tangent, height, steering angle and separation. All seven cars share a 400 px pinhole lens, 6.70 m trail and 2.60 m eye height before live motion. The [close camera](menu.md#options) has 5.40 m and 2.10 m. A synthetic test checks all six other slots across a lap seam. At very close range the bodies can appear to touch before the collision boxes meet.

ARM60 poses the car from the two physics steps completed for this frame. It rotates each position by the live steering angle up to 24 degrees in either direction. Camera distance changes with speed and boost. The guest projects each position using fixed-point matrix arithmetic and tables of scalar sine, cosine, reciprocal and FP32 conversions. It writes projected coordinates with four fractional bits, positive reciprocal depth, modulated color and additive highlights to each attached TA vertex. Glints depend on surface orientation, steering, finish and distance. The guest retains the transformed list while those inputs remain unchanged. The guest transfers the visible field lists, pushes the player's polygon header to the FIFO and submits the player list and end marker. All seven share the same depth buffer. A close pass can add a foreground transparency mask to keep instruments legible. The 32X rear image still uses small vehicle stamps.

| Dreamcast VRAM byte offset | Resident data |
| --- | --- |
| 0x000000 | Panorama, 1024 by 480 RGB565 |
| 0x100000 | ARGB1555 surface atlas |
| 0x300000 | Counts, mounting points, vertex positions and corner references |
| 0x340000 | 32-byte vertex records and a 32-byte terminator |
| 0x380000 | 512 by 512 ARGB1555 field atlas |
| 0x400000 | Four 64 KiB records with vertex references, polygon header and TA packets |
| 0x440000 | Projection tables, rotation lookup and near-pass instrument mask |
| 0x480000 | Two additional 64 KiB civilian records with independent corner colors |
| 0x500000 | 640 by 480 RGB565 target with zero as the board transparency key |

The PVR2 model clips samples to the target, bins primitives, depth-tests reciprocal depth and performs Gouraud shading with perspective-correct bilinear sampling and punch-through alpha. The DMA adapter and several keyed layers are specific to this board. The emulator performs rendering synchronously and does not model full Dreamcast timing, tile memory contention, an SH-4 driver or the complete retail graphics pipeline. A positive guest frame count alone cannot establish real-time host performance.

## Reproducing evidence

Set NSFU_TEST_V16 to the private package and run the regression suite in the README. The layer command changes each atlas, the lamp textures, panorama, road and instruments in isolated copies. Check for a local visual change in the intended region, identical simulation and audio, and nonzero counters. The film audit separately checks the boot segment hashes against the supplied package. GPU totals in the monitor accumulate over the run. The frame duration includes work from the other emulated devices.
