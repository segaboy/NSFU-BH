# SPDX-License-Identifier: Apache-2.0
"""Add a private stock RX7 14th and Vine Construction drag profile to a v19 game package."""
import build
import courses

TRACK = 1201
# Launch, four manual upshifts, nitrous and two lane taps. The replay carries
# switch edges only. All outcomes are guest decisions.
RUN = [(0,29),(1,40),(513,1),(1,16),(129,4),(641,1),(129,17),
       (513,1),(1,66),(513,1),(1,56),(5,2),(1,80),(9,2),(1,290)]
CONTROLS = ("echo NSFU-BH Drag   W gas   S brake   A/D lane   Space shift up   "
            "S+Space shift down   F nitrous   E pause   R retry")


def prepare(package, data, boothush, convert_only=False):
    return courses.stock(package, data, boothush, TRACK, "Drag-NSFU-BH.cmd", "drag.json",
                         lambda *course: build.schedule(RUN), 160, CONTROLS, convert_only)


if __name__ == "__main__":
    courses.main(__doc__, prepare)
