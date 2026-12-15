# BootHush integration

## V18 and the shift lights

The local 0.9.0 game requests `--strict-full` on the [v18 board](board-v18.md).
Its canonical hash is `3ffda29e6cf10cde6b824031c2abb7d08448b92483a528f7a4ecb7dfd695e8b2`.
The reference adds 50 ARM apertures and 76 routes. No v17 lock changed.

The ARM60 recomputes the strip when the lamp count changes. The countdown
fills it left to right. Engine speed takes over after launch. A lamp spans
eight samples. The guest uploads the device's own source format, submits
a command and reads each result. ANTIC feeds GTIA. N64 VI samples the
RDP's fill in shared RDRAM. The PC Engine VDC and SNES PPU1 feed their
color stages. The Saturn SCU transfers 32 bytes from high work RAM into
the gap at VDP1 offset `0xc00`. Its readback selects the DMA lamp's pixels.

Nonzero samples open each lamp's emission mask. The guest colors the
lit lenses cyan, amber or red, caches the row and uploads the five-row
BGR555 strip through PS1 GP0 at (220,462). PowerVR2 handles final output.
The SDK check verifies that each of the 25 ports completed commands,
all eight result words per command were read and all 25 lamp centers
differ from their edges. These tests cover this workload. Hardware
fidelity, total inventory participation and an interactive 30 fps remain
separate questions.

## Historical v17 integration

| Interface | What the game uses | How to verify |
| --- | --- | --- |
| Machine v1 | `boards/nsfu.bhm` selects all v17 hardware in a sibling BootHush checkout. Each package uses the same selector with a local base path. | Use `--board-validate` or resolve the machine and compare the entire lock. |
| Python SDK | Read the live catalog, validate capabilities, write the machine, resolve it and bind the guest files. | `scripts/check_machine.py` compares the packaged machine to its frozen lock. Add `--previous` to include a previous v17 runtime and guest. |
| Windows player | Play, Garage and the movable shortcut start BootHush's own window. The ARM60 keeps reading the existing board controls. | `scripts/qualify.py` with `--launch-only` runs all available launchers without a window or battery. |
| Headless tools | Replay, layers, mirror, records and processor tests select the same machine. Legacy packages with no platform metadata can still use their single lock. | The dashboard replay records command, firmware, video, memory and audio activity. |
| C board API v1 | The [C host](../examples/embedded/README.md) drives a board in process. It sets buttons, steps guest time and reads pixels, audio and race RAM. | CTest checks explicit lock equivalence, opposing controls and invalid inputs using the original training fixture. |

## Compatibility

The canonical lock is `ccd62e0b46571c147eb3a003a2752845d5a98f9e26393ccba72623d0a9082c54`. This is the hash of the canonical payload excluding its own hash field. A repackaged machine still references that exact lock. This protects guest memory addresses, timing, boot wiring, controls and the PowerVR2 display path. A hardware change needs its own compatible ABI and firmware review.

The SDK binds each image offset, digest, timing option and audio gain to the resolved hardware. The game adds the board ID used by older tools, then compares the complete manifest. The garage uses the same lock for every car, track and tune. Its audit reconstructs all profile maps and hashes each unique object. The updater reads only trusted local packages and writes to fresh directories. Keep converted images, saves, evidence and captures private.

A selector of `all` retains 254 catalog entries. BootHush reports 229 implemented entries and 25 without backends. A strict full run would reject the machine. Measured execution is reported separately in [processor verification](processors.md). The GPU combination and monitor retain the [existing layout](../README.md).

## Quick checks

These commands assume the variables from the [Windows build instructions](../README.md). Run the first command with a sibling source checkout and the second with the installed package in any location.

```powershell
& "$sdk/bin/boothush.exe" --board-validate boards/nsfu.bhm
& "$pkg/boothush.exe" --board-validate "$pkg/nsfu.bhm"
python -B scripts/check_machine.py $pkg --boothush $sdk
```

The short comparison inspects race RAM, drive input, the final 640 by 480 RGB frame, all mono samples and the frame count. Temporary evidence is deleted on exit. It covers the countdown. The embedded steering test runs into the race. Neither establishes interactive speed or physical controller behavior.

The CLI and Python SDK are sufficient for a guest build with the complete developer package. For a standalone source checkout build BootHush first as documented by that project. Source-level coprocessor tests can use `NSFU_MOIRA` to select an existing matching Moira static library. The [embedded host instructions](../examples/embedded/README.md) also cover the Linux Makefile layout. Windows x64 was tested for this release.
