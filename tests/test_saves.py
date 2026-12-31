# SPDX-License-Identifier: Apache-2.0
"""A save file on its way to another package."""
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import hub
import saves

RECORDS = saves.MAGIC+bytes(range(1, 253))*4+b"last word is"
VINYLS = b"NHE1"+bytes(range(256))*11
MENU = dict(saves.PLACE, length=4096)  # The save of the menu packages from 0.21.0 to 0.30.0.


class Saves(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.old = self.root/"Old.sav"

    def package(self, name, save=None):
        (self.root/name).mkdir()
        (self.root/name/"nsfu.images.json").write_text(json.dumps(dict(images=[], **(dict(save=save) if save else {}))))
        return self.root/name

    def test_a_page_on_both_boards(self):
        """From v19 to the menu, and from there back again. The vinyls have no room on v19."""
        self.old.write_bytes(saves.pack(saves.PLACE, RECORDS[:1024]))
        new, lost = saves.carry(self.old, self.package("menu", hub.SAVE))
        self.assertEqual((new.name, lost, saves.unpack(new.read_bytes())[0]), ("Circuit.sav", False, hub.SAVE))
        self.assertEqual(saves.page_of(new.read_bytes()), RECORDS[:1024]+bytes(saves.PAGE-1024))
        new.write_bytes(saves.placed(hub.SAVE, RECORDS[:1024]+VINYLS))
        again, lost = saves.carry(new, self.package("race"))
        self.assertTrue(lost)
        self.assertEqual(again.read_bytes(), self.old.read_bytes())

    def test_a_save_of_the_time_with_one_player(self):
        """They get the first place among all, and lose nothing. On the way back the others stay behind."""
        page = (RECORDS[:1024]+VINYLS).ljust(saves.PAGE, b"\0")
        self.old.write_bytes(saves.pack(MENU, page))
        new, lost = saves.carry(self.old, self.package("menu", hub.SAVE))
        self.assertEqual((lost, saves.unpack(new.read_bytes())[1]), (False, bytes(hub.SAVE["length"]-saves.PAGE)+page))
        for others in (), [(3, RECORDS[:1024])]:
            new.write_bytes(saves.placed(hub.SAVE, page, others))
            back, lost = saves.carry(new, self.package(f"before-{len(others)}", MENU))
            self.assertEqual((lost, back.read_bytes()), (bool(others), self.old.read_bytes()))

    def test_a_save_file_is_never_replaced(self):
        package = self.package("menu", hub.SAVE)
        self.old.write_bytes(saves.pack(saves.PLACE, RECORDS[:1024]))
        (package/saves.FILE).write_bytes(b"the player's")
        with self.assertRaisesRegex(ValueError, "exists already"):
            saves.carry(self.old, package)
        self.assertEqual((package/saves.FILE).read_bytes(), b"the player's")

    def test_other_files_are_refused(self):
        package, good = self.package("menu", hub.SAVE), saves.pack(saves.PLACE, RECORDS[:1024])
        for raw, message in ((b"PK\3\4"+bytes(2000), "not a save file"), (good[:-1], "damaged"), (good[:-1]+b"?", "damaged"),
                             (saves.pack(dict(saves.PLACE, offset=0x1b0000), RECORDS[:1024]), "another game"),
                             (saves.pack(saves.PLACE, bytes(1024)), "another game")):
            self.old.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, message):
                saves.carry(self.old, package)
        self.assertFalse((package/saves.FILE).exists())

    def test_the_guest_has_the_same_page(self):
        source = (ROOT/"src/profile.h").read_text("utf-8")
        magic, = re.findall(r"#define RECORD_MAGIC (0x[0-9a-f]{8})", source)
        self.assertEqual(int(magic, 16).to_bytes(4, "little"), saves.MAGIC)
        self.assertEqual(hub.SAVE["target_id"], saves.PLACE["target_id"])
        self.assertIn("0x1a0400", source)


if __name__ == "__main__":
    unittest.main()
