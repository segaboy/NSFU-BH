# SPDX-License-Identifier: Apache-2.0
"""What the recorded tours of the career begin with, on the made-up career."""
from hashlib import sha256
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import career
import check_hub
import demo
import hub
import line
import style
import tour


class Tours(unittest.TestCase):
    def setUp(self):
        self.me = career.Career(demo.career())
        self.me.begin(0)
        self.me.choose("COUPE")

    def test_a_drag_race_is_on_the_map(self):
        number = tour.drag_night(self.me)
        self.assertEqual(self.me.events[number]["mode"], "drag")
        self.assertIn(number, self.me.opened())
        self.assertIsNone(self.me.lock(number))
        self.me.finish(number, 0, True)
        with self.assertRaisesRegex(ValueError, "no such event"):
            tour.drag_night(self.me)

    def test_shopping_fits_what_the_cash_pays_for(self):
        self.me.finish(1, 0, True)  # It puts an engine and tires in the shop.
        for part in range(9):
            if part not in (2, 7):
                self.me.bought.update((part, level) for level in (1, 2, 3))
        self.me.cash = 1000
        steps = tour.shopping(self.me)
        engine, tires = self.me.prices[2][0], self.me.prices[7][0]
        self.assertEqual((self.me.cash, self.me.fitted), (1000-engine-tires, [0, 0, 1, 0, 0, 0, 0, 1, 0]))
        pressed = [value for value, _ in steps if value]
        self.assertEqual(pressed, [tour.DOWN]*2+[tour.RIGHT, tour.SPACE]+[tour.DOWN]*5+[tour.RIGHT, tour.SPACE])
        self.assertEqual(tour.shopping(self.me), [])

    def test_a_bare_car_gets_the_stars_that_the_next_event_asks_for(self):
        events, points = demo.career(), demo.style()
        offers = [[0, 1, 2, 3]]*(len(career.COATS)+len(career.LOOKS))
        me = career.Career(events, style.asked(events, points, offers), points["worth"], style.stars(points["worth"]))
        me.begin(0)
        me.choose("COUPE")
        for number in (1, 2, 3, 4, 5, 6):
            me.finish(number, 0, True)
        me.cash = 100000
        self.assertTrue(all(me.lock(number) for number in me.opened()))
        check_hub.prepare(me, offers)
        self.assertEqual((me.opened(), me.lock(7)), ([7], None))
        self.assertFalse(me.missing())
        cash = me.cash
        check_hub.prepare(me, offers)  # Nothing more to buy.
        self.assertEqual(me.cash, cash)

    def test_no_cash_no_parts(self):
        self.me.finish(1, 0, True)
        self.me.cash = 10
        self.assertEqual(tour.shopping(self.me), [])

    def test_a_long_race_leaves_less_time_for_the_shop(self):
        self.me.finish(1, 0, True)
        cash = self.me.cash = 1300
        rich, keys, frames = tour.afterwards(self.me, 60)
        self.assertEqual(sum(map(bool, rich.fitted)), 2)
        less, fewer, shorter = tour.afterwards(self.me, (frames-1)/30)
        self.assertEqual(sum(map(bool, less.fitted)), 1)
        self.assertLess(shorter, frames)
        self.assertLess(len(fewer), len(keys))
        none, _, shortest = tour.afterwards(self.me, 1)
        self.assertEqual((none.cash, sum(none.fitted), self.me.cash), (cash, 0, cash))
        self.assertLess(shortest, shorter)

    def test_the_page_of_style_points_takes_its_time(self):
        self.me.finish(1, 0, True)
        self.me.cash = 1300
        _, plain, frames = tour.afterwards(self.me, 60)
        _, keys, longer = tour.afterwards(self.me, 60, True)
        self.assertEqual(longer-frames, tour.PAGE+3)
        self.assertEqual(sum(value == tour.SPACE for _, value in keys), sum(value == tour.SPACE for _, value in plain)+1)
        _, hurried, shortest = tour.afterwards(self.me, 1, True)
        self.assertLess(shortest, longer)
        self.assertEqual([value for _, value in hurried if value][:3], [tour.SPACE]*3)

    def test_a_page_with_much_on_offer_hurries(self):
        few, many = ([(tour.DOWN, 3), (0, 20)]*times for times in (tour.SHOWN_S, 2*tour.SHOWN_S))
        self.assertEqual(tour.hurried(few), few)
        quick = tour.hurried(many)
        self.assertEqual([keys for keys, _ in quick], [keys for keys, _ in many])
        self.assertTrue(all(frames == 3 for keys, frames in quick if keys) and all(frames >= 3 for _, frames in quick))
        self.assertLessEqual(sum(frames for _, frames in quick), 30*tour.SHOWN_S)

    def test_the_hand_brake_waits_for_a_bend(self):
        """The test driver steers in short taps, and in a bend mostly to the same side."""
        straight, bend = [tour.GAS | tour.LEFT, tour.GAS | tour.RIGHT, tour.GAS]*100, [tour.GAS | tour.RIGHT]*3+[tour.GAS]
        keys = straight+bend*15+straight
        self.assertAlmostEqual(tour.bend(keys, 5), 10, delta=1)
        self.assertEqual((tour.bend(keys, 14), tour.bend(straight, 2)), (14, 2))

    def test_a_saved_career(self):
        self.me.finish(1, 0, True)
        self.me.buy(2, 1)
        self.me.used.add(12)
        game = SimpleNamespace(cars=[dict(name="HATCH"), dict(name="COUPE")],
                               manifest=dict(save=dict(target_id="ram", offset=64, length=4096)))
        with TemporaryDirectory() as folder:
            path = Path(folder)/"Test.sav"
            check_hub.save_career(game, path, self.me, level=2, races=5, score=4321)
            *head, page = path.read_bytes().split(b"\n", 5)
        self.assertEqual(head, [b"BHBAT01", b"ram", b"64", b"4096", sha256(page).hexdigest().encode()])
        words, more = struct.unpack("<256I", page[:1024]), struct.unpack("<768I", page[1024:])
        # The style points, and every movie is off.
        rest = dict(enumerate(more[1:], 1))
        self.assertEqual((page[1024:1028], rest.pop(101), rest.pop(check_hub.FILMED), any(rest.values())),
                         (b"NHE1", 4321, 0xffffffff, False))
        got = check_hub.car_and_cash(SimpleNamespace(records=words))
        self.assertEqual(got, dict(car=2, level=2, cash=self.me.cash, earned=self.me.earned, bought=1 << 6, fitted=1 << 4,
                                   won=(3, 0, 0, 0), used=1, races=5, wins=5))

    def test_the_test_driver_takes_the_wheel_in_a_copy(self):
        """Its program goes to the end of the disc, or in place of the one that starts with the board."""
        with TemporaryDirectory() as folder:
            root, original = Path(folder)/"game", Path(folder)/"v19"
            (original/line.DRIVERS).mkdir(parents=True)
            root.mkdir()
            for number in (1001, 1201):
                (original/line.DRIVERS/f"{number}.arm").write_bytes(b"%d" % number*1000)
            images = [dict(path="race.arm", sha256="")]
            for name in (check_hub.machine.CLI, check_hub.machine.MACHINE, check_hub.hub.BOARD+".lock.json", "race.arm"):
                (root/name).write_bytes(b"old")
            disc = bytearray(8*hub.SECTOR)
            struct.pack_into("<I", disc, 4, 8)
            (root/hub.DISC).write_bytes(disc)
            game = SimpleNamespace(root=root, original=original, disc=root/hub.DISC, courses=[dict(name="1001"), dict(name="1201")],
                                   manifest=dict(images=images, media=dict(path=hub.DISC, sha256="")))
            for number, folder in ((1201, Path(folder)/"strip"), (1001, Path(folder)/"loop")):
                folder.mkdir()
                out = check_hub.chauffeur(game, folder, number)
                raw, manifest = (out/hub.DISC).read_bytes(), check_hub.machine.read(out/"nsfu.images.json")
                self.assertEqual(manifest["media"]["sha256"], sha256(raw).hexdigest())
                if number == 1001:
                    self.assertEqual(raw, bytes(disc))
                    row, = manifest["images"]
                    self.assertEqual((out/row["path"]).read_bytes(), b"1001"*1000)
                    self.assertEqual(row["sha256"], sha256(b"1001"*1000).hexdigest())
                    continue
                lba, count = struct.unpack_from("<2I", raw, 16+hub.COURSE.size+44)
                self.assertEqual((lba, count, struct.unpack_from("<I", raw, 4)[0]), (8, 2, 10))
                self.assertEqual(raw[lba*hub.SECTOR:].rstrip(b"\0"), b"1201"*1000)
                self.assertEqual(len(raw), 10*hub.SECTOR)
            self.assertEqual((root/"race.arm").read_bytes(), b"old")


if __name__ == "__main__":
    unittest.main()
