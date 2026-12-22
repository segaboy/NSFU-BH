# SPDX-License-Identifier: Apache-2.0
"""Add a private stock RX7 Drift Track 2 profile to a v19 game package."""
from garage import digest, require
import courses
import line

TRACK = 1302


def record(package, profile, race, driver, tmp):
    """The test driver's slides through one lap of a new profile, with the state after it.

    race is the profile's program, and driver the same with src/line.h.
    """
    folder = courses.STOCK[TRACK]
    played = {row["path"]: (tmp if row["path"].startswith(folder+"/") else package)/row["path"]
              for row in profile["images"]}
    slot, = (row["path"] for row in profile["images"] if row["sha256"] == digest(race))
    played[slot] = tmp/"driver.arm"
    played[slot].write_bytes(driver)
    (tmp/"lap").mkdir()
    presses, state = line.play(package, profile, played, line.CLUB, line.TRACK_S, tmp/"lap")
    return line.replay(presses), state


def lap(*args):
    presses, state = record(*args)
    require(state["phase"] in (4, 5), "the test driver did not finish its lap")
    return presses


def prepare(package, data, boothush, convert_only=False):
    return courses.stock(package, data, boothush, TRACK, "Drift-Track-NSFU-BH.cmd", "drift-track.json", lap, 100,
                         convert_only=convert_only)


if __name__ == "__main__":
    courses.main(__doc__, prepare)
