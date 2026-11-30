import json
import re
import unittest

from pipeline.build import lenses
from pipeline.core.paths import INTERIM, WEB_DATA

PROCESS_WORDS = r"\b(plan|planned|budget|stage)\b"

LENSES = WEB_DATA / "lenses.json"
WORLD = WEB_DATA / "world.json"
IDS = ["forest", "farmland", "developed", "density", "income", "home", "poverty", "age", "foreign_born", "bachelors",
       "sewerage", "commute", "homeownership", "unemployment", "faith", "faith_tradition", "amenities", "disasters",
       "veterans"]


class RecipeTest(unittest.TestCase):
    def test_denomination_classes(self):
        c = lenses.classify_denomination
        self.assertEqual(c("Kościół Prawosławny"), "orthodox")
        self.assertEqual(c("Kościół Ewangelicko-Augsburski"), "lutheran")
        self.assertEqual(c("Kościół katolicki - obrządek bizantyjsko-ukraiński (Kościół greckokatolicki)"), "greek_catholic")
        self.assertEqual(c("Świadkowie Jehowy"), "jehovah")
        self.assertEqual(c("Kościół Zielonoświątkowy"), "other_christian")
        self.assertEqual(c("chrześcijaństwo (ogólna deklaracja wyznaniowa)"), "other_christian")
        self.assertEqual(c("Muzułmański Związek Religijny"), "other")
        self.assertEqual(c("Rodzimy Kościół Polski"), "other")
        self.assertEqual(c("Buddyjska Wspólnota Zen Kannon"), "other")

    def test_tradition_needs_one_percent_of_residents(self):
        rec = {"population": 1000, "answered": 900, "denominations": {"Kościół Prawosławny": 9, "Świadkowie Jehowy": 5}}
        self.assertEqual(lenses.gmina_tradition(rec), "none")
        rec["denominations"]["Kościół Prawosławny"] = 10
        self.assertEqual(lenses.gmina_tradition(rec), "orthodox")
        self.assertIsNone(lenses.gmina_tradition({"population": 1000, "answered": 0, "denominations": {}}))
        self.assertIsNone(lenses.gmina_tradition(None))

    def test_adherents_add_up_by_category(self):
        rec = {"denominations": {"Kościół Zielonoświątkowy": 4, "Kościół Chrześcijan Baptystów": 3, "Kościół Prawosławny": 2}}
        self.assertEqual(lenses.adherents_by_category(rec), {"other_christian": 7, "orthodox": 2})

    def test_index_6_drops_ambiguous_codes(self):
        out = lenses.index_6({"0101011": 1, "0101012": 2, "0102011": 3})
        self.assertEqual(out, {"010201": 3})

    def test_amenities_is_100_plus_10_z_over_both_sexes(self):
        le = {"a": {"men": 70.0, "women": 80.0}, "b": {"men": 74.0, "women": 84.0}, "c": {"men": 72.0, "women": 82.0}}
        idx, stats = lenses.amenities_by_podregion(le)
        self.assertAlmostEqual(idx["c"], 100.0)
        self.assertGreater(idx["b"], 100)
        self.assertLess(idx["a"], 100)
        self.assertAlmostEqual(idx["b"] - 100, 100 - idx["a"])
        self.assertEqual(stats["men"][0], 72.0)

    def test_spread_is_population_weighted_and_skips_nulls(self):
        out = lenses.spread([[(0, 1.0), (1, 3.0)], [(1, 5.0)], [], [(2, 7.0)]], [10.0, 20.0, None], 1)
        self.assertEqual(out, [17.5, 20.0, None, None])

    def test_per_1000_keeps_a_real_zero_and_nulls_missing(self):
        self.assertEqual(lenses.per_1000(0, 5000), 0.0)
        self.assertIsNone(lenses.per_1000(None, 5000))
        self.assertIsNone(lenses.per_1000(3, 0))


class SewerageWiringTest(unittest.TestCase):
    GEOIDS = ["0201011", "0201012", "0202011", "0203011"]

    def test_absent_everywhere_stays_null(self):
        nsp = {"gminas": {"0201011": {"population": 5, "foreign_born": 1}}}
        self.assertEqual(lenses.sewerage_column(self.GEOIDS, {"pl_nsp": nsp}), (None, None, [None] * 4))
        self.assertEqual(lenses.sewerage_column(self.GEOIDS, {}), (None, None, [None] * 4))

    def test_share_fills_the_column_capped_at_one_and_null_above_1_05(self):
        nsp = {"gminas": {
            "0201011": {"sewerage": 0.9778, "sewerage_year": 2024},
            "0201012": {"sewerage": 1.02, "sewerage_year": 2024},
            "0202011": {"sewerage": 1.2, "sewerage_year": 2024},
            "0203011": {"sewerage": None},
        }}
        self.assertEqual(lenses.sewerage_column(self.GEOIDS, {"pl_nsp": nsp}),
                         ("pl_nsp", 2024, [0.9778, 1.0, None, None]))

    def test_six_digit_join_is_used_when_the_code_differs(self):
        nsp = {"gminas": {"020101": {"sewerage": 0.5, "sewerage_year": 2024}}}
        self.assertEqual(lenses.sewerage_column(self.GEOIDS, {"pl_nsp": nsp})[2], [0.5, 0.5, None, None])


