import json
import unittest

from pipeline.build import resources
from pipeline.core.paths import INTERIM, WEB_DATA
from pipeline.sources.jrc_ppdb import read_units
from pipeline.sources.pl_midas import centroid, kinds_of
from pipeline.sources.pl_ure_oze import aggregate

RES = WEB_DATA / "resources.json"
WORLD = WEB_DATA / "world.json"


class SourceLogicTest(unittest.TestCase):
    def test_kinds_of_combined_strings(self):
        self.assertEqual(kinds_of("GIPSY I ANHYDRYTY, RUDY MIEDZI, SOLE KAMIENNE"), ["copper", "salt"])
        self.assertEqual(kinds_of("METAN POKŁADÓW WĘGLI (MPW), WĘGLE KAMIENNE"), ["coal"])
        self.assertEqual(kinds_of("METAN POKŁADÓW WĘGLI (MPW)"), [])
        self.assertEqual(kinds_of("GAZY ZIEMNE, ROPY NAFTOWE"), ["oil", "gas"])

    def test_centroid_weights_by_ring_area(self):
        small = [[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]
        big = [[10, 0], [14, 0], [14, 4], [10, 4], [10, 0]]
        x, y = centroid({"type": "MultiPolygon", "coordinates": [[small], [big]]})
        self.assertAlmostEqual(x, (0.5 * 1 + 12 * 16) / 17, places=6)
        self.assertAlmostEqual(y, (0.5 * 1 + 2 * 16) / 17, places=6)

    def test_ure_sums_wind_per_gmina_and_drops_other_codes(self):
        def row(g, mw, code, powiat="p"):
            return {"C": "x", "D": "woj", "E": powiat, "F": g, "G": str(mw), "H": code}
        out = aggregate([row("A – gmina wiejska", 30, "WIL"), row("A – gmina wiejska", 25, "WIL"),
                         row("A – gmina wiejska", 900, "WS"), row("A – gmina wiejska", 40, "PVA")])
        by = {(g["type"], g["gmina"]): g for g in out["gminas"]}
        self.assertEqual(by[("wind", "A – gmina wiejska")]["mw"], 55)
        self.assertEqual(by[("wind", "A – gmina wiejska")]["n"], 2)
        self.assertEqual(by[("solar", "A – gmina wiejska")]["mw"], 40)
        self.assertEqual(out["totals"]["wind"]["installations"], 2)

    def test_jrc_keeps_polish_units_with_coordinates(self):
        rows = [{"country": "Poland", "name_p": "P", "name_g": "G1", "capacity_g": "100.5", "type_g": "Fossil Gas",
                 "status_g": "COMMISSIONED", "lat": "52.1", "lon": "20.1", "year_commissioned": "2001"},
                {"country": "Poland", "name_p": "Q", "name_g": "G2", "capacity_g": "", "type_g": "Fossil Gas",
                 "status_g": "COMMISSIONED", "lat": "52.1", "lon": "20.1"},
                {"country": "Germany", "name_p": "R", "name_g": "G3", "capacity_g": "9", "type_g": "x",
                 "status_g": "COMMISSIONED", "lat": "52", "lon": "13"}]
        self.assertEqual([u["unit"] for u in read_units(rows)], ["G1"])


class BuilderLogicTest(unittest.TestCase):
    def test_site_clustering_and_name(self):
        units = [{"plant": "Kozienice 1", "mw": 1821, "lat": 51.65, "lon": 21.467, "type": "Fossil Hard coal", "year": "1972"},
                 {"plant": "Kozienice 2", "mw": 2195, "lat": 51.65, "lon": 21.467, "type": "Fossil Hard coal", "year": "1990"},
                 {"plant": "Rybnik", "mw": 1790, "lat": 50.133, "lon": 18.517, "type": "Fossil Hard coal", "year": "1972"}]
        sites = resources.cluster_sites(units)
        self.assertEqual(sorted((s["name"], round(s["mw"])) for s in sites), [("Kozienice", 4016), ("Rybnik", 1790)])

    def test_gmina_match_uses_powiat_and_kind(self):
        gm = [{"geoid": "0201011", "name": "Bolesławiec", "powiat": "powiat bolesławiecki", "woj": "dolnośląskie", "type": "urban"},
              {"geoid": "0201022", "name": "Bolesławiec", "powiat": "powiat bolesławiecki", "woj": "dolnośląskie", "type": "rural"},
              {"geoid": "0201043", "name": "Nowogrodziec", "powiat": "powiat bolesławiecki", "woj": "dolnośląskie", "type": "urban_rural"}]
        idx = resources.GminaIndex(gm)
        self.assertEqual(idx.find("dolnośląskie", "bolesławiecki", "Bolesławiec – gmina wiejska"), "0201022")
        self.assertEqual(idx.find("dolnośląskie", "bolesławiecki", "Bolesławiec – gmina miejska"), "0201011")
        self.assertEqual(idx.find("dolnośląskie", "bolesławiecki", "Nowogrodziec – obszar wiejski"), "0201043")
        self.assertEqual(idx.find("dolnośląskie", "bolesławiecki", "Nowogrodziec – miasto"), "0201043")
        self.assertIsNone(idx.find("dolnośląskie", "bolesławiecki", "Nigdzie – gmina wiejska"))

    def test_output_attaches_by_deposit_name_and_leaves_the_rest_null(self):
        bilans = {"coal": {"unit": "t", "year": 2025,
                           "deposits": [{"name": "Pniwek", "output": 3730000.0}, {"name": "Chem II", "output": None}]},
                  "gas": {"skipped": "rows not read reliably"}}
        items = [{"type": "coal", "name": "Pniówek"}, {"type": "coal", "name": "Chem II"}, {"type": "coal", "name": "Nowe"},
                 {"type": "gas", "name": "Pniówek"}, {"type": "wind", "name": "Pniówek"}]
        resources.attach_output(items, bilans)
        self.assertEqual([it.get("output") for it in items], [3730000.0, None, None, None, None])
        self.assertEqual((items[0]["output_unit"], items[0]["output_year"]), ("t", 2025))
        self.assertEqual((items[1]["output_unit"], items[1]["output_year"]), (None, None))
        self.assertNotIn("output", items[4])

    def test_output_is_null_when_the_bilans_file_is_not_available(self):
        items = [{"type": "coal", "name": "Bogdanka"}]
        not_read = resources.attach_output(items, {})
        self.assertEqual((items[0]["output"], items[0]["output_unit"], items[0]["output_year"]), (None, None, None))
        self.assertIn("coal", not_read)

    def test_threshold_sums_the_parts_of_one_gmina(self):
        parts = [("0201043", 30.0), ("0201043", 25.0), ("0201011", 49.0)]
        self.assertEqual(resources.over_threshold(parts, 50), {"0201043": 55.0})


@unittest.skipUnless(RES.exists() and WORLD.exists(), "run: pipeline build resources")
class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = json.loads(RES.read_text())
        cls.world = json.loads(WORLD.read_text())

    def find(self, type_id, text, state=None):
        return [it for it in self.res["items"] if it["type"] == type_id and text in it["name"]
                and (state is None or it["state"] == state)]

    def test_generated_names_have_a_polish_name(self):
        farms = [it for it in self.res["items"] if it["type"] in ("wind", "solar")]
        self.assertTrue(farms)
        for it in farms:
            self.assertRegex(it["name_pl"], r"^Farmy (wiatrowe|fotowoltaiczne), gmina ")
            self.assertTrue(it["name"].endswith(it["name_pl"].split("gmina ", 1)[1]))
        self.assertFalse([it for it in self.res["items"] if it["type"] not in ("wind", "solar") and "name_pl" in it])

    def test_polish_texts_present(self):
        for t in self.res["types"]:
            for key in ("name", "unit", "description"):
                self.assertTrue(t[key + "_pl"].strip(), f"{t['id']} {key}_pl")
        self.assertTrue(all(it["detail_pl"].strip() for it in self.res["items"]))
        self.assertTrue(self.res["summary"]["note_pl"].strip())

    def test_belchatow_lignite_area_and_power_plant(self):
        self.assertTrue(self.find("lignite", "Bełchatów", "LD"))
        plant = self.find("coal_plant", "Bełchatów", "LD")
        self.assertTrue(plant)
        self.assertGreater(plant[0]["value"], 5000)

    def test_kghm_copper_in_lower_silesia(self):
        self.assertGreaterEqual(len(self.find("copper", "", "DS")), 3)

    def test_bogdanka_coal_in_lublin(self):
        self.assertTrue(self.find("coal", "Bogdanka", "LU"))

    def test_summary_national_has_every_type(self):
        ids = {t["id"] for t in self.res["types"]}
        self.assertEqual(ids, set(resources.TYPE_IDS))
        self.assertEqual(set(self.res["summary"]["national"]), ids)
        for t in ids:
            self.assertGreater(self.res["summary"]["national"][t]["count"], 0, t)

    def test_every_cell_is_polish_land(self):
        owner, county = self.world["owner"], self.world["county"]
        for it in self.res["items"]:
            self.assertGreaterEqual(owner[it["cell"]], 0, it)
            self.assertGreaterEqual(county[it["cell"]], 0, it)
            self.assertEqual(self.world["states"][owner[it["cell"]]]["abbr"], it["state"], it)

    def test_thresholds(self):
        for it in self.res["items"]:
            if it["type"] in ("wind", "solar"):
                self.assertGreaterEqual(it["value"], 50, it)
            elif it["type"] in ("coal_plant", "gas_plant"):
                self.assertGreaterEqual(it["value"], 200, it)
            elif it["type"] == "pumped_storage":
                self.assertGreaterEqual(it["value"], 100, it)
            elif it["type"] == "hydro":
                self.assertGreaterEqual(it["value"], 20, it)

    def test_mining_output_has_unit_and_year_and_comes_from_the_bilans(self):
        from pipeline.core.store import load_interim
        from pipeline.sources.pl_bilans import norm
        try:
            bil = load_interim("pl_bilans")["minerals"]
        except (OSError, KeyError, ValueError):
            self.skipTest("pl_bilans not processed")
        pdf = {m: {x["output"] for x in v.get("deposits", []) if x["output"] is not None} for m, v in bil.items()}
        n = 0
        for it in self.res["items"]:
            if it["type"] not in resources.MINING:
                self.assertNotIn("output", it)
                continue
            trio = (it["output"], it["output_unit"], it["output_year"])
            self.assertTrue(all(v is None for v in trio) or all(v is not None for v in trio), it["name"])
            if it["output"] is not None:
                n += 1
                self.assertEqual(it["output_year"], 2025)
                self.assertIn(it["output_unit"], ("t", "thousand m3"))
                self.assertIn(it["output"], pdf[it["type"]], it["name"])
        self.assertGreater(n, 20)

    def test_bogdanka_output_matches_the_bilans(self):
        bog = [it for it in self.find("coal", "Bogdanka", "LU")]
        self.assertEqual(bog[0]["output"], 4492000)
        self.assertEqual(bog[0]["output_unit"], "t")

    def test_output_rule_is_in_the_summary_in_both_languages(self):
        self.assertIn("Bilans", self.res["summary"]["output_rule"])
        self.assertTrue(self.res["summary"]["output_rule_pl"].strip())

    def test_cbsa_is_the_cells_powiat(self):
        powiaty = self.world.get("powiaty")
        counties = self.world["counties"]
        for it in self.res["items"]:
            self.assertRegex(it["cbsa"], r"^\d{4}$")
            self.assertEqual(it["city"], it["cbsa"])
            self.assertEqual(it["cbsa"], counties[self.world["county"][it["cell"]]]["powiat"])


if __name__ == "__main__":
    unittest.main()
