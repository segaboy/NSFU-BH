# SPDX-License-Identifier: Apache-2.0
"""Check cornering, slides and sprung motion independently of the renderer."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import chassis
import convert
import powertrain

# Made-up cars: metres from the centre of mass to the axles, m/s² of grip on
# each, yaw inertia in m², share of the drive at the rear and m/s² of brakes.
CARS = {
    "front drive": (1.0, 1.55, 9.0, 5.4, 1.7, 0, 11.5),
    "four wheel drive": (1.1, 1.5, 9.6, 7.0, 2.2, .5, 13.5),
    "even weight": (1.2, 1.2, 8.0, 8.4, 1.9, 1, 11.5),
    "heavy": (1.2, 1.4, 7.5, 6.4, 2.6, 1, 10.5),
    "tuned": (1.1, 1.35, 10.6, 8.6, 1.5, .7, 17.5),
    "short": (.95, 1.05, 7.4, 6.8, 1.3, 1, 11),
    "slow to turn": (1.35, 1.6, 8.3, 7.0, 3.4, 1, 11),
}


class Handling(unittest.TestCase):
    def exercise(self, header=""):
        bindir = os.environ.get("BOOTHUSH_ARM_LLVM_BIN")
        cc = shutil.which("clang", path=bindir) or shutil.which("cc")
        if not cc:
            self.skipTest("requires a C compiler")
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            exe = home / "handling.exe"
            (home / "car.h").write_text(header, encoding="ascii")
            subprocess.run([cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-include", "car.h",
                            "-I", ROOT / "src", "-DNSFU_PACK", ROOT / "tests/handling.c", "-o", exe],
                           cwd=home, check=True, timeout=30)
            run = subprocess.run([exe], cwd=home, capture_output=True, text=True, timeout=10)
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    def test_synthetic(self):
        result = self.exercise()
        self.assertAlmostEqual(result["brake"]/256, 12.7, delta=.5)
        self.assertAlmostEqual(result["corner"]/256, 16.4, delta=.5)

    def test_other_chassis(self):
        results = {}
        for name, car in CARS.items():
            with self.subTest(car=name):
                results[name] = self.exercise("\n".join(chassis.defines(chassis.constants(*car)))+"\n")
        # Tyres, driveline and brakes each reach the road.
        by_grip = sorted(CARS, key=lambda name: CARS[name][2]+CARS[name][3])
        self.assertEqual(max(results, key=lambda name: results[name]["corner"]), by_grip[-1])
        self.assertEqual(min(results, key=lambda name: results[name]["corner"]), by_grip[0])
        self.assertLess(results["front drive"]["power"]*3, results["heavy"]["power"]*2)
        for name, car in CARS.items():
            self.assertAlmostEqual(results[name]["brake"]/256, car[6]+.8, delta=.4)

    @unittest.skipUnless(os.environ.get("NSFU_TEST_DATA"), "requires private game data")
    def test_every_private_car(self):
        data = Path(os.environ["NSFU_TEST_DATA"])
        engine = convert.unpack((data/"Global"/"GLOBALB.BUN").read_bytes())
        choices = [(car, tune) for car in convert.CARS for tune in range(4)]
        def check(choice):
            return self.exercise(powertrain.compile_record(powertrain.find_record(engine, choice[0]), choice[1])[0])
        with ThreadPoolExecutor(4) as pool:
            for choice, result in zip(choices, pool.map(check, choices), strict=True):
                with self.subTest(car=choice[0], tune=choice[1]):
                    self.assertGreater(result["corner"], 12*256)


if __name__ == "__main__":
    unittest.main()
