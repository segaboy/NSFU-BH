# SPDX-License-Identifier: Apache-2.0
"""Some code only runs with the player's own game data, which no test has. At least every name in it has to exist."""
import builtins
import dis
from pathlib import Path
import types
import unittest

SCRIPTS = Path(__file__).resolve().parents[1]/"scripts"


def unknown(code, known):
    """The global names that a piece of code reads and nobody defines."""
    names = {kind: {step.argval for step in dis.get_instructions(code) if step.opname in ops} for kind, ops in
             (("read", ("LOAD_GLOBAL", "LOAD_NAME")), ("own", ("STORE_NAME", "STORE_GLOBAL")))}
    if code.co_name == "<module>":
        known |= names["own"]
    missing = names["read"]-known-names["own"]
    for part in code.co_consts:
        if isinstance(part, types.CodeType):
            missing |= unknown(part, known)
    return missing


def check(text, name="test"):
    return unknown(compile(text, name, "exec"), {*dir(builtins), "__file__", "__annotations__"})


class Names(unittest.TestCase):
    def test_every_script(self):
        scripts = sorted(SCRIPTS.glob("*.py"))
        self.assertGreater(len(scripts), 40)
        for path in scripts:
            with self.subTest(path.name):
                self.assertEqual(check(path.read_text("utf-8"), path.name), set())

    def test_it_finds_a_missing_import(self):
        text = "import json\ndef f(x):\n    return [json.dumps(y)+{} for y in x]\nclass A:\n    b = 1\n    c = b\n"
        self.assertEqual(check(text.format("line.name")), {"line"})
        self.assertEqual(check(text.format("str(A)")), set())


if __name__ == "__main__":
    unittest.main()
