# Processor verification

Each build generates `processors.json` and `processors.md` next to the launcher. The JSON includes the role, clock, byte order, bus width, executable ranges, I/O paths, selected image, digest and job of every processor, plus the other 214 devices. The Markdown groups identical architectures by donor and retains the physical instance IDs. The build records packaging only. Runtime fields start at `null` for each fresh package.

## Drag in 0.13.0

An eight-second packaged replay sampled all 40 processor entries. Each of
39 firmware masters retired instructions and the PS1 GTE ran 119 commands
with 119 reads. All 94 memory instances recorded reads. Dreamcast PowerVR2
rendered 237 frames, submitted 258,989 triangles and reported 4,783,733
visible car pixels. The same controls with collection disabled matched the
race state, event words, ticks, frame count and mixed PCM digest.

| Processor | Drag contribution | Evidence and limits |
| --- | --- | --- |
| 3DO ARM60 | Samples manual changes, integrates lane moves, checks collisions and heat, submits the instrument and barrier geometry | The winning replay, held throttle and omitted lane changes produce three different outcomes on the packaged guest |
| SNES ST018 | Projects the strip, buildings and six non-player car slots into scene commands | One-way distance tests suppress circuit wrap. The linked scene program takes about 15.4 KB and may end at 0x3d00. The stack above it needs 600 bytes, and 632 in the [look back](city.md#the-look-back), which has a program of its own |
| NES CPU | Calculates the automatic ratio suggestion from road speed | The dashboard shows AUTO GEAR in Drag. Space and brake determine the actual gear. Other modes keep automatic shifting |
| PS1 GPU | Draws the lane radar, shift band, barriers and nitrous lamp trails | Synthetic tests check PS1 command bounds, exposure and decay. No full-screen motion blur |
| Dreamcast PVR2 | Renders the field and player and combines the 640 by 480 output | 237 TA renders in the sample. The monitor occupies a separate 480 by 1080 area in the 1080p layout |

A separate development replay before the final HUD and engine sound
adjustments recorded 254 of 254 device IDs, including 36 non-silent stems.
This census measures activity. The three race outcomes test selected causal
paths. They cannot establish independent necessity for every chip.

## Drift Track 2 in 0.12.0

The 20-second capture recorded 39 instruction streams and PS1 GTE commands
and reads. This covers 40 of 40 processor entries. The final census observed
254 of 254 IDs, including 94 memory instances and 36 non-silent stems.
The ARM60 handles 60 Hz scoring, position, tyre marks and spray submission.
ST018 projects the road. The PS1 GPU handles the road, shadows, dashboard
and tyre effects. Dreamcast PVR2 draws the RX7 and publishes at 640 by 480.
The independent 32X mirror drops the painted road lines on the drift course.
The road events keep the other six vehicle slots in use. Their tail reflections
now use the rear body point and projected depth for each lamp.
The dedicated drift course suppresses those vehicles and uses opponent scores.

## V19 device evidence

A ten-second instrumented drive observed the same 40 processor entries
(39 instruction streams and the GTE), all 94 memory devices and 36
non-silent sound stems. The separate mixer produced 435,371 nonzero samples.
The new evidence covers all 51 previously unobserved entries. See
[the device jobs](machine.md), [cartridge steering](cart19.md), [start and turn
signals](aux19.md) and [reflections](bridge19.md). The right monitor prioritizes
three workers, rotates the other rows and counts active jobs off the current page.
Inspect the local `diagnostics/participation.md` for the per-device measurements.

The 254 IDs include helpers, banks and chip subfunctions. The count is not a
physical chip count or proof that every chip is necessary for the physics.
The v19 audit requires actual reads, commands, nonzero samples or transfers.
The original execution and causal verification columns retain their distinct meanings.

## V18 device evidence

The processor count remains 40. The [v18 additions](board-v18.md) are
24 graphics functions and the Saturn SCU transfer interface. During the
4.15-second dashboard check, all 39 instruction streams and the GTE were
active. Each new port returned 280 samples or transfer words to the guest.
The activity report observed 203 entries and left 51 without a qualifying
signal. Registration alone receives no activity credit.

## V17 machine SDK

The v17 builder checks the live BootHush catalog against the canonical board lock. A complete source checkout also permits checking the generator, selection, ledger and donor replacement records. These sidecars are absent from the developer kit. In that case the package leaves the replacement history empty. The machine support list and runtime fingerprints are in `diagnostics/platform.json`.

During the 0.8.1 Windows dashboard check all 39 autonomous processors retired instructions and the GTE accepted 61 commands with 61 reads. The [integration results](engineering-log.md) cover 4.15 seconds of guest time. Distinct activity and a causal intervention remain separate measurements.

## What counts

Each board lock contains 254 instance IDs. The 24 CPU, 6 audio CPU and 10 sub-CPU entries give **40** processor rows. V10 classifies all 40 as instruction-boundary entries. The board includes 39 programmable execution engines and one command coprocessor in this set. The denominator stays 40, including unsupported parts. A named backend means a model is registered. Its instruction set may still be partial.

| Step | v10 | v11 | v12 | v13 | v14 through v17 | Check |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| IDs present | 40 | 40 | 40 | 40 | 40 | Compare every catalog ID, helper and replacement against the lock and ledger |
| Declared backend | 37 | 37 | 38 | 40 | 40 | Cross-check generated toolchains, clocks, bus metadata and the GTE interface |
| Executable address range | 35 | 35 | 37 | 39 | 39 | Require an executable mapping owned by that exact processor |
| Command-driven backend | 0 | 0 | 1 | 1 | 1 | Check the COP2 instruction and resulting transfers in the R3000A stream |

For each run the verifier compares program and segment hashes, counts positive instruction streams and records command activity separately. It credits useful work and causal verification only when one changed output affects the resulting picture, sound or motion.

### Discrepancies and other programmable parts

- `3do.cpu_arm60` is present once. The v8 generator excludes the big-endian catalog entry, then adds a little-endian replacement with that same ID and 12.5 MHz clock. The resolver appends explicit instances after donor filtering. All six locks, generated toolchains, executable maps and observed instruction counts agree.
- V10 and v11 register SH-2 backends for `saturn.cpu_sh2_slave` and `sega32x.cpu_sh2_slave` without executable ranges. V12 adds distinct images at separate offsets in their respective shared RAMs. Each master sends the original tagged byte to RAM at offset `0x1ff00`, waits for the matching ACK one byte later and packs the secondary result from the third byte into bits 5–3 of its reply.
- V12 reclassifies `ps1.gte_cop2` as command-driven. The R3000A issues two MTC2 transfers per live sample, executes GPF and reads RGB2 with MFC2. The lighting mask uses bits 5–4 of its reply. The verifier checks instruction words at offsets `0x70`, `0x74` and `0x80`, GTE reads, writes and five-cycle command count. Holding the lighting result preserves the same GPF work and the same corner penalty. The test for the penalty also preserves the GTE result.
- V13 adds executable ranges and partial execution engines for `jaguar.tom_gpu` and `n64.rsp`. The Jaguar 68000 commands TOM through its control registers and local RAM. The VR4300 releases the RSP after posting in DMEM. Both post the tagged request at offset `0xf00`, check the reply at `0xf01` and return the secondary result in bits 5–3 of the main worker reply. The RSP task uses scalar instructions.
- The VDP, PS1 GPU, PVR2 display and other video devices are outside those 40 rows. V11 adds the PVR2 display backend. V14 adds direct-color scanout on the existing 32X VDP. V15 enables the Saturn sprite engine. V16 adds the PVR2 polygon path and a custom list DMA port. Framebuffer reads and PS1 GP0 packets are separate evidence. Neither is a CPU instruction count.
- The six audio DSP rows include `3do.clio_dspp`, `dreamcast.aica_dsp`, `jaguar.jerry_asic`, `saturn.scsp_fh1`, `ps1.spu` and `snes.dsp_sdsp`. BootHush models their register or sample processing. A synthesizer producing a stem does not establish that its embedded DSP runs microcode.
- The Saturn SCU has an unimplemented DSP function. The Genesis SVP and SNES CX4, DSP1 and DSP2 use command-level models. The SNES S-DD1 and SPC7110 provide hardware data operations. Display-list devices such as ANTIC and MARIA likewise lack independently scheduled CPU instruction streams. These parts remain visible in the JSON inventory. A future programmable backend must be reviewed separately.

## Replay and evidence

From the checkout, with the same build prerequisites as the game, use a fresh private destination.

```powershell
python -B tests/test_roster.py
python -B scripts/causal.py --fixture --v13 --crew --ensemble --parallel 3 --out ..\.nsfu-bh-local\training-proof
```

Use `--v19` for the current board. It passed for all 40 entries on 0.15.0.

Choose `--v14` in place of `--v13` for the rear view. For the historical display path, replace `--v13 --crew --ensemble` with `--v10`. For a quick intervention, append `--only lights` and choose a fresh output path. To test game data, replace `--fixture` with `--data PATH`. The optional `--records` build on v13 and v14 starts with clean emulated RAM for each replay. The verifier never opens a player's save. Gate proximity depends on the actual course. A short run on 1001 does not reach the first split warning. Use `--seconds` to adjust the replay within the emulator's evidence limits or choose jobs reached in the interval. An untriggered job or truncated trace causes the corresponding test to fail.

The standard run lets the opponent start first, accelerates in its slipstream, empties the nitrous tank, catches traffic, steers into the wall, brakes and accelerates again. With `--crew` it also reverses briefly and uses recovery after impact. The fixture includes a short S-bend. Every variant starts from a clean boot and uses the same emulator, clock, driver input and data. The alternate input stays still. It pauses and restarts with `--crew` to vary the start lamps and the ACK timing of the free-running 6507 wind generator. The harness checks guest-observed button transitions, matched publications, final telemetry and every mailbox exchange. It repeats the baseline and compares the complete decoded manifest, including state, video hashes, audio and trace digest.

Each intervention rebuilds one processor image. The comparator rejects changes to another guest, unexplained changes to unrelated state, missing replies, wrong tags, dropped trace events, missing frames, audio loss and faults. Picture comparisons use matching publication numbers. Audio comparisons require changes to the targeted register stream, the corresponding WAV stem and the final mix. See [worker programs and routes](workers.md) for the links between sensors and consumers.

The ARM60 writes the first 256 accepted wind and gap samples to DRAM at `0x186000`. This also allows the comparator to discard mismatched rain directions when testing unrelated visual changes. The recovery wash is a full-screen effect. A frame with different rain can qualify for this test only if more than half its image bytes change. The comparator checks the 6507 ACK count, SH-4 release count and the final tagged results separately.

The private output contains `causal.json` and `causal.md` with per-chip results. Individual `run-*` folders contain full manifests, sampled pictures, stems and trace IDs. Keep this entire tree private. Timed evidence captures include file I/O and instrumentation and should not be used as interactive performance measurements.

## V14 rear-view check

Run the headless mirror check against a locally built v14 package using the stock RX7 on 1001. The verifier samples live memory and pictures in a fresh private directory. Supply the local data root through `NSFU_DATA`.

```powershell
python -B scripts/build.py --data "$env:NSFU_DATA" --v14 --crew --ensemble --records --out ..\.nsfu-bh-local\mirror-game
python -B scripts/mirror.py --package ..\.nsfu-bh-local\mirror-game --out ..\.nsfu-bh-local\mirror-proof
```

Add `--analyze` to the second command to verify the existing captures against the same package. Keep the entire output, including `mirror-v2.json`, on the local machine.

The ARM60 draws into the inactive 128 KiB 32X bank, then requests a swap at publication. The first 28 little-endian words point to rows at word offsets `256 + 320 × y`. The board displays 128 RGB555 samples per row, doubles each axis and places the crop at (192, 68) within 640×480. The verifier checks swaps, both bank read counts, line pointers read, source samples and visible output totals.

Five private RX7 and 1001 replays checked the mirror before the Pro rival option was added. Publications 244 and 245 switched banks from 0 to 1. The previous front page remained intact. Both active pages matched the published picture across 14,176 colored pixels, 160 transparent corner pixels and 224 adjacent pixels. Transparent and adjacent pixels matched the underlying PS1 and PVR2 images. Two headlights appeared with the rival behind. The stationary comparison had the rival ahead and no headlights. The countdown and pause captures retained the underlying view throughout the mirror rectangle.

## Measured v13 and v14 interventions

Each board revision completed 43 synthetic-course runs of 15.22 guest seconds with 39 firmware images and one command coprocessor. These comprise the baseline, an identical repeat, a different driver input and 40 independent interventions. Both baseline repeats matched the entire decoded manifest for their respective boards. All 40 entries on each board had a measured downstream effect. The v14 snapshot predates the optional Pro rival. It scanned 352 rear views and composited 4,989,952 visible mirror pixels.

Each baseline published 454 frames at 640×480, read controls 227 times and completed 228 worker batches including reset. No frame missed its guest deadline. Batch counts include initialization, while the music, wind, proximity and GTE counts refer to live samples. The GTE completed 227 GPF operations in 1,135 command cycles. The first frame listed is a matching sampled publication with a changed picture. Sound entries mean the target register stream, stem and mixed WAV all changed. Distances show baseline and held positions at the stop time. When the two captures differ, the table gives v13 first and v14 second. These results apply to this test segment and the tested board snapshots. They do not measure full instruction-set coverage or a complete retail race.

| Instance | Held result | Completed | Measured change | Consumer and observable effect |
| --- | --- | ---: | --- | --- |
| `3do.cpu_arm60` | `throttle` | 227 | frame 102, 364.45 to -3.45 m / frame 98, 364.45 to -3.45 m | Ignore gas after reading controls. Travel and the rendered route change. |
| `snes.addon_st018` | `view` | 454 | frame 87 / frame 84 | Freeze the road sample position. The PS1 output changes at unchanged vehicle coordinates. |
| `genesis.cpu_m68000` | `bridge` | 228 | psg_sn76489 and mix | Gate the RPM payload forwarded to the exhaust Z80. Engine writes and sound change. |
| `nes.cpu_2a03` | `gear` | 228 | frame 140, psg_sn76489 and mix | Keep first gear. Rev response and engine pitch change. |
| `colecovision.cpu_z80a` | `rpm` | 228 | frame 1, psg_sn76489 and mix | Suppress rev integration. Both tachometer and exhaust change. |
| `atari5200.cpu_6502c` | `boost` | 228 | frame 117, 364.45 to 381.97 m | Keep a full tank. Remaining nitrous and travel change. |
| `atari7800.cpu_6502c` | `shake` | 228 | frame 398 | Remove camera shake after the same collision. |
| `sms.cpu_z80a` | `rival` | 228 | 299.55 to 297.32 m | Remove pursuit assistance. The opponent travels less. |
| `gameboy.cpu_lr35902` | `lights` | 228 | frame 84 | Remove brake light brightening at the same road position. |
| `gamegear.cpu_z80a` | `skid` | 228 | t6w28_psg and mix | Remove the slip response. Tire noise changes. |
| `genesis.cpu_z80a` | `engine` | 228 | psg_sn76489 and mix | Silence the PSG engine voice without changing the received RPM. |
| `ngpc.cpu_z80a` | `tires` | 228 | t6w28_psg and mix | Suppress the sliding tire voice on the T6W28. |
| `neogeo.cpu_z80a` | `impact` | 228 | fm_ym2610 and mix | Suppress the impact voice on the modeled YM2610. |
| `gbc.cpu_cgb` | `flame` | 228 | frame 117 | Hold the exhaust envelope at zero during acceleration with nitrous. |
| `n64.cpu_vr4300` | `warning` | 228 | frame 324 | Remove the traffic distance indicator. |
| `ps1.cpu_r3000a` | `turn` | 228 | frame 271 | Remove the bend warning derived from upcoming curvature. |
| `saturn.cpu_sh2_master` | `gate` | 228 | frame 278 | Remove the countdown to the next split. |
| `sega32x.cpu_sh2_master` | `shift` | 228 | frame 91 | Suppress the RPM-driven shift lamps. |
| `snes.cpu_5a22` | `slip` | 228 | 364.45 to 346.82 m | Remove the draft advantage while trailing the other car. Travel changes. |
| `dreamcast.aica_arm7` | `pulse` | 227 | aica_dsp and mix | Keep music timing but silence the AICA bass pattern. |
| `saturn.cpu_m68ec000` | `chords` | 227 | scsp_fh1 and mix | Mute SCSP chord stabs and preserve the tick acknowledgment. |
| `snes.cpu_spc700` | `lead` | 227 | dsp_sdsp and mix | Mute the BRR drum and lead voice sequence while preserving SPC700 replies. |
| `lynx.mikey_cpu` | `damage` | 228 | frame 398 | Clear the damage reading after the same wall impact. |
| `jaguar.cpu_m68000` | `pace` | 228 | 359.77 to 361.36 m | Skip bend-dependent traffic deceleration. The traffic car travels farther. |
| `neogeo.cpu_m68000` | `lane` | 228 | frame 1 | Remove rival lane changes driven by place and checkpoint. |
| `pce.cpu_huc6280` | `street` | 228 | frame 144 | Suppress roadside light falloff during travel. |
| `intellivision.cpu_cp1610` | `launch` | 228 | frame 1 | Clear the starting lamps while the countdown continues. |
| `snes.addon_superfx` | `wake` | 228 | frame 174 | Suppress speed-dependent motion streaks. |
| `odyssey2.cpu_8048` | `backup` | 228 | frame 87 | Clear the white reversing light during the initial reverse maneuver. |
| `wsc.cpu_v30mz` | `rescue` | 228 | frame 444 | Suppress the on-screen recovery flash after the crash. |
| `ngpc.cpu_tlcs900h` | `marker` | 228 | frame 1 | Remove the checkpoint target readout. |
| `segacd.cpu_m68000_sub` | `danger` | 228 | frame 264 | Remove the braking advisory on the S-bend. |
| `atari2600.cpu_6507` | `wind` | 227 | frame 1 | Hold the wind sample at zero. The pattern of rain changes. |
| `dreamcast.cpu_sh4` | `delta` | 227 | frame 1 | Remove the rival proximity lamps. |
| `snes.addon_sa1` | `heat` | 228 | frame 414 | Suppress the brake temperature indicator under deceleration. |
| `saturn.cpu_sh2_slave` | `gate_pulse` | 228 | frame 278 | Clear the pulsing line beneath the gate countdown. |
| `sega32x.cpu_sh2_slave` | `urgency` | 228 | frame 5 | Clear the rising RPM warning above the shift lights. |
| `ps1.gte_cop2` | `gte` | 227 | frame 264 | Mask GPF brightness in the R3000A consumer. The bend light changes. |
| `n64.rsp` | `closing` | 228 | frame 267 | Suppress the approach flash when closing the gap to traffic. |
| `jaguar.tom_gpu` | `avoidance` | 228 | frame 264 | Clear the lateral displacement of oncoming traffic in a curve. |

## v15 quick-race replay

The 14-second Market Street replay recorded 39 retiring CPU programs plus R3000A COP2 operations and readback. VDP1 is a command device outside the 40. The 37 auxiliary firmware images match the v14 build. ARM60 and ST018 have new rendering code. The intervention table above records earlier controlled runs. It does not certify all 40 results under the revised visual workload. The replay also recorded 36 nonzero audio stems, 47 accessed banks, four display devices, three bus signals, thirty bridges and input. This gives 161 measured board IDs. Sixty-seven IDs lack a qualifying observation and another 26 lack backends.

The 7.22 s v15 real-data interventions below independently exercised both updated guest programs. The other 38 roles retain their historical control experiments above.

| Processor | Instructions | Completed | Held output | First different frame |
| --- | ---: | ---: | --- | ---: |
| 3do.cpu_arm60 | 3,291,815 | 107 | throttle | 99 |
| snes.addon_st018 | 10,967,406 | 214 | camera movement | 84 |

## 0.8 city and traffic

V17 retains the same 40 processors. The 15 second drive shows all 39 firmware streams, 224 GTE commands with 224 readbacks, 36 audio sources, 48 memory banks, five display engines, four command math units, three buses, 30 bridges and one input. That accounts for 167 observed IDs. Another 62 need evidence and 25 lack a backend. The 14-entry overview showed 26 active processors off page. Observed activity does not establish independent causal use of all 40 processors. The full intervention series remains open.

| Producer | Inputs | Consumer and effect | Evidence |
| --- | --- | --- | --- |
| ST018 | Per-sector panels, bend, camera and surface heights | PS1 road and lit shops, PVR2 field lists, VDP2 scroll | 3,597 side-wall submissions and 1,486 queued shop highlights |
| N64 RSP | Grades at 8 m and 32 m | ARM60 beam value controls PS1 road tint and headlight strength | Synthetic held reply, 450 starts including the original approach job |
| Jaguar TOM | Near and far bend | ARM60 visibility value trims distant building work | Synthetic held reply, existing civilian steering job retained |
| Saturn VDP2 and its 512 KiB VRAM | Preloaded skyline and ST018 scroll | Keyed background between PVR2 sky and PS1 | 447 scans and 24,385 changed grid pixels with only this plane cleared |
| ARM60 and 32X | Three racing cars and three civilians | Wrapped contact, warning and mirror order | 21 pair bits in synthetic contact tests and six projected non-player slots |

See [road worker protocols](road-jobs.md), [wiring](board-gaps.md) and [test limits](engineering-log.md).

## 0.7 field and proximity evidence

The 15 s RX7 capture observed all 39 instruction streams and 224 GPF commands with 224 readbacks on the existing GTE. The original 40-row denominator stays fixed. The extra math units below are command devices outside it. The board reported 165 observed IDs across 254 instances. They comprise 39 instruction engines, one GTE, 36 sound sources, 47 banks, four display engines, four math devices, 30 bridges, three buses and one input device. Of the other 89 instances, 26 lack a backend and 63 lack an observed signal. A bank preload or bus event alone does not demonstrate an effect on play.

### Side warning

The ARM60 selects the smallest sum of absolute lateral and longitudinal separations across the three rivals and traffic. Before posting the regular Genesis request it writes four big-endian words to Genesis work RAM offset 0x780. These are yaw in 1/65536 turns, signed lateral and forward offsets in 1/64 m and a positive approach divisor in 1/4 m/s with a floor of one. The 68000 reads at 0x100780 and writes the four-word result at 0x100788 before acknowledging the sequence. These chip windows take the low half of a signed 32-bit value first. The ordinary mailbox wait covers this transaction. The ARM reads the reply bytes on acknowledgment. The HUD can reuse a result for both video frames of a 15 Hz worker batch.

| Command unit | Genesis port | Transform and downstream use | Operations in 15 s |
| --- | --- | --- | ---: |
| snes.addon_dsp1 | 0x410100 | Yaw to sine and cosine, shifted from Q15 to Q12 | 225 |
| genesis.addon_svp | 0x410000 | Rotate the pair into driver space for arrow side and height | 225 |
| snes.addon_cx4 | 0x410200 | Range for the 12 m display limit and close conflict | 225 |
| snes.addon_spc7110 | 0x410400 | Range divided by approach gives sixteenths of a second for the urgency threshold | 225 |

At 6.659 s the four inputs were (4368, -175, 104, 15). Independent fixed-point checks in tests/test_proximity.py reproduced the returned (-203, 23, 204, 13) and matched all four words in ARM memory. That resolves to a red warning on the left, 3.19 m away. The 15 s run counted 339 alert draws. The two runs with identical controls matched across all 57 sampled pictures and the audio mix. Changing the controls changed 53 pictures and the mix. These figures predate the 30 Hz controls of 0.14.0. The moment at which a gap closes moves with every change of the handling, so the test now samples each half second from 5 to 9 s. It checks the sums at all nine and expects at least one red warning.

A complete held-output series is still needed on the new race. No individually isolated processor result is credited to 0.7 yet. The six independent visual layer checks measure rendering effects. They do not isolate the processors that issue the draws.

## v16 vehicle and city checks in 0.6

The 14-second film recorded all 39 firmware streams and 209 GTE commands with readback. The 254-ID inventory reports 161 observations, including 36 sound stems and 47 memory banks. Of the remaining 93 IDs, 26 have no backend. No additional processor was invented for the PVR2 polygon path.

The 7.23-second replay held five outputs separately, using the same executable as the release. Base, repeat and idle controls were also captured. Holding throttle changed travel from 74.55 to -1.60 metres. Holding the ST018 camera changed the picture at the same distance. Each lighting test affected its expected image. These five rows give a lower bound on verified consumed results for this version. The remaining 35 require longer or different tests on v16.

| Processor | Instructions | Completed | Held output | First different frame |
| --- | ---: | ---: | --- | ---: |
| 3do.cpu_arm60 | 5,271,404 | 107 | throttle | 95 |
| snes.addon_st018 | 11,447,299 | 214 | camera movement | 84 |
| gameboy.cpu_lr35902 | 665,879 | 108 | brake lamps | 84 |
| gbc.cpu_cgb | 753,859 | 108 | boost plume | 117 |
| odyssey2.cpu_8048 | 389,736 | 108 | reverse lamps | 87 |
