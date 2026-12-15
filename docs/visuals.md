# Quick race graphics on v15

The display starts with the [course-specific 1024 by 480 panorama](textures.md). The guest scrolls a 640 by 480 RGB565 window into Dreamcast VRAM. It projects the road, samples each [city sector](city.md) in shared Saturn low RAM and submits the visible textured quads to the PS1 GPU. The 3DO ARM60 drives the [racing instruments](instruments.md), [chase car](car-art.md) and independent mirror. The right-hand monitor is outside the game image.

| Stage | Storage | What changes while driving |
| --- | --- | --- |
| Dreamcast PVR2 | 8 MiB VRAM, 983040-byte panorama | Horizontal scroll, 640 by 480 scanout and PS1 key |
| PS1 GPU | 1 MiB VRAM, six indexed 256 by 256 pages | Depth strips, scenery, track lights, road reflections, traffic and instruments |
| Saturn VDP1 | 512 KiB VRAM | Steering view, translated contact shadow, lamp and flame mounts, Gouraud paint and lighting |
| 32X VDP | Two 128 KiB framebuffers | Rear curvature, shoulder lamps, asphalt movement and visible car gaps, enabled during racing |

PS1 pages start beyond display column 639. The page origins and CLUT rows are recorded in diagnostics/art.json. The two Saturn memory ranges are available to the guest processors through the v15 lock. The ST018 reads at most 16 upright panels per eight-metre sector from the 1 MiB low work bank. It uses a 400-pixel focal length and recedes 16 sectors. The ARM60 writes a fresh VDP1 command list and shading table into the initial 4 KiB each frame. Eleven isolated RGB555 views start at byte 4096. Separate effect sources begin at 0x64000. No game-specific rendering code is in BootHush.

The converters use private source files, with an input- and code-hashed cache in the package's parent directory. Discard the cache to regenerate everything from the extracted source. The garage maps a different Saturn sprite bank per vehicle and separate texture, sky, geometry and ARM60 firmware per circuit. Asset checksums live in the package and garage indexes. Treat the cache, headers, gameplay and package as private.

The vehicle uses prelit views rendered offline from its assembled PC geometry. It has no free camera, deformation or live full-mesh rasterization. City geometry is reduced, headlights and reflections use light textures, and the fog and building placement in the skyline are approximations. Some facades and lamp effects pop, stretch or overlap. The track follows the imported centreline with approximate widths, elevation and collision boundaries. The mirror is rebuilt from a smaller rear projection. The original PC shader pipeline, tuning catalogue and menu presentation remain open.

## Isolated display checks

Run scripts/layers.py against a private v15 package. It operates only on copies in the new evidence directory. Each trial changes a single preload during an otherwise identical countdown. For Market Street, excluding the 11 body views changed 11,878 pixels within x 256 through 384 and y 285 through 392. Replacing only the UV pairs with zeros in the Saturn sector bank changed 63,266 pixels. Blanking Dreamcast VRAM changed 73,348 pixels and clearing the PS1 instruments page changed 36,838. Each run completed 49 publications with identical game inputs, selected race fields and PCM digest.

An earlier experiment removed the geometry commands entirely. This changed guest execution time and the mixed audio hash. The final test varies texture coordinates with the same command workload to hold timing constant. The tests measure image contributions and do not establish equivalence with the PC renderer.
