# SPDX-License-Identifier: Apache-2.0
"""Take a Circuit.sav along to another package of the game.

    python scripts/saves.py <old Circuit.sav> --package <new package>

The file has a short header from BootHush, and behind it the save page of the guest (src/profile.h). In the v19 game and
in the menu packages up to 0.20.0 this page has 1,024 bytes. From 0.21.0 on the menu keeps 4,096, for the vinyls of all
cars lie behind the records. BootHush refuses a page of another length, so a plain copy of the file is not enough.
Everything else has the same place on both pages: a longer one gets zeros at its end, and a shorter one has no room for
the vinyls. A save file that the new package already has stays as it is.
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
PLACE = dict(target_id="3do.dram_2m", offset=0x1a0000, length=1024)  # The page of a v19 package.
MAGIC = bytes.fromhex("4e484201")  # RECORD_MAGIC of src/profile.h.


def pack(place, page):
    """A save file with this page."""
    require(len(page) == place["length"], "a save page of another length")
    head = "BHBAT01", place["target_id"], str(place["offset"]), str(len(page)), sha256(page).hexdigest(), ""
    return "\n".join(head).encode("ascii")+page


def unpack(raw):
    """The place and the page of a save file."""
    parts = raw.split(b"\n", 5)
    require(len(parts) == 6 and parts[0] == b"BHBAT01" and parts[2].isdigit() and parts[3].isdigit(), "not a save file of BootHush")
    _, target, offset, length, check, page = parts
    require(int(length) == len(page) and sha256(page).hexdigest().encode("ascii") == check, "the save file is damaged")
    return dict(target_id=target.decode("ascii"), offset=int(offset), length=len(page)), page


def fitted(raw, place):
    """The same save file for a page of another length."""
    old, page = unpack(raw)
    require((old["target_id"], old["offset"]) == (place["target_id"], place["offset"]), "the save file belongs to another game")
    return pack(place, page[:place["length"]].ljust(place["length"], b"\0"))


def carry(source, package):
    """Put a save file into a package that has none. Returns its path, and whether something had no room."""
    package = Path(package).resolve(strict=True)
    raw, out = Path(source).read_bytes(), package/FILE
    place = machine.read(package/"nsfu.images.json").get("save", PLACE)
    page = unpack(raw)[1]
    require(page[:4] == MAGIC, "the save file belongs to another game")
    new = fitted(raw, place)
    require(not out.exists(), f"{out} exists already, so move it away first")
    with out.open("xb") as file:
        file.write(new)
    return out, any(page[place["length"]:])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("save", type=Path, help="the Circuit.sav of the old package")
    ap.add_argument("--package", type=Path, required=True, help="the new package, which must not have one yet")
    args = ap.parse_args()
    out, lost = carry(args.save, args.package)
    print(out)
    if lost:
        print("This package has no vinyls, so those of the old one stay behind.")


if __name__ == "__main__":
    main()
