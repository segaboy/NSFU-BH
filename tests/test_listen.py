# SPDX-License-Identifier: Apache-2.0
"""List the sounds of a made-up game."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"scripts"), str(ROOT/"tests")]
import listen
import pcgame
import songs


def tone(hertz, seconds, loud, rate):
    return loud*np.sin(2*np.pi*hertz*np.arange(round(seconds*rate))/rate)


class Listen(unittest.TestCase):
    def test_what_it_hears(self):
        rate = 22050
        full = tone(1000, 1, 32767, rate)
        self.assertEqual(listen.heard(full, rate), [1., "once", -3., 1000, 0.])
        self.assertEqual(listen.heard(full/10, rate, (rate//2, rate)), [.5, "loop", -23., 1000, 0.])
        self.assertEqual(listen.heard(np.stack((full, full), 1), rate)[2], -3.)
        # Half of the time it is 20 dB softer, and one half of the loudness lies 10 dB below the other one's middle.
        self.assertEqual(listen.heard(np.r_[full, full/10], rate)[4], 10.)
        self.assertEqual(listen.heard(np.zeros(10), rate)[:3], [0., "once", -90.3])

    def test_a_game(self):
        with TemporaryDirectory() as tmp:
            banks, music = pcgame.write_sounds(tmp), pcgame.write_songs(tmp)
            # Two streams of the surroundings on one side, the second one in two blocks.
            pcm = [tone(hertz, seconds, 8000, listen.STREAMED)[:, None] for hertz, seconds in ((500, .5), (2000, 3))]
            pieces = [pcgame.song(part, sizes, rate=listen.STREAMED)[0] for part, sizes in zip(pcm, ([12000], [56000, 16000]))]
            (Path(tmp)/"SNDSTREAMS/AROUND.ast").write_bytes(b"".join(piece+bytes(-len(piece) % 128) for piece in pieces))
            (Path(tmp)/"SNDSTREAMS/BROKEN.ast").write_bytes(b"RIFF"+bytes(100))
            whole = (Path(tmp)/"Sound/IG_GLOBAL/WIND_00_MB.abk").read_bytes()
            (Path(tmp)/"Sound/IG_GLOBAL/BROKEN.abk").write_bytes(whole[:-50])
            (Path(tmp)/"Sound/IG_GLOBAL/EMPTY.abk").write_bytes(b"ABKC"+bytes(100))
            out = subprocess.run([sys.executable, "-B", ROOT/"scripts/listen.py", "--data", tmp, "--seconds", "2"], capture_output=True, text=True, check=True)
        rows = {row["file"]: row["heard"] for row in map(json.loads, out.stdout.splitlines())}
        wind = rows["Sound/IG_GLOBAL/WIND_00_MB.abk"]
        self.assertEqual(list(wind), ["1"])
        self.assertEqual(wind["1"][0], round(len(banks["common"][7].pcm)/banks["common"][7].rate, 2))
        self.assertEqual(wind["1"][1], "loop")
        self.assertEqual(len(rows["Sound/GLOBAL/FE_COMMON_MB.abk"]), 12)
        self.assertEqual(rows["SNDSTREAMS/AROUND.ast"]["sides"], 1)
        self.assertEqual({at: (row[0], row[3]) for at, row in rows["SNDSTREAMS/AROUND.ast"]["streams"].items()}, {"0": (.5, 500), "1": (3., 2000)})
        song = rows[songs.FILE]
        self.assertEqual((song["sides"], song["rate"], len(song["streams"])), (2, songs.RATE, len(music)))
        self.assertIsInstance(rows["SNDSTREAMS/BROKEN.ast"], str)
        self.assertIsInstance(rows["Sound/IG_GLOBAL/BROKEN.abk"], str)
        self.assertEqual(rows["Sound/IG_GLOBAL/EMPTY.abk"], {})


if __name__ == "__main__":
    unittest.main()
