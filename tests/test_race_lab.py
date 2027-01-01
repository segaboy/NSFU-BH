# SPDX-License-Identifier: Apache-2.0
"""Balance of whole races on synthetic roads, with the guest's own code."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import convert
import race_lab

ROADS = 6


def median(values):
    return sorted(values)[len(values)//2]


@unittest.skipUnless(shutil.which("clang") or shutil.which("cc"), "requires a C compiler")
class Balance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with ThreadPoolExecutor(3) as pool:
            cls.races = list(pool.map(lambda seed: race_lab.race(race_lab.course_header(race_lab.road(seed))),
                                      range(1, ROADS+1)))

    def rows(self, driver, pro):
        return [row for races in self.races for row in races if row["driver"] == driver and row["pro"] == pro]

    def wins(self, driver, pro):
        return sum(row["place"] == 1 for row in self.rows(driver, pro))

    def test_club_is_easy_and_pro_takes_skill(self):
        self.assertGreaterEqual(self.wins("Average", 0), ROADS-1)
        self.assertGreaterEqual(self.wins("Good", 0), ROADS-1)
        self.assertLessEqual(self.wins("Throttle alone", 0), 1)
        self.assertEqual(self.wins("Throttle alone", 1), 0)
        self.assertEqual(self.wins("Careful", 1), 0)
        self.assertGreaterEqual(self.wins("Strong", 1), ROADS//2)
        self.assertGreaterEqual(self.wins("Test driver", 1), ROADS//2)

    def test_a_good_driver_stays_with_the_field(self):
        for pro in range(2):
            for row in self.rows("Good", pro):
                self.assertLess(abs(row["time"]-min(row["rival1"], row["rival2"], row["rival3"])), 10)
                self.assertLess(row["rails"], 4)

    def test_a_sprint_ends_at_its_finish_line(self):
        ends = convert.extras(dict(finish=300, seam=340))
        course = race_lab.course_header(race_lab.road(2), ends=ends)
        for sprint, lap in zip(race_lab.race(course), self.races[1], strict=True):
            self.assertEqual(sprint["driver"], lap["driver"])
            for name in ("alone", "rival1", "rival2", "rival3"):
                self.assertTrue(.6 < sprint[name]/lap[name] < .75, (sprint, lap))
            if sprint["driver"] == "Good" and not sprint["pro"]:
                self.assertEqual(sprint["place"], 1)

    def test_rails_do_not_replace_the_brakes(self):
        for held, driven in zip(self.rows("Throttle alone", 0), self.rows("Average", 0), strict=True):
            self.assertGreater(held["alone"], driven["alone"]+3)


@unittest.skipUnless(shutil.which("clang") or shutil.which("cc"), "requires a C compiler")
class Hills(unittest.TestCase):
    def test_hills_and_jumps_do_not_decide_a_race(self):
        """Everybody is as slow up a hill and as far in the air. So the same drivers win as on a level road."""
        def one(seed):
            rows, jumps = race_lab.hills(race_lab.road(seed), seed)
            self.assertEqual(sum(slope for _, slope, *_ in rows), 0)
            return race_lab.race(race_lab.course_header(rows, ends=convert.extras(dict(jumps=jumps), rows))), len(jumps)
        with ThreadPoolExecutor(3) as pool:
            runs = list(pool.map(one, range(1, ROADS+1)))
        self.assertGreater(sum(count for _, count in runs), ROADS//2)
        rows = {(name, pro): [row for races, _ in runs for row in races if (row["driver"], row["pro"]) == (name, pro)]
                for name in race_lab.DRIVERS for pro in range(2)}
        wins = {key: sum(row["place"] == 1 for row in some) for key, some in rows.items()}
        self.assertGreaterEqual(min(wins["Average", 0], wins["Good", 0]), ROADS-1, wins)
        self.assertLessEqual(max(wins["Throttle alone", 0], wins["Throttle alone", 1], wins["Careful", 1]), 1, wins)
        self.assertGreaterEqual(wins["Strong", 1]+wins["Good", 1], ROADS//2, wins)
        for pro in range(2):
            for row in rows["Good", pro]+rows["Test driver", pro]:
                self.assertLess(abs(row["time"]-min(row["rival1"], row["rival2"], row["rival3"])), 12, row)
                self.assertLess(row["rails"], 6, row)


@unittest.skipUnless(shutil.which("clang") or shutil.which("cc"), "requires a C compiler")
class Drags(unittest.TestCase):
    def test_the_test_driver_finds_its_way(self):
        """It has to finish on every strip, or no film and no check could rely on it."""
        def one(seed):
            return race_lab.drags(race_lab.strip(seed), runs=1, racers=dict(test=race_lab.RACERS["Test driver"]))
        with ThreadPoolExecutor(3) as pool:
            for seed, races in enumerate(pool.map(one, range(24))):
                for row in races:
                    self.assertEqual((row["wins"], row["lost"], row["perfect"]), (1, 0, 1), (seed, row))

    def test_four_cars_fit_through_two_lanes(self):
        """A slow car in one of the two lanes would end the race of everyone behind it."""
        racers = {name: race_lab.RACERS[name] for name in ("Average", "Strong", "Test driver")}
        with ThreadPoolExecutor(3) as pool:
            for races in pool.map(lambda start: race_lab.drags(race_lab.narrows(start), runs=30, racers=racers),
                                  range(500, 1001, 100)):
                for row in races:
                    self.assertLess(row["lost"], 1 if row["driver"] == "Test driver" else 10, row)


@unittest.skipUnless(shutil.which("clang") or shutil.which("cc"), "requires a C compiler")
class Slides(unittest.TestCase):
    def scores(self, event, road, count):
        with ThreadPoolExecutor(3) as pool:
            runs = list(pool.map(lambda seed: race_lab.slides(race_lab.course_header(road(seed)), event=event),
                                 range(1, count+1)))
        return {name: [row for run in runs for row in run if row["driver"] == name] for name in race_lab.DRIFTERS}

    def test_medals_of_drift_attack_take_skill(self):
        runs = self.scores("attack", race_lab.road, 9)
        medal = {name: median([row["medal"] for row in rows]) for name, rows in runs.items()}
        self.assertLessEqual(medal["Beginner"], 2)
        self.assertGreaterEqual(medal["Strong"], 2)
        self.assertEqual(medal["Test driver"], 3)
        self.assertLess(median([row["score"] for row in runs["Beginner"]]),
                        median([row["score"] for row in runs["Strong"]])*2/3)
        # Every build records this one, so it has to earn a medal anywhere.
        # Banking its points in time keeps it well clear of the limit.
        self.assertGreaterEqual(min(row["medal"] for row in runs["Test driver"]), 2)

    def test_a_lap_of_a_drift_track(self):
        for row in self.scores("track", race_lab.drift_course, 9)["Test driver"]:
            self.assertGreater(row["score"], 1000)
            self.assertLess(row["time"], 30)
            self.assertLessEqual(row["rails"], 1)


if __name__ == "__main__":
    unittest.main()
