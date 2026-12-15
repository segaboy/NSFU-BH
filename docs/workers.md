# Guest race workers

The ARM60 posts one batch per race update, including countdown updates.
Restart sends a reset batch. Pause and finish send a mute batch. The
Genesis 68000 dispatches the active processors and publishes a completion
byte only after the entire batch returns. Each processor executes an image
assembled by [workers.py](../src/workers.py), [crew.py](../src/crew.py)
or the indicated coprocessor module. Python emits instructions and lookup
data at build time. A running race needs no Python interpreter.

The tables describe what each program should do. The per-build processor
ledger and the [controlled replay](../scripts/causal.py) distinguish an
installed image from a verified effect. See [processors.md](processors.md)
for the complete denominator and [music.md](music.md) for music players.

## Following a request

For example, pressing the brake changes the ARM's lamp command to 2.
The ARM writes it with a phase tag into Genesis work RAM at offset
`0x715`, then commits the batch sequence at `0x700`. The Genesis 68000
sends the byte to the Game Boy through `board.bridge_m68k_to_gb`.
The LR35902 loads lamp level 5. Later released samples decrement the level
toward 0. The 68000 checks the tag, records the response at `0x725` and
completes the batch at `0x701`. The ARM validates the level and stores it
in `Workers.lights`. The car drawing code uses that level to light the rear
lamps. Building with `--hold lights` keeps the handshake and returns dark
lamps even while braking.

The two Genesis RAM pages start at offsets `0x700` and `0x800`, mapped
at `0x06000700` on the ARM and `0x100700` on the 68000 for the first page.
All addresses below are byte offsets. The second page uses the first
page's batch fields.

| Offset | Producer | Meaning |
| --- | --- | --- |
| +0, +1 | ARM, 68000 | Sequence then completed sequence, modulo 256 |
| +2 | 68000 | Current wait code, zero on completion |
| +3, +4 | ARM | Phase and mute flag |
| +16 + slot | ARM or 68000 | Tagged request |
| +32 + slot | 68000 | Tagged reply |
| +48 + slot, +64 + slot | 68000 | Issued and returned sequence samples |
| +80 + slot | 68000 | Six payload bits on the second page |

One batch can be outstanding. The phase alternates between `0x40` and
`0x80`. The other six bits carry a command or response. A soft restart
preserves the sequence so processors cannot accept the preceding reply.
Command 0 resets the main driving workers and 63 pauses them. Audio players
receive zero to mute. Several purely combinational crew indicators return
zero on pause. The wind source is asynchronous. The ARM rejects a stale tag,
invalid gear or out-of-range response. Its 10 ms guest deadline covers
the whole exchange. A timeout halts the race with a link error. Restart
the board to discard an outstanding transaction.

## Primary page

The image stem doubles as the `--hold` argument. These are the guest paths
in [workers.h](../src/workers.h), [race.c](../src/race.c),
[display.h](../src/display.h) and [streets.c](../src/streets.c).
Holding a program forces its neutral result while retaining the transport.

| Slot and image stem | Processor | Stimulus, computation and use |
| --- | --- | --- |
| bridge | Genesis 68000 | Dispatch and tag validation. Holding disables the rev-dependent exhaust feed only. |
| 0 gear | NES 2A03 | Compare 6 km/h speed bands with the selected car's upshift thresholds. Changes the driving gear. Reset is first gear. |
| 1 rpm | ColecoVision Z80A | Slew by up to four tach units per sample toward a target from speed, previous gear, throttle and redline. Drives sound and shift lights. |
| 2 boost | Atari 5200 6502C | Spend one unit while boosting. Recover one after eight unboosted samples. A full tank has 30 units. |
| 3 shake | Atari 7800 6502C | A crash sets a seven-step decay for camera shake and impact sound. |
| 4 rival | Master System Z80A | Adjust the pursuit term every fourth lead sample. The ARM uses it in rival acceleration. |
| 5 lights | Game Boy LR35902 | Brake onset and release drive rear lamp brightness. |
| 6 skid | Game Gear Z80A | Combine steering, braking and wheel speed to build or shed slip. Affects skid marks and tire noise. |
| 7 engine | Genesis Z80A | Convert tach response to three SN76489 tone channels and attenuation. |
| 8 tires | Neo Geo Pocket Color Z80A | Set T6W28 noise gain from slip. |
| 9 impact | Neo Geo Z80A | Set two detuned partials on the board's YM2610 model from impact decay. |
| 10 flame | Game Boy Color CGB | Boost with fuel and throttle triggers a falling exhaust plume. |
| 11 warning | Nintendo 64 VR4300 | Grade forward traffic distance in 16 m bands for the range indicator. |
| 12 turn | PlayStation R3000A | Square the quantized bend and clamp the rival speed reduction to 15 km/h. |
| 13 gate | Saturn SH-2 master | Convert remaining split distance into a six-level approach bar over 192 m. |
| 14 shift | 32X SH-2 master | Count lit segments in eight-unit tach bands. |
| 15 slip | SNES 5A22 | Build draft inside a 0–30 m trailing gap. Shed strength outside it. The ARM applies the assist to speed. |

For slots 7–9 the 68000 routes the committed results of slots 1, 6 and 3.
These sound register tables are original synthesized effects. They do not
represent a decoded recording of the game's engine or a complete audio-chip
implementation. Gear thresholds round down to a speed band to avoid
waiting for an unreachable speed above redline.

## Crew page, v11 and later

