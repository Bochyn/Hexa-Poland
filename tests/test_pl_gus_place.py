import json
import unittest

from pipeline.core.paths import INTERIM
from pipeline.core import teryt
from pipeline.sources.pl_gus_place import gmina_code, powiat_code

WAGES_FILE = INTERIM / "pl_gus_place.json"


class RowCodeTest(unittest.TestCase):
    def test_gmina_code_is_teryt_w_s_g_type(self):
        self.assertEqual(gmina_code({"C": "14", "F": "65", "G": "01", "H": "1"}), "1465011")
        self.assertEqual(gmina_code({"C": "14", "F": "38", "G": "05", "H": "3"}), "1438053")

    def test_town_and_rural_parts_are_not_gminas(self):
        self.assertIsNone(gmina_code({"C": "14", "F": "38", "G": "05", "H": "4"}))
        self.assertIsNone(gmina_code({"C": "14", "F": "38", "G": "05", "H": "5"}))
        self.assertIsNone(gmina_code({"C": "14", "F": "38", "G": "00", "H": "0"}))

    def test_powiat_code(self):
        self.assertEqual(powiat_code({"C": "14", "F": "65"}), "1465")


@unittest.skipUnless(WAGES_FILE.exists(), "run: pipeline fetch pl_gus_place && pipeline process pl_gus_place")
class WagesDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(WAGES_FILE.read_text())["data"]

    def test_poland_median(self):
        self.assertEqual(self.data["poland_median"], 7552.0)

    def test_warszawa_gmina_median(self):
        (warsaw,) = [g for g in self.data["gminas"] if g["gmina"] == "1465011"]
        self.assertEqual(warsaw["median_wage"], 10007.16)

    def test_2479_gminas_with_valid_unique_codes(self):
        codes = [g["gmina"] for g in self.data["gminas"]]
        self.assertEqual(len(codes), 2479)
        self.assertEqual(len(set(codes)), 2479)
        for code in codes:
            teryt.valid_gmina(code)

    def test_every_gmina_has_a_positive_wage(self):
        for g in self.data["gminas"]:
            self.assertIsInstance(g["median_wage"], (int, float), g["gmina"])
            self.assertGreater(g["median_wage"], 0, g["gmina"])

    def test_380_powiats_with_warszawa(self):
        self.assertEqual(len(self.data["powiats"]), 380)
        (warsaw,) = [p for p in self.data["powiats"] if p["powiat"] == "1465"]
        self.assertEqual(warsaw["median_wage"], 10007.16)


if __name__ == "__main__":
    unittest.main()
