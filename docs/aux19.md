# v19 start and bend cues

Four 8 × 8 chevrons sit under the lap bar at x 252–387, y 48–55 in the
640 × 480 game image. The two pairs step inward with the three countdown
digits, then point outward in green for the first 45 simulation ticks.
After launch, the lit side shows the approaching bend. Both sides light
red for the wrong-way warning. Pause and results omit this overlay.

The guest sums the signed heading change of four 8 m segments beginning
three segments ahead of the current segment, wrapping at the lap line.
Each sample uses the road renderer’s ±220 mrad limit. Below 40 mrad both
sides stay dim. Cyan begins at 40 mrad, amber at 90 and red at 240.
Positive change indicates a right bend. The colors describe curvature only.
They make no speed recommendation.

## Pixel path

[aux19.h](../src/aux19.h) runs on the ARM60 after the instrument pass.
Its display state is the two color indices, countdown digit and clock
phase. Changes rebuild four sprite records. Each frame uploads the cached
records in four PS1 GP0 image transfers, 140 words total.

| Board resource | ARM60 window | Work and expected evidence |
| --- | --- | --- |
| S-RTC | 0x18032010, bytes | Once per four active frames, latch the clock and read the marker and BCD seconds units. Parity alternates the pen brightness each emulated second. |
| S-DD1 | 0x18032100, 32-bit | Expand pen n (1 or 2) to the packed pattern 0x000nn00n. Two writes and one command per rebuild. This is BootHush’s fixture seed transform. It does not implement S-DD1 ROM decompression. |
| DSP-2 | 0x18032000, bytes | Command 0x06 reverses the 32 pixels in the upper half tile. The ARM restores row order for the left-facing image. Expect 19 data writes, 16 data reads, two commands including startup and zero rejections per rebuild. |
| OBC1 and 8 KiB SRAM | 0x18030000, bytes | Four indexed records store origin, tile and palette. The ARM reads the records at +0x1800 and packed X high bits at +0x1a00. Expect 25 writes, including 16 indexed and four packed, and 17 reads per rebuild. |

The outer left sprite starts at x 252 in the first countdown stage.
Later stages put it beyond x 255. The packed high byte consequently
changes from 0x54 to 0x55, then returns to 0x54 after launch.

## Start sound

The v19 crew sends a short cue when a displayed digit changes. The ARM60
posts the phase-tagged cue or zero in byte +5 of the [worker mailbox](workers.md).
The 68000 forwards it only to idle tire and impact voices. Skids and
collisions take priority. Reset, pause and finish still mute the voices.

The Neo Geo Z80 drives the YM2610 model with 440 Hz countdown pips and
a 660 Hz launch chime over a quieter 220 Hz partial. The Neo Geo Pocket
Color Z80 adds a soft noise attack on the T6W28 model. Commands 8–9 cover
two 15 Hz batches per digit and 10–12 cover three batches at launch.
Commands 0–7 retain their original tire and impact meanings. The board
uses its existing diagnostic audio models for both voices.

A replay with no steering or impacts should show nonzero samples on both
stems in the first four seconds. Check the cue batches at zero-based
active updates 0–1, 13–14, 26–27 and 40–42 after a restart. Test a
pause during countdown and a skid or collision later to check the
separate mute and priority paths.
