# Live chase model on v16

## Division of work

| Device | Work in 0.6 | How to check |
| --- | --- | --- |
| ARM60 | Simulation, camera, transforms, color and list submission | Compare VRAM command records at two steering angles |
| Dreamcast PVR2 | 32 by 32 tile bins, texture mapping, depth, RGB565 target and composite | Render, FIFO, DMA, tile, texture and visible pixel counters |
| ST018 and PS1 GPU | Project and draw the road, panels, shadows, wet reflections, other vehicles and HUD | GP0 command traffic and controlled surface mask |
| Saturn VDP1 | Place brake, reverse and boost sprites on projected mounts | Lamp sheet mask and visible sprite counters |
| Sega 32X VDP | Mirror scanout on alternating banks | Byte and pixel checks with scripts/mirror.py |

## From mesh to frame

The offline [mesh compiler](mesh.md) builds a reduced exterior, materials and a 1024 by 1024 surface atlas. The converter stores Q10 metre coordinates, the UV seams attached to each position and an index into the material response table for each corner. The atlas contains texture charts. The preloaded TA list contains strip flags and UVs, with all positions, depths and colors zeroed. No rendered player views are stored. The opponent and passing traffic still use sprites.

ARM60 interpolates pose at the same half-step as distance and lateral position. It rotates each position by the live steering angle up to 24 degrees in either direction. Camera distance changes with speed and boost. The guest projects each position using fixed-point matrix arithmetic and tables of scalar sine, cosine, reciprocal and FP32 conversions. It writes projected coordinates with four fractional bits, positive reciprocal depth, modulated color and additive highlights to each attached TA vertex. Glints depend on surface orientation, steering, finish and distance. The guest retains the transformed list while those inputs remain unchanged. Every frame submits a new polygon header to the FIFO, transfers the vertex list and its end marker by board DMA, and starts rendering.

| Dreamcast VRAM byte offset | Resident data |
| --- | --- |
| 0x000000 | Panorama, 1024 by 480 RGB565 |
| 0x100000 | ARGB1555 surface atlas |
| 0x300000 | Counts, mounting points, vertex positions and corner references |
| 0x340000 | 32-byte vertex records and a 32-byte terminator |
| 0x500000 | 640 by 480 RGB565 target with zero as the board transparency key |

The PVR2 model clips samples to the target, bins primitives, depth-tests reciprocal depth and performs Gouraud shading with perspective-correct bilinear sampling and punch-through alpha. The DMA adapter and several keyed layers are specific to this board. The emulator performs rendering synchronously and does not model full Dreamcast timing, tile memory contention, an SH-4 driver or the complete retail graphics pipeline. A positive guest frame count alone cannot establish real-time host performance.

## Reproducing evidence

Set NSFU_TEST_V16 to the private package and run the regression suite in the README. The layer command changes the atlas, the lamp textures, panorama, road and instruments in isolated copies. Check for a local visual change in the intended region, identical simulation and audio, and nonzero counters. The film audit separately checks the boot segment hashes against the supplied package. GPU totals in the monitor accumulate over the run. The frame duration includes work from the other emulated devices.
