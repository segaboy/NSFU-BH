# BootHush integration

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
