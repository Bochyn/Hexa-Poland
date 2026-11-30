import json
import unittest

from pipeline.core.paths import INTERIM
from pipeline.sources.pot_frekwencja import confirm

PATH = INTERIM / "pot_frekwencja.json"


class ConfirmTest(unittest.TestCase):
    def test_kerned_digits_are_squashed_and_the_last_column_must_match(self):
        self.assertTrue(confirm("ZAMEK   1 602 206    2 224 865    2   696 733  ", 2696733))
        self.assertTrue(confirm("3.   Zamek Królewski w Warszawie       1 9 50   421  ", 1950421))
        self.assertFalse(confirm("ZAMEK   1 602 206    2 224 865    2   696 733  ", 2696734))
        self.assertFalse(confirm("no digits here", 5))

    def test_the_value_must_start_where_a_token_starts(self):
        self.assertFalse(confirm("X   12 345", 45))


@unittest.skipUnless(PATH.exists(), "pot_frekwencja interim not built")
class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = json.loads(PATH.read_text())["data"]["rows"]

    def test_the_figures_of_the_rule(self):
        want = {"wawel_total": 3182246, "wawel_hill": 2696733, "royal_castle_warsaw": 1950421,
                "wieliczka": 1700052, "malbork": 662025}
        self.assertEqual({k: self.rows[k]["visits"] for k in want}, want)
        self.assertTrue(all(self.rows[k]["page"] > 0 for k in want))
