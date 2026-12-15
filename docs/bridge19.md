# Running-light reflections on board v19

The two ARM chips and the Genesis 68000 share the light calculation. The
ARM60 uses the result to tint a pair of textured reflections beneath the
rear of the player car. The projected lamp mounts supply the lateral
positions. Camera pull shifts the streaks vertically. Both end above row 424.
The synthetic course has no texture atlas, so it draws two additive patches.

## Signal path

1. The ARM60 writes a light level through the 3DO mailbox at `0x03400000`.
   Its level is 16 plus half the rev band, four times the brake lamp band and
   16 while nitrous is active. The largest possible value is 83.
2. Once per worker batch the Genesis reads that byte at `0x400075`. It
   selects bank 254 through `0x400010`, averages the sample with the history
   byte at `0x200000`, saves the result and posts it through `0x4000a9`.
3. After projecting the road, ST018 reads the other side of the latch at
   `0x10000`. It adds twice the number of wet highlights queued in that
   view, up to 40, and writes the sum back. The synthetic course uses its
   street lamp band. The request and reply occupy independent latch bytes.
4. The Genesis reads the ST018 reply through `0x4000a9`, averages it with
   the separate history in bank 255, then restores bank 0 for the SH-4
   draft worker. Both averages round down. The largest byte sum is 246.
5. The Genesis reads only the high word of the Dreamcast microsecond
   counter at `0x442022`. The five low bits of that word give the phase of
   a 2.097152-second triangular pulse. It adds `16 + abs(phase - 16)` to
   the filtered return and posts the intensity at `0x400075`.
6. The ARM60 reads that intensity and draws the reflections on the PS1
   GPU. The previous render supplies the input, so no processor waits on a
   completion flag inside the lighting loop. The counters and history follow
   the board clock and worker submissions, including reset and mute batches.

## Checking a run

Each completed worker batch reads TMU0 once, selects three banks in order
254, 255, 0 and writes both latches once. Both ARM chips write once per
render. A run can stop partway through a batch or render. In the device
report, compare `bank_selector_writes`, `dreamcast.tmu0.reads` and the
host and device write counts on `board.bridge_m68k_to_3do` and
`board.bridge_m68k_to_st018`. Inspect one byte each at offsets `0xfe0000`
and `0xff0000` in `dreamcast.main_ram_16m` for the independent filter
states. At race speed, revs, brake lamps and the visible light count vary.

A constant ARM60 sample of 64 and an ST018 contribution of 24 converge
from zero to history bytes 63 and 86. The posted intensity then reads
118 before 65,536 guest microseconds and 117 during the next interval.
Those fixed values describe the isolated signal test only.
