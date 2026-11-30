import json
import unittest

from pipeline.core.paths import INTERIM
from pipeline.sources.pl_fua import teryt6_of_lau

FUA_FILE = INTERIM / "pl_fua.json"


class LauCodeTest(unittest.TestCase):
    def test_lau_code_drops_prefix_and_type_digit(self):
        self.assertEqual(teryt6_of_lau("1001121216101"), "126101")
        self.assertEqual(teryt6_of_lau("1001121200102"), "120102")


@unittest.skipUnless(FUA_FILE.exists(), "run: pipeline fetch pl_fua && pipeline process pl_fua")
class FuaDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(FUA_FILE.read_text())["data"]

    def test_55_fuas_775_gminas(self):
        self.assertEqual(len({g["fua_id"] for g in self.data["gminas"]}), 55)
        self.assertEqual(len(self.data["gminas"]), 775)

    def test_every_fua_has_a_name_and_codes_are_unique(self):
        keys = [g["teryt6"] for g in self.data["gminas"]]
        self.assertEqual(len(set(keys)), len(keys))
        for g in self.data["gminas"]:
            self.assertEqual(len(g["teryt6"]), 6, g["name"])
            self.assertTrue(g["fua_name"], g["name"])

    def test_population_is_positive_int(self):
        for g in self.data["gminas"]:
            self.assertIsInstance(g["population"], int, g["name"])
            self.assertGreater(g["population"], 0, g["name"])

    def test_krakow_is_in_its_fua(self):
        (krakow,) = [g for g in self.data["gminas"] if g["teryt6"] == "126101"]
        self.assertEqual(krakow["fua_name"], "Kraków")


if __name__ == "__main__":
    unittest.main()
