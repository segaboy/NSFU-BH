# SPDX-License-Identifier: Apache-2.0
"""What the car on loan wears on the menu's disc, with made-up lists of parts."""
from pathlib import Path
import re
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import bodywork
import career
import decals
import kits
import loan
import looks
import presets
import shapes
import skins
import stickers

named = presets.named

INKS = [dict(name=f"INK {i}", key=named("ink", i)) for i in range(40)]


def package(**more):
    """The lists of a disc with one car. Its parts of each kind are stock, level one and level three."""
    vinyls = [dict(name=name, group=group, key=named("vinyl", name)) for group, name in ((0, "FLAMES"), (0, "TEAR"), (3, "KITE"), (5, "STRIPE"))]
    layouts = {zone: [[named(zone, size), size == "large"] for size, _ in zip(("large", "small"), stickers.LAYOUTS.get(zone, " "))] for zone in stickers.ZONES}
    return SimpleNamespace(**dict(dict(
        blocks={"COUPE": ([[dict(level=level, key=named(kind, level)) for level in (0, 1, 3)] for kind in shapes.BLOCKS],)},
        colors=dict(inks=INKS, **{kind+"s": [dict(level=1, key=named(kind, i)) for i in range(5)] for kind in (*looks.KINDS, *looks.ACCENTS)}),
        vinyls={"COUPE": dict(vinyls=vinyls)},
        stickers=dict(makers=[dict(name=name, keys=[named(name, "white"), named(name, "black")]) for name in ("NOVA", "OAK")],
                      cars={"COUPE": dict(layouts=layouts, places=places())})), **more))


def places():
    """All of the usual ones. The first wide body has all as well, and the second one lacks those on its left door and has one on its right panel."""
    lacks = {stickers.numbered(place, 2) for place in (*range(6), 16, 17)}
    return [dict(bytes=int(place < stickers.numbered(0, 3) and place not in lacks)) for place in range(stickers.PLACES)]


def lend(*parts, **more):
    """What the car wears with these slots and names, and what the disc lacks."""
    return loan.worn(dict(car="COUPE", parts=[[slot, named(*(name if isinstance(name, tuple) else (name,)))] for slot, name in parts]), package(**more))


def place(zone, spot):
    return presets.BRANDS+presets.PLACES*(decals.SLOTS[zone]-presets.HOOD_DECAL)+spot


