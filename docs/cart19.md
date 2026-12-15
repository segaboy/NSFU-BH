# v19 steering strip

The small strip above DRIFT and DRAFT shows the wheel angle in the current
race snapshot. Cyan indicates less than 3.5° of slip, amber starts at 3.5°
and orange-red starts at 10.5°. The pale tick marks the recent peak in the
current direction. It retreats two pixels each picture. The pointer follows
half the remaining distance per picture to damp small corrections. The
countdown centres the pointer and clears the peak. Menus hide the strip.
The basic fixture without vehicle dynamics uses skid intensity for colour.

All coordinates are native 640×480 pixels. The strip occupies x 250–389,
y 424–431. The ARM60 reads the race snapshot, updates the cartridge state
and submits six to eight solid rectangles through PS1 GP0. The routine
leaves race physics, controls, camera and frame scheduling unchanged.

## Cartridge data

`scripts/cart19.py` creates five small hashed data segments. All mapper
accesses use byte transfers through the ARM60's v19 register windows.

| Mapper | Base | Use |
| --- | --- | --- |
| MBC3 | `0x18000000` | ROM bank 1 holds 181 quarter-degree positions. SRAM bank 1 byte 0 holds the filtered position biased by 64. |
| MBC7 | `0x18010000` | ROM bank 1 classifies absolute slip. The synthetic tilt pair sets a display deadband saved in EEPROM word 0. |
| MMC3 | `0x18020000` | R6 selects PRG bank 1 for the three colours. R0 selects CHR pages 2 and 3 for the neutral, left and right tiles. PRG RAM byte 0 stores the biased peak. |

The MMC3 nametable at `$23b0` holds the selected tile for the next frame.
The pointer changes to a chevron at three pixels of deflection and returns
to a needle at centre. The two distinct rows of each symmetric NES tile
give the positions of its two-pixel runs. Nametable offset `0x3b0` leaves
the shift lamp scratch space at `0x400` clear.

The emulated idle pair is fixed at `0x81d2` and `0x81cf` relative to
`0x81d0`. The larger axis deviation of two counts gives a quarter degree
of deadband. The guest accepts up to four counts and does no host input
sampling. On a blank EEPROM it latches both axes, sends EWEN, programs
word 0, sends EWDS and reads the word back. BootHush initialises this
EEPROM to erased bytes on each cold boot. Race restarts reuse the trim.

## Runtime checks

On a cold boot the first countdown frame should show one MBC7 latch,
four tilt reads, two EEPROM reads, one EEPROM write, 32 pin reads and
211 pin writes. MMC3 should show two bank writes in five control writes.
Subsequent active frames each read both GB ROMs and update the MBC3
SRAM. They read three PRG bytes and two CHR bytes, and read and write
both the MMC3 peak byte and the selected tile. The NES VRAM bank also
serves the raster lamps. Expect zero blocked, aborted or protected
operations. These are guest work counters. Measure frame rate separately.
