import json
import unittest

from pipeline.core.paths import INTERIM
from pipeline.sources.pl_nsp_dojazdy import aggregate, gmina_of

FILE = INTERIM / "pl_nsp_dojazdy.json"


class AggregateTest(unittest.TestCase):
    def test_town_and_rural_part_belong_to_the_type_3_gmina(self):
        self.assertEqual(gmina_of("0201044"), "0201043")
        self.assertEqual(gmina_of("0201045"), "0201043")
        self.assertEqual(gmina_of("0201011"), "0201011")

    def test_parts_of_one_gmina_are_internal_not_leaving(self):
        flows = [
            ("0201044", "0201045", 100),
            ("0201044", "0201011", 30),
            ("0201011", "0201045", 20),
            ("0201011", "0201022", 5),
        ]
        out_all = {"0201044": 140, "0201011": 40}
        in_all = {"0201045": 120, "0201011": 30, "0201022": 5}
        r = aggregate(flows, out_all, in_all)
        self.assertEqual(r["gminas"]["0201043"], {"out": 40, "in": 20, "internal": 100})
        self.assertEqual(r["gminas"]["0201011"], {"out": 40, "in": 30, "internal": 0})
        self.assertEqual(r["flows"], [["0201011", "0201022", 5], ["0201011", "0201043", 20], ["0201043", "0201011", 30]])


@unittest.skipUnless(FILE.exists(), "run: pipeline fetch pl_nsp_dojazdy && pipeline process pl_nsp_dojazdy")
class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(FILE.read_text())["data"]

    def test_warszawa_matches_published_totals(self):
        w = self.d["gminas"]["1465011"]
        self.assertEqual((w["out"], w["in"]), (56_045, 390_395))

    def test_totals(self):
        self.assertEqual(self.d["commuters_total"], 5_182_574)
        self.assertEqual(len(self.d["gminas"]), 2477)
        out = sum(g["out"] for g in self.d["gminas"].values())
        inn = sum(g["in"] for g in self.d["gminas"].values())
        self.assertEqual(out, inn)

    def test_flows_are_between_different_gminas(self):
        self.assertTrue(all(a != b and n >= 3 for a, b, n in self.d["flows"]))


if __name__ == "__main__":
    unittest.main()