class LoanTests(unittest.TestCase):
    def test_a_part_of_each_kind(self):
        got, lost = lend(*((slot, (kind, 3 if slot % 2 else 1)) for kind, slot in kits.SLOTS.items()))
        numbers = [0]+[2 if kits.SLOTS[kind] % 2 else 1 for kind in shapes.BLOCKS[1:]]
        self.assertEqual((got["coat"], lost), (bodywork.words(numbers, [(0, 1, 3)[number] for number in numbers]), []))
        self.assertEqual((got["car"], got["look"], got["layers"], got["stickers"]), ("COUPE", 0, [0]*4, stickers.words({(stickers.ZONES[1], 0): stickers.BARE})))

    def test_colors(self):
        got, lost = lend((presets.PAINT, ("paint", 4)), (presets.TINT, ("tint", 0)), (presets.NEON, ("neon", 2)))
        self.assertEqual((got["look"], got["accent"], lost), (5 | 1 << 8 | 3 << 13, 0, []))

    def test_colors_of_single_parts(self):
        """A byte for each, in the order of src/looks.h. A spoiler takes the paints of the car, and the others have their own."""
        source = (Path(loan.__file__).parents[1]/"src/looks.h").read_text("utf-8")
        self.assertEqual([name.lower() for name in re.search(r"enum \{ ACCENT_SPOILER, .*ACCENTS \}", source)[0][7:-2].replace("ACCENT_", "").split(", ")],
                         ["spoiler", "rims", "pipes", "brakes", "accents"])
        self.assertEqual(list(loan.ACCENTS), ["spoiler", "rims", "exhaust", "brakes"])
        got, lost = lend((presets.SPOILER_PAINT, ("paint", 3)), (presets.RIM_PAINT, ("rim", 0)), (presets.PIPE_PAINT, ("pipe", 4)),
                         (presets.BRAKE_PAINT, ("brake", 1)))
        self.assertEqual((got["look"], got["accent"], lost), (0, 4 | 1 << 8 | 5 << 16 | 2 << 24, []))

    def test_vinyls(self):
        """The first one of the game lies right on the paint, and the first one of the menu on top. A vinyl that comes twice counts once,
        and one without colors has those of the menu."""
        numbers = skins.numbered(package().vinyls)
        got, lost = lend(*((presets.VINYLS+i, ("vinyl", name)) for i, name in enumerate(("KITE", "TEAR", "KITE", "STRIPE"))),
                         *((presets.INKS+i, ("ink", ink)) for i, ink in enumerate((7, 8, 9))), (presets.INKS+4, ("ink", 11)), (presets.INKS+5, ("ink", 99)))
        self.assertEqual([word & skins.NUMBERS for word in got["layers"]], [numbers[5, "STRIPE"], numbers[0, "TEAR"], numbers[3, "KITE"], 0])
        self.assertEqual([[word >> shift & 127 for shift in (10, 17, 24)] for word in got["layers"][:3]], [[1, 0, 2], [11, 0, 2], [7, 8, 9]])
        self.assertEqual(lost, [])

    def test_stickers(self):
        """A door has one layout. The hood has two, and it comes with the large places. A rear window without a name loses the one
        that the car was built with."""
        got, lost = lend((place("left door", 0), ("NOVA", "white")), (place("left door", 5), ("OAK", "black")), (place("windshield", 0), ("OAK", "white")),
                         (decals.SLOTS["left panel"], ("left panel", "small")), (place("left panel", 1), ("NOVA", "black")))
        self.assertEqual(lost, [])
        self.assertEqual(got["stickers"], stickers.words({("windshield", 0): 2, ("rear window", 0): stickers.BARE, ("left door", 0): 1,
                                                          ("left door", 5): 2 | stickers.BLACK, ("left panel", 1): 1 | stickers.BLACK}, {"left panel"}))
        named_too, _ = lend((place("rear window", 0), ("NOVA", "white")))
        self.assertEqual(named_too["stickers"], stickers.words({("rear window", 0): 1}))

    def test_a_wide_body(self):
        """It has its own places on the doors and panels, and as many on a panel as there is room for."""
        names = ((place("left door", 5), ("OAK", "black")), *((place("right panel", i), ("NOVA", "white")) for i in (0, 1)))
        for number, level in enumerate((1, 3), 1):
            got, lost = lend((presets.WIDE, ("body", level)), *names)
            self.assertEqual((got["coat"], lost), (bodywork.words([number]+[0]*10, [level]+[0]*10), []))
            wanted = {("left door", 5): 2 | stickers.BLACK, ("right panel", 0): 1, ("right panel", 1): 1}, {"left panel", "right panel"}
            if number == 2:
                wanted = {("right panel", 0): 1}, {"left panel"}
            self.assertEqual(got["stickers"], stickers.words({("rear window", 0): stickers.BARE, **wanted[0]}, wanted[1]))
        got, lost = lend((presets.WIDE, ("body", 3)), (decals.SLOTS["left door"]+decals.BEYOND, "AREA"))
        self.assertEqual(lost, ["decals on the left door"])

    def test_what_the_disc_lacks(self):
        got, lost = lend((kits.SLOTS["hood"], "UNKNOWN"), (presets.WIDE, "BODY"), (presets.RIM_PAINT, "RED"), (presets.PAINT, "UNKNOWN"),
                         (presets.VINYLS, "UNKNOWN"), (presets.VINYLS+1, ("vinyl", "TEAR")), (decals.SLOTS["left door"], "UNKNOWN"),
                         (place("windshield", 0), "UNKNOWN"))
        self.assertEqual(lost, ["hood", "wide body", "paint", "paint of the rims", "vinyl 1", "decal on the windshield", "decals on the left door"])
        self.assertEqual((got["coat"], got["look"], got["accent"], [word & skins.NUMBERS for word in got["layers"]]),
                         ([0]*3, 0, 0, [skins.numbered(package().vinyls)[0, "TEAR"], 0, 0, 0]))
        self.assertEqual(got["stickers"], stickers.words({("rear window", 0): stickers.BARE}))

    def test_as_it_was_built(self):
        """Without any parts, and on a disc without lists."""
        plain = dict(car="COUPE", look=0, accent=0, coat=[0]*3, layers=[0]*4, stickers=(0,)*stickers.WORDS)
        for more in ({}, dict(blocks={}, colors={}, vinyls={}, stickers=None)):
            got, lost = lend(**more)
            self.assertEqual((dict(got, coat=list(got["coat"])), lost), (plain, []))
            words = got["look"], *got["coat"], *got["layers"], *got["stickers"], got["accent"]
            self.assertEqual(career.LOAN.unpack(career.LOAN.pack(1, *words)), (1, *words))


if __name__ == "__main__":
    unittest.main()
