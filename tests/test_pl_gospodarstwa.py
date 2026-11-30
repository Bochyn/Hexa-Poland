import json
import unittest

from pipeline.core.paths import INTERIM
from pipeline.sources import pl_gospodarstwa as S

FILE = INTERIM / "pl_gospodarstwa.json"


def row(uid, val):
    return {"id": uid, "name": "x", "values": [{"year": "2020", "val": val, "attrId": 1}]}


class ParseTest(unittest.TestCase):
    def test_values_by_powiat_keep_null_and_skip_other_levels(self):
        got = S.farm_size_values([row("011212001000", 3.78), row("011214005000", None), row("011200000000", 9.0)])
        self.assertEqual(got, {"1201": 3.78, "1205": None})

    def test_suppressed_or_nonpositive_values_are_null(self):
        self.assertEqual(S.farm_size_values([row("011212001000", 0)]), {"1201": None})


@unittest.skipUnless(FILE.exists(), "run: pipeline fetch pl_gospodarstwa && pipeline process pl_gospodarstwa")
class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = json.loads(FILE.read_text())["data"]["powiats"]

    def test_380_powiats_with_plausible_hectares(self):
        self.assertEqual(len(self.v), 380)
        self.assertTrue(all(x is not None and 1 <= x <= 100 for x in self.v.values()))

    def test_south_east_is_smaller_than_the_north_west(self):
        def mean(prefixes):
            xs = [x for c, x in self.v.items() if c[:2] in prefixes]
            return sum(xs) / len(xs)
        self.assertLess(mean({"12", "18"}), mean({"32"}))
