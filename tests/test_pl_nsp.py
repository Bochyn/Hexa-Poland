import json
import unittest

from pipeline.core.paths import INTERIM
from pipeline.sources.pl_nsp import gmina_values, sewerage_share, unit_to_gmina

FILE = INTERIM / "pl_nsp.json"


def row(uid, val):
    return {"id": uid, "name": "x", "values": [{"year": "2021", "val": val, "attrId": 1}]}


class SewerageShareTest(unittest.TestCase):
    def test_share_cap_and_nulls(self):
        self.assertEqual(sewerage_share(500, 1000), 0.5)
        self.assertEqual(sewerage_share(1030, 1000), 1.0)
        self.assertIsNone(sewerage_share(2000, 1000))
        self.assertIsNone(sewerage_share(None, 1000))
        self.assertIsNone(sewerage_share(5, 0))
        self.assertEqual(sewerage_share(0, 1000), 0.0)


class MappingTest(unittest.TestCase):
    def test_unit_id_gives_teryt(self):
        self.assertEqual(unit_to_gmina("011212001011"), "1201011")
        self.assertEqual(unit_to_gmina("011212001032"), "1201032")
        self.assertEqual(unit_to_gmina("011212061011"), "1261011")
        self.assertEqual(unit_to_gmina("023216604062"), "3204062")
        self.assertEqual(unit_to_gmina("071412865011"), "1465011")

    def test_parts_of_urban_rural_gmina_sum_to_type_3(self):
        got = gmina_values([row("011212001024", 10), row("011212001025", 5), row("011212001011", 7)])
        self.assertEqual(got, {"1201023": 15, "1201011": 7})

    def test_listed_total_is_not_added_to_its_parts(self):
        got = gmina_values([row("011212001023", 15), row("011212001024", 10), row("011212001025", 5)])
        self.assertEqual(got, {"1201023": 15})

    def test_missing_part_makes_the_gmina_null_not_a_partial_sum(self):
        got = gmina_values([row("011212001024", 10), row("011212001025", None)])
        self.assertEqual(got, {"1201023": None})

    def test_ids_outside_gmina_shape_are_dropped(self):
        self.assertIsNone(unit_to_gmina("0112"))
        self.assertIsNone(unit_to_gmina("011212001016"))


@unittest.skipUnless(FILE.exists(), "run: pipeline fetch pl_nsp && pipeline process pl_nsp")
class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(FILE.read_text())["data"]
        cls.g = cls.d["gminas"]

    def count(self, field):
        return sum(1 for x in self.g.values() if x.get(field) is not None)

    def test_every_obtained_measure_covers_the_gminas(self):
        deferred = {x["lens"] for x in self.d["deferred"]}
        for field in ("foreign_born", "higher_education", "dwellings_natural", "dwellings_total"):
            if field not in deferred:
                self.assertGreaterEqual(self.count(field), 2470, field)
        if "sewerage" not in deferred:
            self.assertGreaterEqual(self.count("sewerage"), 2300)

    def test_warszawa_higher_education_share(self):
        w = self.g["1465011"]
        self.assertTrue(0.35 <= w["higher_education"] / w["higher_education_base"] <= 0.6)

    def test_national_foreign_born_share(self):
        n = sum(x["foreign_born"] for x in self.g.values() if x["foreign_born"] is not None)
        p = sum(x["population"] for x in self.g.values() if x["foreign_born"] is not None)
        self.assertTrue(0.01 <= n / p <= 0.05)

    def test_unobtained_lenses_are_listed_with_reasons(self):
        for x in self.d["deferred"]:
            self.assertTrue(x["lens"] and x["reason"])
