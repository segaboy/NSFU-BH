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


def engine(*pull):
    """A made-up five-speed car that pulls as hard at any engine speed, in m/s² per gear."""
    force = ",".join(str(round(256*x)) for x in pull for _ in range(9))
    return f"""#define NSFU_GEARS 5
#define NSFU_IDLE 1000
#define NSFU_REDLINE 8000
#define NSFU_DRAG_Q20 250
#define NSFU_RPM_SCALE 2100
#define NSFU_NITRO_SCALE 2300
#define NSFU_STEER_Q8 256
static const int drive_spin_q5[]={{12800,8000,5600,4000,3200}};
static const int drive_shift_kmh[]={{70,110,155,210,1024}};
static const int drive_nitro_q8[]={{800,700,600,500,400}};
static const int drive_force_q8[]={{{force}}};
"""


def body(*car):
    return "\n".join(chassis.defines(chassis.constants(*car)))+"\n"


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

    def exercise_all(self, headers):
        """Drive every car and report each one that fails."""
        results = {}
        with ThreadPoolExecutor(4) as pool:
            jobs = {name: pool.submit(self.exercise, header) for name, header in headers.items()}
        for name, job in jobs.items():
            with self.subTest(car=name):
                results[name] = job.result()
        return results

    def test_other_chassis(self):
        results = self.exercise_all({name: body(*car) for name, car in CARS.items()})
        # Tyres, driveline and brakes each reach the road.
        by_grip = sorted(CARS, key=lambda name: CARS[name][2]+CARS[name][3])
        self.assertEqual(max(results, key=lambda name: results[name]["corner"]), by_grip[-1])
        self.assertEqual(min(results, key=lambda name: results[name]["corner"]), by_grip[0])
        self.assertLess(results["front drive"]["power"]*3, results["heavy"]["power"]*2)
        for name, car in CARS.items():
            self.assertAlmostEqual(results[name]["brake"]/256, car[6]+.8, delta=.4)

    def test_strong_engines(self):
        """Full power must not take the steering away, whichever axle it drives."""
        cars = {**CARS, "tuned front drive": (1.05, 1.5, 11.2, 7.6, 1.6, 0, 15)}
        self.exercise_all({name: engine(11.5, 10, 8.5, 7, 6)+body(*car) for name, car in cars.items()})

    @unittest.skipUnless(os.environ.get("NSFU_TEST_DATA"), "requires private game data")
    def test_every_private_car(self):
        data = Path(os.environ["NSFU_TEST_DATA"])
        cars = convert.unpack((data/"Global"/"GLOBALB.BUN").read_bytes())
        results = self.exercise_all({
            (car, tune): powertrain.compile_record(powertrain.find_record(cars, car), tune)[0]
            for car in convert.CARS for tune in range(4)})
        for choice, result in results.items():
            with self.subTest(car=choice):
                self.assertGreater(result["corner"], 12*256)


if __name__ == "__main__":
    unittest.main()
