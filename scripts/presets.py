# SPDX-License-Identifier: Apache-2.0
"""The cars that the PC game has put together itself: those of all rivals, and the one that it lends the player for the first
event of the career.

How they are stored follows Michael Malura's re-nfsu, engine/assets/car_presets.cpp. See NOTICE.
"""
from dataclasses import dataclass
import struct

if __package__:
    from . import convert
    from .convert import require
else:
    import convert
    from convert import require

PRESET, PAIRS = 0x408, 0x48       # Bytes of such a car, and where its choices begin.
HOOD_DECAL, WIDE = 19, 6          # The game never puts the first on, and a wide body replaces four parts.
PAINT, VINYLS, INKS, BRANDS = 30, 31, 42, 59  # Slots of the paint, four vinyls, four colours for each, and the decals.
SPOILER_PAINT, BRAKE_PAINT, PIPE_PAINT, RIM_PAINT, TINT, NEON = 38, 39, 40, 41, 115, 116
PLACES = 8                        # Slots for the decals of each zone, from the hood on.


def named(*words):
    """The number by which the game knows something with this name."""
    return convert.solid_key(" ".join(map(str, words)).upper().encode("ascii"))


@dataclass(frozen=True)
class Preset:
    """A car and the keys of its parts by their slots."""
    name: str
    key: int
    car: str
    parts: dict


def presets(raw):
    """All of them in an unpacked FrontB.lzc, by the keys that the events of the career know them by."""
    found = {}
    for tag, start, end in convert.chunks(raw, recursive=True):
        if tag != 0x30220:
            continue
        require((end-start) % PRESET == 0, "bad cars of rivals")
        for at in range(start, end, PRESET):
            car, name = (raw[at+place:at+place+32].split(b"\0")[0].decode("ascii") for place in (8, 0x28))
            parts = {slot: part for slot, part in struct.iter_unpack("<2I", raw[at+PAIRS:at+PRESET]) if part and slot != HOOD_DECAL}
            found[named(name)] = Preset(name, named(name), car, parts)
    require(found, "no cars of rivals in this game data")
    return found