@unittest.skipUnless(LENSES.exists() and WORLD.exists(), "web/data/lenses.json not built")
class BuiltLensesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(LENSES.read_text())
        cls.world = json.loads(WORLD.read_text())
        cls.by_id = {l["id"]: l for l in cls.doc["lenses"]}

    def test_nineteen_ids_with_land_lenses_first(self):
        deferred = {d["id"] for d in self.doc.get("deferred", [])}
        self.assertEqual(sorted(set(self.by_id) | deferred), sorted(IDS))
        self.assertFalse(set(self.by_id) & deferred)
        self.assertEqual([l["id"] for l in self.doc["lenses"][:3]], ["forest", "farmland", "developed"])
        self.assertNotIn("sewerage", deferred)
        self.assertIn("sewerage", self.by_id)

    def test_every_lens_has_source_year_level_note(self):
        for lens in self.doc["lenses"]:
            for key in ("source", "year", "level", "note", "description"):
                self.assertTrue(lens.get(key), f"{lens['id']}: {key}")
            self.assertIn(lens["level"], ("gmina", "powiat", "podregion", "hex"))
        for d in self.doc.get("deferred", []):
            self.assertTrue(d.get("reason"))

    def test_powiat_lenses_say_so(self):
        for lid in ("home", "poverty", "unemployment", "veterans"):
            self.assertEqual(self.by_id[lid]["level"], "powiat")
        self.assertEqual(self.by_id["amenities"]["level"], "podregion")

    def test_amenities_is_named_for_what_it_measures_and_texts_have_no_jargon(self):
        self.assertEqual((self.by_id["amenities"]["name"], self.by_id["amenities"]["name_pl"]), ("Life expectancy", "Długość życia"))
        for lens in self.doc["lenses"]:
            for key in ("note", "description", "note_pl", "description_pl"):
                t = lens.get(key) or ""
                self.assertNotRegex(t, r"(?i)meaning changed|\bwas (minutes|a share|a count)|county|\bnull\b", f"{lens['id']}.{key}")

    def test_values_null_on_non_polish_cells(self):
        owner = self.world["owner"]
        for lens in self.doc["lenses"]:
            self.assertEqual(len(lens["values"]), len(owner))
            self.assertFalse([i for i, v in enumerate(lens["values"]) if v is not None and owner[i] < 0], lens["id"])
            self.assertTrue(any(v is not None for v in lens["values"]), lens["id"])

    def test_shape_rules_of_the_contract(self):
        for lens in self.doc["lenses"]:
            vals = [v for v in lens["values"] if v is not None]
            if lens["format"] == "pct":
                self.assertTrue(all(0 <= v <= 1 for v in vals), lens["id"])
            if lens["format"] == "category":
                self.assertEqual(lens["domain"], [0, len(lens["categories"]) - 1])
                self.assertTrue(all(isinstance(v, int) and 0 <= v < len(lens["categories"]) for v in vals))
        self.assertEqual(self.by_id["faith"]["domain"], [0, 100])
        self.assertEqual([c["id"] for c in self.by_id["faith_tradition"]["categories"]],
                         ["orthodox", "lutheran", "greek_catholic", "jehovah", "other_christian", "other", "none"])

    def test_check_has_no_fail(self):
        self.assertEqual([m for lv, m in lenses.check(WEB_DATA) if lv == "FAIL"], [])

    def test_every_listed_pl_text_is_present_and_non_empty(self):
        for g in self.doc["groups"]:
            self.assertTrue(g.get("name_pl"), g["id"])
        for lens in self.doc["lenses"]:
            for key in ("name", "unit", "note", "description"):
                self.assertTrue(str(lens.get(key + "_pl") or "").strip(), f"{lens['id']}: {key}_pl")
            for c in lens.get("categories", []):
                for key in ("name", "description"):
                    self.assertTrue(str(c.get(key + "_pl") or "").strip(), f"{lens['id']}: {c['id']} {key}_pl")
        for d in self.doc.get("deferred", []):
            self.assertTrue(str(d.get("reason_pl") or "").strip(), f"{d['id']}: reason_pl")

    def test_no_planning_or_process_words_in_texts(self):
        pattern = re.compile(PROCESS_WORDS, re.IGNORECASE)
        hits = [s for s in strings(self.doc) if pattern.search(s)]
        self.assertEqual(hits, [])


def strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for v in node.values():
            yield from strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from strings(v)
