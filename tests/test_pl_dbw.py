import json
import unittest

from pipeline.core.paths import INTERIM
from pipeline.sources.pl_dbw import PlDbw, cause_group, nsp_candidates, nts_unit, podregion_of

DBW_FILE = INTERIM / "pl_dbw.json"


class ParseTest(unittest.TestCase):
    def test_symbol_gives_teryt(self):
        self.assertEqual(nts_unit("10011212001011"), ("gmina", "1201011"))
        self.assertEqual(nts_unit("10011212001000"), ("powiat", "1201"))
        self.assertEqual(nts_unit("10071412865000"), ("powiat", "1465"))
        self.assertEqual(nts_unit("10011212161000"), ("powiat", "1261"))

    def test_symbol_levels(self):
        self.assertEqual(nts_unit("10000000000000"), ("polska", None))
        self.assertEqual(nts_unit("10011210000000"), ("region", "10011210000000"))
        self.assertEqual(nts_unit("10071400000000"), ("wojewodztwo", "14"))
        self.assertEqual(nts_unit("10070000000000"), ("macroregion", "10070000000000"))
        self.assertEqual(nts_unit("10011212100000"), ("podregion", "10011212100000"))

    def test_gmina_parts_are_not_gminas(self):
        self.assertIsNone(nts_unit("10011212161029"))
        self.assertIsNone(nts_unit("10011212161999"))

    def test_powiat_belongs_to_the_podregion_with_the_same_first_nine_digits(self):
        self.assertEqual(podregion_of("10011212001000"), "10011212000000")
        self.assertEqual(podregion_of("10071412865000"), "10071412800000")

    def test_nsp_candidates_match_topic_not_noise(self):
        rows = [
            {"id-zmienna": 1006, "nazwa-zmienna": "Ludność korzystająca z sieci kanalizacyjnej", "id-przekroj": 7, "nazwa-przekroj": "Polska, województwa, powiaty, gminy"},
            {"id-zmienna": 1, "nazwa-zmienna": "Pracujący - BAEL", "id-przekroj": 8, "nazwa-przekroj": "Polska; Poziom wykształcenia"},
            {"id-zmienna": 2, "nazwa-zmienna": "Ludność według poziomu wykształcenia", "id-przekroj": 9, "nazwa-przekroj": "Polska, województwa, powiaty"},
        ]
        got = {(c["variable"], c["level"], c["topic"]) for c in nsp_candidates(rows)}
        self.assertEqual(got, {(1006, "gmina", "sewerage"), (2, "powiat", "education")})

    def test_causes(self):
        self.assertEqual(cause_group("I21.0"), "circulatory")
        self.assertEqual(cause_group("I99"), "circulatory")
        self.assertEqual(cause_group("C34.1"), "neoplasms")
        self.assertEqual(cause_group("D48.9"), "neoplasms")
        self.assertEqual(cause_group("D40.0"), "neoplasms")
        self.assertIsNone(cause_group("D50.0"))
        self.assertIsNone(cause_group("J18.9"))
        self.assertEqual(cause_group("OG119336"), "total")
        self.assertIsNone(cause_group("PP288608"))


class DeathsAggregationTest(unittest.TestCase):
    def test_sums_icd_codes_by_group_for_total_sex_and_place_only(self):
        total = {"id-wymiar": 1, "symbol": "0", "nazwa-pozycja": "Ogółem"}
        men = {"id-wymiar": 1, "symbol": "1", "nazwa-pozycja": "Mężczyźni"}

        def cause(sym):
            return {"id-wymiar": 450, "symbol": sym, "nazwa-pozycja": sym}

        class Db:
            def scan(self, variable, section, year):
                t = "10071412865000"
                yield t, [total, cause("OG119336")], 100, 93
                yield t, [total, cause("I21.0")], 30, 93
                yield t, [total, cause("I25.1")], 10, 93
                yield t, [total, cause("C34.1")], 20, 93
                yield t, [total, cause("J18.9")], 5, 93
                yield t, [men, cause("I21.0")], 99, 93
                yield "10071412800000", [total, cause("I21.0")], 1, 93

        out = PlDbw._deaths(Db(), 551, "powiat")
        self.assertEqual(out, {"1465": {"total": 100, "circulatory": 40, "neoplasms": 20}})


@unittest.skipUnless(DBW_FILE.exists(), "run: pipeline fetch pl_dbw && pipeline process pl_dbw")
class DbwDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(DBW_FILE.read_text())["data"]
        cls.by_name = {p["name"]: p for p in cls.d["podregions"]}

    def test_73_podregions_cover_380_powiats_once(self):
        self.assertEqual(len(self.d["podregions"]), 73)
        powiats = [x for p in self.d["podregions"] for x in p["powiats"]]
        self.assertEqual(len(powiats), 380)
        self.assertEqual(len(set(powiats)), 380)

    def test_warszawa_gdp_2024(self):
        code = self.by_name["PODREGION M. ST. WARSZAWA"]["code"]
        self.assertEqual(self.d["gdp"]["year"], 2024)
        self.assertEqual(self.d["gdp"]["podregion"][code]["gdp_mln_pln"], 538008)
        self.assertEqual(self.by_name["PODREGION M. ST. WARSZAWA"]["powiats"], ["1465"])

    def test_warszawa_price_per_m2(self):
        self.assertEqual(self.d["price_m2"]["powiat"]["1465"]["all"], 15449)

    def test_price_has_380_powiats(self):
        self.assertEqual(len(self.d["price_m2"]["powiat"]), 380)

    def test_gva_groups_sum_to_total(self):
        code = self.by_name["PODREGION M. ST. WARSZAWA"]["code"]
        g = self.d["gva"]["podregion"][code]
        parts = [g[k] for k in ("agriculture", "industry", "construction", "trade_transport_ict", "finance_prof", "other_services")]
        self.assertAlmostEqual(sum(parts), g["total"], delta=3)

    @unittest.skipIf(DBW_FILE.exists() and not json.loads(DBW_FILE.read_text())["data"]["deaths"]["powiat"], "powiat deaths are opt-in (PL_DBW_POWIAT_DEATHS=1)")
    def test_deaths_shares_are_plausible(self):
        w = self.d["deaths"]["powiat"]["1465"]
        self.assertGreater(w["total"], 10000)
        self.assertTrue(0.25 < w["circulatory"] / w["total"] < 0.55)
        self.assertTrue(0.15 < w["neoplasms"] / w["total"] < 0.35)

    def test_missing_is_null_never_zero(self):
        for table in (self.d["price_m2"]["powiat"], self.d["median_age"]["gmina"]):
            for key, row in table.items():
                for k, v in row.items():
                    self.assertTrue(v is None or v > 0, (key, k, v))

    def test_median_age_covers_gminas(self):
        self.assertGreater(len(self.d["median_age"]["gmina"]), 2400)
        self.assertEqual(len(self.d["median_age"]["gmina"]["1465011"]), 3)

    def test_nsp_candidates_have_ids_and_levels(self):
        for c in self.d["nsp_candidates"]:
            self.assertTrue({"variable", "name", "section", "section_name", "level"} <= c.keys())
