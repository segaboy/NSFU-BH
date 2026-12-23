# Race instruments

The PC media build uses an indexed PS1 texture page for the race overlay at
640 × 480. The ARM60 writes GP0 packets after the road and chase-view passes.
The 32X rear-view mirror occupies x 192–447 and y 68–123. The countdown and
pause menu start below it. The chip monitor sits outside the game viewport.

## Private conversion

[Instruments](../scripts/instruments.py) reads the owner's PC installation using
the [texture reader](textures.md) and the same start-line projection as
[the course converter](../scripts/convert.py). These readers use formats
documented by Michael Malura's re-nfsu. See [NOTICE](../NOTICE).
Keep the generated atlas, palette and radar header with private build products.

| Source | Use |
| --- | --- |
| `Global/INGAMEB.BUN` | Third-person tachometer backing, RPM needle, nitrous scale and reserve mask, shift lights and race corner |
| `Languages/LanguageTextures.bin` | Conduit italic and LCD glyph textures |
| `Languages/English.bin` | FNTF glyph coordinates and the selected circuit's display name |
| `Tracks/TEX<id>TRACK.BIN` | Overhead city map for this circuit |
| `Tracks/TRACKB<id>.lzc` | Racing line and tangents at each eight-metre sector |

The converter removes the bright schematic line in the PC map and draws the
resampled racing line in the circular frame. The street background uses an
approximate scale. Some landmarks on the overview differ from the course
geometry. The line and markers use the same projection and start-line origin.
Each entry in the private `radar.h` stores two position bytes and a signed
two-byte heading vector. A compile-time check matches its length to the course.

`bake(data, track)` returns 65,536 index bytes and a 512-byte little-endian
BGR555 palette. `radar(data, track, output / "radar.h")` emits the matching
guest table. The build sets `NSFU_INSTRUMENTS` and `NSFU_RADAR` together.

| PS1 VRAM region in words | Contents |
| --- | --- |
| x 896–1023, y 256–511 | 256 × 256 8-bit page, two texels per word |
| x 0–255, y 511 | 256-entry CLUT |

Index zero is transparent. Indices 1–159 are opaque. Indices 160–255 have
the STP flag and use the GPU's half-blend mode. Every dark opaque color has at
least one step in each channel. Otherwise an ink could turn it into black, which
shows the picture behind. The atlas packs face art and
map across the top, followed by masks, LCD and Conduit numerals, labels, a
small character set and a centered circuit name. The tick marks and trim are
new artwork. The face covers 0–10,000 rpm with a fixed warm-colored upper band.

## Live behavior

[The guest](../src/instruments.h) scales the ColecoVision tachometer reply
against the active car's redline and rotates the needle in 100 rpm increments.
The NES returns the gear. Reverse follows the sign of the speed. The Atari
5200's 30-step reserve reveals two rows per step. Active boost changes its
color. The two 32X processors control the shift lamps and urgency flash.

The cyan arrow follows the player's sector and tangent. Amber marks the rival,
green marks the next gate and red marks nearby traffic. The gate and bend
bars, warnings, brake heat, damage, slip and gap indicators use board replies.
The pause and result screens retain race settings, best lap and challenge wins.

## Checks

Run the synthetic tests from the repository root. Set `NSFU_TEST_DATA` to
the local imported data directory to include all eight circuit conversions.

```powershell
python -m unittest discover -s tests -p test_instruments.py -v
```
