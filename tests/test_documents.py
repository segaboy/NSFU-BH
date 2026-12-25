# SPDX-License-Identifier: Apache-2.0
"""What the documents link to has to be there, for a reader on GitHub and in a package."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
README = ROOT/"README.md"
LINK = re.compile(r"(!?)\[([^\]]*)\]\(([^)\s]+)\)")


def headings(path):
    """The anchors that GitHub makes of the headings of a document."""
    names = re.findall(r"^#+ (.+)$", path.read_text("utf-8"), re.M)
    return {re.sub(r"[^\w\- ]", "", name.lower()).replace(" ", "-") for name in names}


class Links(unittest.TestCase):
    def test_every_target_exists(self):
        documents = [README, *sorted((ROOT/"docs").glob("*.md"))]
        self.assertGreater(len(documents), 30)
        for path in documents:
            for _, words, target in LINK.findall(path.read_text("utf-8")):
                if target.startswith(("http://", "https://")):
                    continue
                name, _, anchor = target.partition("#")
                file = (path.parent/name).resolve() if name else path
                with self.subTest(document=path.name, link=words, target=target):
                    self.assertTrue(file.exists())
                    if anchor:
                        self.assertIn(anchor, headings(file))


class Pictures(unittest.TestCase):
    def test_the_readme_shows_every_picture(self):
        shown = {target: words for mark, words, target in LINK.findall(README.read_text("utf-8")) if mark}
        folder = {f"docs/images/{path.name}": path for path in (ROOT/"docs"/"images").iterdir()}
        self.assertEqual(set(shown), set(folder))
        rules = set((ROOT/".gitignore").read_text("utf-8").splitlines())
        for name, path in folder.items():
            with self.subTest(name):
                self.assertTrue(shown[name], "words for readers who cannot see it")
                self.assertIn("!/"+name, rules)
                self.assertLess(path.stat().st_size, 6_000_000)


if __name__ == "__main__":
    unittest.main()
