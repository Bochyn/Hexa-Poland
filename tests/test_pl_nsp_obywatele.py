import json
import unittest

from pipeline.core.paths import INTERIM
from pipeline.sources import pl_nsp_obywatele as S

FILE = INTERIM / "pl_nsp_obywatele.json"


def row(uid, val):
    return {"id": uid, "name": "x", "values": [{"year": "2021", "val": val, "attrId": 1}]}


class MappingTest(unittest.TestCase):
    def test_unit_id_gives_powiat(self):
        self.assertEqual(S.unit_to_powiat("011212001000"), "1201")
        self.assertEqual(S.unit_to_powiat("071412865000"), "1465")

    def test_ids_outside_powiat_shape_are_dropped(self):
        self.assertIsNone(S.unit_to_powiat("011212001011"))
        self.assertIsNone(S.unit_to_powiat("0112"))
        self.assertIsNone(S.unit_to_powiat("011212000000"))

    def test_values_null_stays_null(self):
        got = S.powiat_values([row("011212001000", 5), row("071412865000", None), row("011212001011", 9)])
        self.assertEqual(got, {"1201": 5, "1465": None})


class TableTest(unittest.TestCase):
    def test_variables_are_unique_and_education_or_origin(self):
        ids = [v for v, _ in S.VARS.values()]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(f.startswith(("edu_", "origin_")) for f in S.VARS))


class OriginTest(unittest.TestCase):
    G = {"1201011": {"population": 100, "foreign_born": 5}, "1201022": {"population": 50, "foreign_born": 1},
         "1202011": {"population": 80, "foreign_born": None}}

    def test_gminas_sum_into_powiat(self):
        got = S.origin_by_powiat({"1201011": 60, "1201022": 30, "1202011": 40}, self.G)
        self.assertEqual(got["1201"], {"origin_total": 150, "origin_since_birth": 90, "origin_abroad": 6})

    def test_missing_gmina_value_nulls_powiat_fields_never_partial(self):
        got = S.origin_by_powiat({"1201011": 60, "1202011": 40}, self.G)
        self.assertEqual(got["1201"]["origin_since_birth"], None)
        self.assertEqual(got["1201"]["origin_total"], 150)
        self.assertIsNone(got["1202"]["origin_abroad"])
        self.assertEqual(got["1202"]["origin_since_birth"], 40)

    def test_origin_var_is_not_an_education_field(self):
        self.assertEqual(S.ORIGIN_VAR, 1734737)


@unittest.skipUnless(FILE.exists(), "run: pipeline fetch pl_nsp_obywatele && pipeline process pl_nsp_obywatele")
class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(FILE.read_text())["data"]

    def test_deferred_or_covers_380_powiats(self):
        deferred = {x["field"] for x in self.d["deferred"]}
        for field in S.VARS:
            n = sum(1 for p in self.d["powiats"].values() if p.get(field) is not None)
            if field not in deferred:
                self.assertGreaterEqual(n, 370, field)

    def test_origin_filled_for_most_powiats(self):
        deferred = {x["field"] for x in self.d["deferred"]}
        if "origin" in deferred:
            self.skipTest("origin deferred")
        n = sum(1 for p in self.d["powiats"].values() if p.get("origin_since_birth") is not None
                and p.get("origin_abroad") is not None and p.get("origin_total") is not None)
        self.assertGreaterEqual(n, 350)
