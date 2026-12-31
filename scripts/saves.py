# SPDX-License-Identifier: Apache-2.0
"""Take a Circuit.sav along to another package of the game.

    python scripts/saves.py <old Circuit.sav> --package <new package>

The file has a short header from BootHush, and behind it a piece of the guest's memory. In the v19 game and in the menu
packages up to 0.20.0 these are the 1,024 bytes of the records in src/profile.h. From 0.21.0 on the menu keeps 4,096,
for the vinyls of all cars lie behind the records, and from 0.31.0 on 36,864, with the pages of all players in front of
the one who plays. BootHush refuses a file for another piece, so a plain copy is not enough. Whatever both files have is
at the same address, so it keeps its place. The rest is zero in the new file, or has no room there. A save file that the
new package already has stays as it is.
"""
import argparse
from hashlib import sha256
from pathlib import Path

if __package__:
    from . import nsfu_machine as machine
    from .convert import require
else:
    import nsfu_machine as machine
    from convert import require

FILE = "Circuit.sav"
PLACE = dict(target_id="3do.dram_2m", offset=0x1a0000, length=1024)  # The records in a v19 package, and those of the one who plays in the menu.
PAGE = 4096  # Of one player.
MAGIC = bytes.fromhex("4e484201")  # RECORD_MAGIC of src/profile.h.


def pack(place, data):
    """A save file with this piece of memory."""
    require(len(data) == place["length"], "a save of another length")
    head = "BHBAT01", place["target_id"], str(place["offset"]), str(len(data)), sha256(data).hexdigest(), ""
    return "\n".join(head).encode("ascii")+data


def unpack(raw):
    """The place and the contents of a save file."""
    parts = raw.split(b"\n", 5)
    require(len(parts) == 6 and parts[0] == b"BHBAT01" and parts[2].isdigit() and parts[3].isdigit(), "not a save file of BootHush")
    _, target, offset, length, check, data = parts
    require(int(length) == len(data) and sha256(data).hexdigest().encode("ascii") == check, "the save file is damaged")
    return dict(target_id=target.decode("ascii"), offset=int(offset), length=len(data)), data


def page_of(raw):
    """The page of the one who plays, out of a save file."""
    place, data = unpack(raw)
    start = PLACE["offset"]-place["offset"]
    require(place["target_id"] == PLACE["target_id"] and 0 <= start <= len(data)-PLACE["length"], "the save file belongs to another game")
    return data[start:]


def placed(place, page, others=()):
    """A save file for this place with the page of the one who plays, and the pages of others by the number of their place."""
    start = PLACE["offset"]-place["offset"]
    data = bytearray(place["length"])
    for at, raw in [(PAGE*number, raw) for number, raw in others]+[(start, page)]:
        require(0 <= at <= len(data)-len(raw), "a page without a place in the save file")
        data[at:at+len(raw)] = raw
    return pack(place, bytes(data))


def fitted(raw, place):
    """The same save file for another package, and whether something has no room there."""
    old, data = unpack(raw)
    page_of(raw)
    first, end = (choose(x["offset"]+k*x["length"] for x in (old, place)) for choose, k in ((max, 0), (min, 1)))
    kept = data[first-old["offset"]:end-old["offset"]]
    new = bytes(first-place["offset"])+kept+bytes(place["offset"]+place["length"]-end)
    return pack(place, new), any(data[:first-old["offset"]]) or any(data[end-old["offset"]:])


def carry(source, package):
    """Put a save file into a package that has none. Returns its path, and whether something had no room."""
    package = Path(package).resolve(strict=True)
    raw, out = Path(source).read_bytes(), package/FILE
    place = machine.read(package/"nsfu.images.json").get("save", PLACE)
    require(page_of(raw)[:4] == MAGIC, "the save file belongs to another game")
    new, lost = fitted(raw, place)
    require(not out.exists(), f"{out} exists already, so move it away first")
    with out.open("xb") as file:
        file.write(new)
    return out, lost


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("save", type=Path, help="the Circuit.sav of the old package")
    ap.add_argument("--package", type=Path, required=True, help="the new package, which must not have one yet")
    args = ap.parse_args()
    out, lost = carry(args.save, args.package)
    print(out)
    if lost:
        print("This package only keeps the records, options and career of one player. Vinyls and other players stay behind.")


if __name__ == "__main__":
    main()
