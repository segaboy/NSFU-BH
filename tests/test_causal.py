# SPDX-License-Identifier: Apache-2.0
"""How the controlled replay builds the packages that it compares."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import causal


class Packages(unittest.TestCase):
    def arguments(self, name):
        options = SimpleNamespace(boothush=None, data=Path("private"), basic=False, exe=None, v19=True, crew=True)
        with mock.patch.object(causal, "command") as command:
            causal.build(Path("fresh"), name, options)
        return command.call_args.args[0]

    def test_a_held_arm60_needs_no_test_drives(self):
        # The test driver refuses a package whose race program differs from this checkout.
        # Holding the ARM60 changes exactly that program, so no package may ask for drives.
        for name in ("base", "throttle", "gear"):
            args = self.arguments(name)
            self.assertIn("--skip-drives", args)
            self.assertEqual("--hold" in args, name != "base")
        self.assertIn("--v19", args)


if __name__ == "__main__":
    unittest.main()
