import json
import re
import unittest

from pipeline.build import counties
from pipeline.core.paths import INTERIM, WEB_DATA

PROCESS_WORDS = r"\b(plan|planned|budget|stage|null)\b"

COUNTIES = WEB_DATA / "counties.json"
WORLD = WEB_DATA / "world.json"
LUDNOSC = INTERIM / "pl_gus_ludnosc.json"


@unittest.skipUnless(COUNTIES.exists() and WORLD.exists() and LUDNOSC.exists(), "web/data/counties.json not built")
class BuiltCountiesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        doc = json.loads(COUNTIES.read_text())
        cls.doc = doc
        cls.cols = doc["columns"]
        cls.rows = [dict(zip(cls.cols, r)) for r in doc["rows"]]
        cls.by_geoid = {r["geoid"]: r for r in cls.rows}
        cls.world = json.loads(WORLD.read_text())
        cls.national = json.loads(LUDNOSC.read_text())["data"]["national"]["population"]

    def test_2479_unique_rows_in_world_order(self):
        self.assertEqual(len(self.rows), 2479)
        self.assertEqual(len(self.by_geoid), 2479)
        self.assertEqual([r["geoid"] for r in self.rows], [c["geoid"] for c in self.world["counties"]])

    def test_population_adds_up_to_the_national_total(self):
        self.assertEqual(sum(r["population"] for r in self.rows), self.national)

    def test_columns_match_the_contract(self):
        self.assertEqual(self.cols, counties.COLUMNS)
        self.assertEqual([f["key"] for f in self.doc["fields"]], self.cols)
        for f in self.doc["fields"]:
            for key in ("source", "year", "level", "estimated", "description", "label", "format", "unit", "higher_is"):
                self.assertIn(key, f, f["key"])
            self.assertIn(f["level"], ("gmina", "powiat", "podregion", "hex", "wojewodztwo"))

    def test_city_is_the_four_digit_powiat_and_sewerage_is_a_share(self):
        for r in self.rows:
            self.assertEqual(r["city"], r["powiat"])
            self.assertEqual(len(r["powiat"]), 4)
            self.assertTrue(r["geoid"].startswith(r["powiat"]))
        self.assertTrue(all(0 <= r["sewerage"] <= 1 for r in self.rows if r["sewerage"] is not None))
        self.assertTrue(any(r["sewerage"] is not None for r in self.rows))

    def test_warszawa_is_dense(self):
        warsaw = self.by_geoid["1465011"]
        self.assertEqual(warsaw["name"], "Warszawa")
        self.assertGreater(warsaw["density"], 3000)

    def test_powiat_columns_are_constant_inside_a_powiat(self):
        seen = {}
        for r in self.rows:
            for k in ("home_value", "poverty", "unemployment", "veterans", "amenities"):
                self.assertEqual(seen.setdefault((r["powiat"], k), r[k]), r[k], (r["powiat"], k))

    def test_shares_are_fractions_and_nothing_is_zero_by_default(self):
        for r in self.rows:
            for k in ("foreign_born", "bachelors", "commute", "homeownership", "unemployment", "forest", "crop", "pasture", "developed", "sewerage"):
                if r[k] is not None:
                    self.assertTrue(0 <= r[k] <= 1, (r["geoid"], k, r[k]))
            if r["income"] is not None:
                self.assertGreater(r["income"], 0)
        self.assertTrue(all(0 <= r["cell"] < 9964 for r in self.rows if r["cell"] is not None))

    def test_farm_size_is_the_powiat_average_in_hectares(self):
        self.assertIn("farm_size", self.cols)
        f = next(f for f in self.doc["fields"] if f["key"] == "farm_size")
        self.assertEqual((f["level"], f["year"], f["estimated"], f["source"]), ("powiat", 2020, False, "pl_gospodarstwa"))
        self.assertEqual(f["unit"], "ha")
        by_powiat = {}
        for r in self.rows:
            self.assertIsNotNone(r["farm_size"], r["geoid"])
            self.assertTrue(1 <= r["farm_size"] <= 100, (r["geoid"], r["farm_size"]))
            self.assertEqual(by_powiat.setdefault(r["powiat"], r["farm_size"]), r["farm_size"])
        self.assertEqual(len(by_powiat), 380)

    def test_every_listed_pl_text_is_present_and_non_empty(self):
        for f in self.doc["fields"]:
            for key in ("label", "description"):
                self.assertTrue(str(f.get(key + "_pl") or "").strip(), f"{f['key']}: {key}_pl")
            if f.get("unit"):
                self.assertTrue(str(f.get("unit_pl") or "").strip(), f"{f['key']}: unit_pl")

    def test_no_planning_process_or_null_words_in_texts(self):
        pattern = re.compile(PROCESS_WORDS, re.IGNORECASE)
        hits = [f["key"] for f in self.doc["fields"] for k, v in f.items() if isinstance(v, str) and pattern.search(v)]
        self.assertEqual(hits, [])

    def test_check_has_no_fail(self):
        self.assertEqual([m for lv, m in counties.check(WEB_DATA) if lv == "FAIL"], [])