Enable `--crew` for these programs. The [ARM driver](../src/crew.h)
receives them in the same batch. A second-page wait code is 41 plus slot.

| Slot and image stem | Processor | Stimulus, computation and use |
| --- | --- | --- |
| 0 damage | Lynx Mikey | Accumulate crash impulses in a 15-step HUD meter. |
| 1 pace | Jaguar 68000 | Select a traffic slowdown from bend magnitude. |
| 2 lane | Neo Geo 68000 | Choose a rival line by rank, lap and checkpoint. The ARM limits lateral slew. |
| 3 street | PC Engine HuC6280 | Fold progress into a periodic streetlight glow. |
| 4 launch | Intellivision CP1610 | Decode the countdown stage into starting lights. |
| 5 wake | Super FX | Evaluate a quadratic speed curve for the number of visible streaks. |
| 6 backup | Odyssey 2 8048 | Decode the reverse lamp from direction and brake flags. |
| 7 rescue | WonderSwan Color V30MZ | Decode the recovery request into a screen flash. |
| 8 marker | Neo Geo Pocket Color TLCS900H | Convert checkpoint state into the next numbered marker, saturating at three. |
| 9 danger | Sega CD sub 68000 | Combine 48 km/h and 32 mrad bands for a three-level braking advisory. |
| 10 wind | Atari 2600 6507 | Advance a seeded shift register while the latch is full. The 68000 reads one fresh sample and acknowledges it. The sample offsets drifting particles. |
| 11 delta | Dreamcast SH-4 | Measure draft range in 4 m bands for the HUD. The 68000 writes main RAM +0x300, releases reset, reads +0x301 and reasserts reset. |
| 12 heat | SA-1 | Build brake heat at speed and cool every fourth coasting sample. Drives the brake gauge. |

Some small cores implement a finite decision tree over a few valid sensor
values. The ARM supplies already quantized inputs. Advance through the
relevant race state before evaluating whether any of these outputs changed.
The wind generator has no direct player input. Its phase depends on guest
time and latch acknowledgement. A control replay that never changes its
sampling instant cannot establish a player-driven difference for that job.

## Nested work

The secondary processors communicate with their respective producers.
The primary ARM only sees a packed result after those exchanges complete.
The high two bits of the packed reply still carry the batch phase.

| First board | Hold argument and processor | Exchange and result |
| --- | --- | --- |
| v12 | gate_pulse, Saturn SH-2 secondary | Advance an eight-step pulse inside 192 m, twice as fast inside 64 m. The gate meter uses slot 13 bits 5–3. |
| v12 | urgency, 32X SH-2 secondary | Compare consecutive rev samples. Light a flash on increases, decay otherwise. The shift display uses slot 14 bits 5–3. |
| v12 | gte, PlayStation COP2 | [GPF](../src/gte.py) scales the bend into saturated red. The R3000A packs a corner light in slot 12 bits 5–4 alongside its speed penalty. Holding the light masks the result after the command. |
| v13 | closing, Nintendo 64 RSP | [Scalar code](../src/rsp.py) compares successive traffic gaps, flashes on approach and decays on equal samples. Slot 11 bits 5–3 control the orange alert. |
| v13 | avoidance, Jaguar TOM GPU | [Local program](../src/jag_gpu.py) computes lateral bias on turns. [The 68000](../src/tom.py) forwards it in crew slot 1 bits 5–3. Both traffic rendering and collision detection use the offset. |

The two secondary SH-2s execute from offset `0x10000` in their respective
master banks. At physical offset `0x1ff00`, the master writes a tagged
request. The secondary writes the raw result at +2 then echoes the request
at +1. The virtual exchange is `0x0601ff00` for the master and `0x0600ff00`
for the secondary. The RSP uses DMEM and TOM uses local RAM, both at offset
`0xf00`. Each holds the request, tagged reply and raw monitor in consecutive
bytes. For these two jobs only the phase bits must agree. RSP shifts its
level into bits 5–3 before replying. The Jaguar 68000 shifts the TOM level
after reading it. Each producer explicitly releases its processor and
waits for halt. The RSP runs scalar instructions. The GPU runs a bounded
instruction subset. COP2 has no independent instruction stream.

## Regression and performance

From the source root with LLVM tools on PATH and the matching local
BootHush build available, run the synthetic driver and the independent
causal replay in a fresh output directory.

```powershell
$env:BOOTHUSH_ROOT = (Resolve-Path ..\boothush-nsfu-bh).Path
$env:NSFU_EXE = Join-Path $env:BOOTHUSH_ROOT 'out\arm\boothush.exe'
python -B tests\test_workers.py -v
python -B scripts\causal.py --fixture --v13 --crew --music --boothush $env:BOOTHUSH_ROOT --out ("..\.nsfu-bh-local\causal-" + [guid]::NewGuid().ToString('N'))
```

The driver issues reset, twelve active batches, mute and reset. It checks
the ARM observations, per-slot counts, sound, held outputs and isolation of
packed fields. Missing images, corrupt gear replies and invalid wait settings
are separate negative tests. The board cases skip if LLVM or the emulator
is missing. Generation tests alone cannot qualify the guest.

By default the newer profiles use explicit standby instructions and
sampled mailbox waits on selected processors. The latter add approximately
25 microseconds after an unchanged read. The manifest fixes the integer
cycle count. A producer leaves data in place until acknowledgement.
Use `--no-poll-wait` and `--short-wait` at build time to compare costs.
Changing the waits can move an asynchronous sample in time. Check the
full run separately from the decoder equivalence tests, which keep wait
settings fixed.
