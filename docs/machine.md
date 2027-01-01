# BootHush integration

## V19 instruments and timing

The isolated v19 board adds 32 ARM60 windows. Its lock SHA-256 is
`cede2a10eb89029444576d3810c07b36f9e513cb8bd707bdae4d1ea8fed1a7cc`.
The [steering strip](cart19.md) consumes the MBC3, MBC7 and MMC3 outputs.
The [turn arrows and starting tones](aux19.md) use the SNES cartridge devices
and two sound channels. The [reflection path](bridge19.md) connects the two
ARM processors to the Genesis 68000, Dreamcast TMU0 and the bank selector.
The two-way mailbox counters include reads and writes on both sides.

Each 32-bit ARM button read also supplies four active-low RIOT pins.
Two SARA bytes hold pedal decay. Genesis Plane A fetches the brake lamp
from VRAM and CRAM, and the TIA latches five throttle scanlines.
The v19 compositor copies both 32 by 5 insets after the mirror layer.
The game remains 640 by 480. The monitor fills the remaining quarter of
the 16:9 client. The compositor counts completed frames and the mixer
reports nonzero PCM samples in evidence mode.

### Race histories

The ARM60 stores a normalized byte for each channel in a 256-sample
ring at `0x19000000 + 4096 * channel` every active 15 Hz worker batch.
The two strips flanking the wheel use half of the current sample, one
quarter from two updates ago and one quarter from six updates ago.
The first valid sample extends to the left of the time origin. Restart resets
the index. Pausing freezes history. In the synthetic training guest the last
four channels use slope, bend, previous turn and shake.

| Channel | Race signal | Backing bank |
| ---: | --- | --- |
| 0 | Throttle | `atari2600.cbs_ram_plus_256b` |
| 1 | Brake | `atari2600.starpath_ram_6k` |
| 2 | RPM band | `colecovision.adam_ram_64k` |
| 3 | Gear | `genesis.svp_dram_128k` |
| 4 | Speed | `intellivision.ecs_ram_2k` |
| 5 | Boost reserve | `jaguar.jerry_local_ram_8k` |
| 6 | Nitrous active | `n64.addon_expansion_rdram_4m` |
| 7 | Crosswind | `nes.fds_chr_ram_8k` |
| 8 | Draft wake | `nes.fds_prg_ram_32k` |
| 9 | Heat | `nes.mmc5_exram_1k` |
| 10 | Wheel deflection | `pce.addon_arcade_ram_2m` |
| 11 | Lateral position | `pce.cd_work_ram_64k` |
| 12 | Lateral speed | `pce.super_system_ram_192k` |
| 13 | Skid intensity | `ps1.pocketstation_sram_2k` |
| 14 | Impact cooldown | `ps1.spu_ram_512k` |
| 15 | Damage | `saturn.addon_backup_512k` |
| 16 | Danger | `saturn.addon_ram_cart_1m` |
| 17 | Roll | `saturn.addon_ram_cart_4m` |
| 18 | Pitch | `segacd.pcm_ram_64k` |
| 19 | Slip angle | `snes.bs_psram_512k` |
| 20 | Suspension travel | `snes.bs_sram_32k` |

### Playback and profiling

A 100 ms warm-up precedes the first slot. The ARM60 waits until 30 ms
into each slot before publication, with slot lengths of 33,333, 33,333
and 33,334 microseconds. Each 100 ms group produces three new frames.
Late work still publishes and increments the overrun count if the next
slot has already begun. The first 4,096 work durations are stored at
`0x181000`, excluding the display wait. Pre-publication timestamps start at
`0x18a000`. Both use the emulated microsecond clock.

The RaceBus takes the first KiB from `0x180000`. The ST018 keeps three small tables
behind it, at `0x180400`: where it has drawn each car of the field last, and the lights
on the wet road and the rows of the road of the current frame. Its private 16 KiB have
no room left for them.

For v19 the builder requests repeat-read delays on 21 worker mailboxes,
including four extra 68000s. The nominal polling rate defaults to 4 kHz.
Use `NSFU_POLL_HZ` (500 through 40,000) or `--no-poll-wait` to compare.
Delays are capped at 4,096 cycles. Every worker still runs its own program.
The guest's clock, physics rate and control sampling rate are unchanged.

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
