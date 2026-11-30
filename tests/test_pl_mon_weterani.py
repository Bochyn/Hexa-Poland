import json
import unittest

from pipeline.core.paths import INTERIM
from pipeline.sources.pl_mon_weterani import match_powiat

FILE = INTERIM / "pl_mon_weterani.json"
POWIATY = [
    {"teryt": "0218", "name": "powiat średzki", "state_fips": "02"},
    {"teryt": "3025", "name": "powiat średzki", "state_fips": "30"},
    {"teryt": "1261", "name": "powiat Kraków", "state_fips": "12"},
    {"teryt": "1206", "name": "powiat krakowski", "state_fips": "12"},
    {"teryt": "0204", "name": "powiat karkonoski", "state_fips": "02"},
    {"teryt": "0261", "name": "powiat Jelenia Góra", "state_fips": "02"},
]


class MatchTest(unittest.TestCase):
    def test_city_and_land_powiat_with_same_root_differ(self):
        self.assertEqual(match_powiat("Kraków", POWIATY), "1261")
        self.assertEqual(match_powiat("krakowski", POWIATY), "1206")

    def test_jeleniogorski_is_karkonoski(self):
        self.assertEqual(match_powiat("jeleniogórski", POWIATY), "0204")
        self.assertEqual(match_powiat("Jelenia Góra", POWIATY), "0261")

    def test_same_name_is_told_apart_by_voivodeship(self):
        self.assertEqual(match_powiat("średzki", POWIATY, "30"), "3025")
        with self.assertRaises(ValueError):
            match_powiat("średzki", POWIATY)

    def test_unknown_name_fails(self):
        with self.assertRaises(ValueError):
            match_powiat("nigdzie", POWIATY)


@unittest.skipUnless(FILE.exists(), "run: pipeline fetch pl_mon_weterani && pipeline process pl_mon_weterani")
class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(FILE.read_text())["data"]

    def test_all_380_powiats_matched_without_duplicates(self):
        p = self.data["powiaty"]
        self.assertEqual(len(p), 380)
        self.assertEqual(len({r["teryt"] for r in p}), 380)
        self.assertTrue(all(len(r["teryt"]) == 4 for r in p))

    def test_total_equals_file_total(self):
        self.assertEqual(sum(r["total"] for r in self.data["powiaty"]), self.data["total"])
        self.assertEqual(self.data["total"], 40558)
