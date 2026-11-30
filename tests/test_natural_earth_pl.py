import json
import unittest

from pipeline.core.paths import INTERIM

PATH = INTERIM / "natural_earth.json"


@unittest.skipUnless(PATH.exists(), "run: python -m pipeline fetch natural_earth && process natural_earth")
class NeighboursTest(unittest.TestCase):
    def test_european_neighbours_present_and_poland_absent(self):
        names = {c["name"] for c in json.loads(PATH.read_text(encoding="utf-8"))["data"]["countries"]}
        self.assertIn("Lithuania", names)
        self.assertIn("Czechia", names)
        self.assertNotIn("Poland", names)


if __name__ == "__main__":
    unittest.main()
