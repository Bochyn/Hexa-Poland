import json
import unittest

from pipeline.core.paths import INTERIM
from pipeline.sources.pl_towns import dms_to_lonlat, gus_gmina

TOWNS_FILE = INTERIM / "pl_towns.json"
PRG_FILE = INTERIM / "pl_prg.json"


class ParseTest(unittest.TestCase):
    def test_dms_text_is_lat_then_lon(self):
        lon, lat = dms_to_lonlat('52°13\'47" 21°00\'42"')
        self.assertAlmostEqual(lat, 52.229722, places=5)
        self.assertAlmostEqual(lon, 21.011667, places=5)

    def test_gus_code_becomes_gmina_code(self):
        self.assertEqual(gus_gmina("022401 4"), "0224013")
        self.assertEqual(gus_gmina("020201 1"), "0202011")


@unittest.skipUnless(TOWNS_FILE.exists(), "run: pipeline fetch pl_towns && pipeline process pl_towns")
class TownsDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.towns = json.loads(TOWNS_FILE.read_text())["data"]["towns"]

    def test_town_count(self):
        self.assertEqual(len(self.towns), 1026)

    def test_warszawa_population(self):
        (warsaw,) = [t for t in self.towns if t["name"] == "Warszawa"]
        self.assertGreater(warsaw["population"], 1_800_000)

    def test_hel_is_east_of_18_7(self):
        (hel,) = [t for t in self.towns if t["name"] == "Hel"]
        self.assertGreater(hel["lon"], 18.7)

    def test_every_town_has_consistent_codes_and_null_not_zero(self):
        for t in self.towns:
            self.assertEqual(len(t["gmina"]), 7, t["name"])
            self.assertEqual(t["powiat"], t["gmina"][:4], t["name"])
            self.assertEqual(t["state_fips"], t["gmina"][:2], t["name"])
            self.assertIsInstance(t["powiat_rights"], bool, t["name"])
            if t["population"] is not None:
                self.assertGreater(t["population"], 0, t["name"])

    def test_population_matched_for_all_towns(self):
        self.assertEqual(sum(t["population"] is not None for t in self.towns), 1026)


@unittest.skipUnless(TOWNS_FILE.exists() and PRG_FILE.exists(), "needs pl_towns and pl_prg interim data")
class TownsInPrgTest(unittest.TestCase):
    def test_every_town_gmina_exists_in_pl_prg(self):
        towns = json.loads(TOWNS_FILE.read_text())["data"]["towns"]
        prg = json.loads(PRG_FILE.read_text())["data"]
        gminy = {g["geoid"] for g in prg.get("data", prg)["counties"]}
        missing = [t["name"] for t in towns if t["gmina"] not in gminy]
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
