import json
import re
import unittest
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "web" / "data"
BAD = re.compile(r"`|\bnull\b|\b[\w-]+\.json\b")
SKIP_KEYS = {"files", "file", "url", "homepage", "id", "source_id"}


def strings(o, path=""):
    if isinstance(o, dict):
        for k, v in o.items():
            if k not in SKIP_KEYS:
                yield from strings(v, f"{path}.{k}")
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from strings(v, f"{path}.{i}")
    elif isinstance(o, str):
        yield path, o


class ReaderTexts(unittest.TestCase):
    def test_no_code_words(self):
        files = sorted(DATA.glob("*.json"))
        if not files:
            self.skipTest("no web/data")
        bad = []
        for f in files:
            for path, s in strings(json.loads(f.read_text(encoding="utf-8"))):
                m = BAD.search(s)
                if m:
                    bad.append(f"{f.name}{re.sub(r'[.]\d+', '.N', path)}: {m.group(0)}")
        self.assertEqual([], sorted(set(bad)), f"{len(bad)} texts with code words")


if __name__ == "__main__":
    unittest.main()
