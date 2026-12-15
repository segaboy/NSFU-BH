# Road geometry on the RSP and TOM

The four-car field build uses the existing N64 and Jaguar bridges twice per
15 Hz sensor batch. The first pass estimates how much road the headlights
can illuminate and how much of the distant city remains in view. The second
pass retains the [traffic jobs](workers.md). Both are scalar guest programs.

## Data flow

The ARM60 reads the sectors 8 m and 32 m ahead. Each command uses three
bits per sample. Bits 2 through 0 carry the near sample. Bits 5 through 3
carry the far sample. Both phase bits are set for a road query. An ordinary
traffic transaction with one phase bit set always follows. This distinguishes
identical samples on successive updates and keeps the ordinary phase alternation.

| Genesis work RAM offset | Source | Destination | Meaning |
| --- | --- | --- | --- |
| 0x790 | ARM60 | Genesis 68000 to VR4300 and RSP | Signed grade pair encoded with bias 4 in bands of 16 cm per 8 m |
| 0x791 | ARM60 | Genesis 68000 to Jaguar 68000 and TOM | Two absolute bend magnitudes, rounded to 16 mrad and clamped to seven |
| 0x792 | VR4300 | Genesis 68000 to ARM60 | RSP beam reach in bits 5 through 3 |
| 0x793 | Jaguar 68000 | Genesis 68000 to ARM60 | TOM visibility reduction in bits 5 through 3 |

The RSP calculates seven minus the absolute difference between the two
grade bands. It keeps its last geometry result at DMEM offset 0xf04. A
sharp crest or dip reduces the reach even when both grades have the same
magnitude. A constant grade keeps the full beam. The estimate ignores
headlamp height and suspension compression. The ST018 adds the beam to
the near asphalt tint and uses it to modulate the headlight patches.

TOM adds the two bend magnitudes, squares the sum, adds eight, divides by
16 with truncation, and saturates at seven. A sharp bend reduces the
distant geometry budget. This estimates sight distance from the road.
The ST018 omits half the cut, rounded down, in 8 m sectors at the far
end of the scenery pass. It does not test individual triangles against
intervening buildings.

The Genesis 68000 checks the road phase before starting the traffic pass.
Road packets leave the VR4300 warning, RSP closing envelope and TOM traffic
displacement intact. Both results use the existing sequence commit and
10 ms timeout. Fault codes 76 and 77 identify the two waits. The ARM60
copies both results into the shared race job for the ST018.

## Synthetic checks

Set NSFU_EXE and BOOTHUSH_ARM_LLVM_BIN as in the build guide. Use the
following for a v17-capable emulator. Omit the environment variable to
use the v16 board.

~~~powershell
$env:NSFU_ROAD_BOARD = '17'
python -B -m unittest discover -s tests -p test_road_jobs.py -v
~~~

The test compiles a driver, runs six complete batches on the selected lock,
and reads back the ARM60 inputs to presentation. Flat, opposing and
moderately changing grades give beam levels 7, 0 and 5. Straight, sharp
and moderate bends give cuts 0, 7 and 2. Two additional runs independently
zero the beam and the cut in the secondary firmware. The other result and
all observed traffic outputs must remain unchanged through pause and reset.
This exercises the wire and the firmware. A rendered-pixel comparison
requires a separate game replay.

The full game replay verifier checks both packets on both bridges against
the device counters. It checks the tagged mailbox echoes and final ARM60
readback. Use the private data replay with the optional arguments
--only beam skyline_cut to isolate the two new outputs. A test can only
credit a processor if the replay visits terrain that changes its output
and the held result changes the image. Use one intervention per processor
in a given run to avoid double counting the RSP or TOM.
