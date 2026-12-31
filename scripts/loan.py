# SPDX-License-Identifier: Apache-2.0
"""What the car wears that the PC game lends the player for the first event of the career.

The game names every part of it by a key. Here they become the numbers that the menu's disc has for them, in the words with
which a save file keeps the looks of the player's own car. Which slot of the car means what follows Michael Malura's re-nfsu,
engine/assets/car_livery.cpp and engine/scene/car_model.cpp. See NOTICE.
"""
if __package__:
    from . import bodywork, decals, kits, looks, presets, shapes, skins, stickers
else:
    import bodywork
    import decals
    import kits
    import looks
    import presets
    import shapes
    import skins
    import stickers

LAYERS, DYES = 4, 3               # Of vinyls, and colours of each.
USUAL = 1, 0, 2                   # The colours of a layer that names none, as on the page of the vinyls.
SHIFTS = 0, 8, 13                 # Of the paint, the tint and the light in a look, as in src/looks.h.
# The parts with a paint of their own, in the order of that file: their slots, and the lists of looks.py.
ACCENTS = dict(spoiler=(presets.SPOILER_PAINT, "paints"), rims=(presets.RIM_PAINT, "rims"), exhaust=(presets.PIPE_PAINT, "pipes"),
               brakes=(presets.BRAKE_PAINT, "brakes"))


def _place(rows, key):
    """Where the game's part lies in a list, or None."""
    return next((i for i, row in enumerate(rows) if key and row.get("key") == key), None)


def worn(given, package):
    """The car on loan in the words of CareerLoan in src/career.h, and the names of the parts that this disc lacks. The car
    wears the stock ones in their place.

    given is the loan of career.py. package has the lists of all parts: blocks and vinyls by cars, colors and stickers.
    """
    car, parts, lost = given["car"], {slot: key for slot, key in given["parts"]}, []

    def find(rows, slot, name):
        at = _place(rows, parts.get(slot))
        if at is None and slot in parts:
            lost.append(name)
        return at

    kinds = package.blocks[car][0] if package.blocks else [[dict(level=0)]]*len(shapes.BLOCKS)
    coat = [0]*len(kinds)
    for kind, slot in kits.SLOTS.items():
        i = shapes.BLOCKS.index(kind)
        coat[i] = find(kinds[i], slot, kind) or 0
    coat[0] = find(kinds[0], presets.WIDE, "wide body") or 0
    look = accent = 0
    for (kind, slot), shift in zip(looks.SLOTS.items(), SHIFTS, strict=True):
        at = find(package.colors.get(kind+"s", []), slot, kind)
        look |= 0 if at is None else at+1 << shift
    for i, (part, (slot, colours)) in enumerate(ACCENTS.items()):
        at = find(package.colors.get(colours, []), slot, f"paint of the {part}")
        accent |= 0 if at is None else at+1 << 8*i
    # The game puts the first vinyl right onto the paint, and the menu counts from the top.
    rows, used, layers = package.vinyls[car]["vinyls"] if package.vinyls else [], [], []
    for i in range(LAYERS):
        at = find(rows, presets.VINYLS+i, f"vinyl {i+1}")
        if at is None or at in used:
            continue
        used.append(at)
        number = skins.numbered(package.vinyls)[rows[at]["group"], rows[at]["name"]]
        dyes = [_place(package.colors["inks"], parts.get(presets.INKS+LAYERS*i+n)) for n in range(DYES)]
        dyes = [usual if dye is None else dye for dye, usual in zip(dyes, USUAL)]
        layers.insert(0, number | sum(dye << 10+7*n for n, dye in enumerate(dyes)))
    return dict(car=car, look=look, accent=accent, coat=bodywork.words(coat, [row[at]["level"] for row, at in zip(kinds, coat)]),
                layers=layers+[0]*(LAYERS-len(layers)), stickers=_stuck(car, parts, package.stickers, lost, coat[0])), lost


def _stuck(car, parts, index, lost, body=0):
    """The words of its stickers. A car without any parts of its own is as it was built. body is the number of its wide body,
    or zero: this one has another part for the places on each door and panel, and the same makers belong to them."""
    found, small = {}, set()
    if not parts or not index:
        return stickers.words(found)
    makers = {key: i+1+stickers.BLACK*black for i, maker in enumerate(index["makers"]) for black, key in enumerate(maker.get("keys", ())) if key}
    for zone, slot in decals.SLOTS.items():
        layouts = index["cars"][car].get("layouts", {}).get(zone, [])
        # A zone has large places or more small ones. Without a word about it, they are the ones that the car was built with.
        area = parts.get(slot) or next((key for key, stock in layouts if stock), None)
        which = next((i for i, (key, _) in enumerate(layouts) if key == area), None)
        if body and slot in decals.SIDES:
            slot += decals.BEYOND
            some = [i for i, (_, first) in enumerate(stickers.LAYOUTS[zone]) if index["cars"][car]["places"][stickers.numbered(first, body)]["bytes"]]
            which = max(some, default=None)
        if which is None:
            if slot in parts:
                lost.append(f"decals on the {zone}")
            continue
        if which:
            small.add(zone)
        for n in range(stickers.LAYOUTS[zone][which][0] if zone in stickers.LAYOUTS else 1):
            key = parts.get(presets.BRANDS+presets.PLACES*(decals.SLOTS[zone]-presets.HOOD_DECAL)+n)
            if key in makers:
                found[zone, n] = makers[key]
            elif zone == "rear window":
                found[zone, n] = stickers.BARE
            if key and key not in makers:
                lost.append(f"decal on the {zone}")
    return stickers.words(found, small)
